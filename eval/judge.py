"""Mark every answer in a run against eval/rubric.md with gpt-6.2-sol.

    python eval/judge.py --run baseline-dev              every answer
    python eval/judge.py --run baseline-dev --sample     only the ones in eval/hand_scores.csv

Writes runs/judge-<run>.<rubric hash>.jsonl, so a changed rubric starts a new log and the old one's cost still counts.
Passage text comes from the eval database, and an answer whose quote was cut comes in full from runs/full/. A baseline run
isn't judged until all the author's marks are in.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import openai
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import create_engine

import check_questions as cq
import runlog
import score
from credit_stop import MESSAGE, CreditStop
from runlog import ROOT, Log

RUBRIC = ROOT / "eval" / "rubric.md"
MODEL = "gpt-6.2-sol"
EFFORT = "low"
CACHE_WRITE = 1.25  # times the input price: https://developers.openai.com/api/docs/models/gpt-6.2-sol, 24 Dec 2026
WORKERS = 4
SAME = ("run", "run_sha", "model", "effort", "rubric", "questions")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Point(Strict):
    reason: str
    stated: bool


class Claim(Strict):
    claim: str
    reason: str
    supported: bool


class Verdict(Strict):
    must_state: list[Point]
    must_not_state: list[Point]
    refused_reason: str
    refused: bool
    claims: list[Claim]


FORMAT = {"type": "json_schema", "name": "verdict", "strict": True, "schema": Verdict.model_json_schema()}


class BadVerdict(Exception):
    pass


def instructions() -> str:
    return RUBRIC.read_text(encoding="utf-8")


def rubric_hash() -> str:
    """Everything that decides a mark: the rubric, the shape of the reply, the model and its effort."""
    made_of = json.dumps([instructions(), FORMAT, MODEL, EFFORT], sort_keys=True)
    return hashlib.sha256(made_of.encode()).hexdigest()[:8]


def judge_log(run: str):
    return runlog.RUNS / f"judge-{run}.{rubric_hash()}.jsonl"


def judge_input(q: dict, answer: str, passages: list[tuple[int, str]]) -> str:
    def points(items):
        return "\n".join(f"{i}. {p}" for i, p in enumerate(items, 1)) or "(none)"

    cited = "\n\n".join(f'<passage n="{n}">\n{body}\n</passage>' for n, body in passages) or "(the answer cites none)"
    return (f"<question>\n{q['question']}\n</question>\n\n<must_state>\n{points(q['must_state'])}\n</must_state>\n\n"
            f"<must_not_state>\n{points(q['must_not_state'])}\n</must_not_state>\n\n"
            f"<answer>\n{answer}\n</answer>\n\n<cited_passages>\n{cited}\n</cited_passages>")


def marks(q: dict, v: Verdict) -> dict:
    """The two marks. A refuse row is correct when it was refused; any other when every point holds and it wasn't."""
    holds = all(p.stated for p in v.must_state) and not any(p.stated for p in v.must_not_state)
    return {"correct": v.refused if q["refuse"] else holds and not v.refused,
            "grounded": all(c.supported for c in v.claims), "refused": v.refused}


def judge(client, prices, q: dict, answer: str, passages: list[tuple[int, str]], given: list[str]) -> dict:
    """One row for the log. `given` is every passage the app had, cited or not: the row can't quote any of them at length.
    Asks again once if the reply doesn't fit; `spent` on BadVerdict holds the cost of both."""
    spent = {"tokens_in": 0, "tokens_cached": 0, "tokens_written": 0, "tokens_out": 0, "cost_usd": 0.0}
    start = time.perf_counter()
    for _ in range(2):
        reply = client.responses.create(
            model=MODEL, instructions=instructions(), input=judge_input(q, answer, passages), text={"format": FORMAT},
            reasoning={"effort": EFFORT}, max_output_tokens=16000, store=False, prompt_cache_key="docintel-judge")
        used = reply.usage.model_dump()
        details = used.get("input_tokens_details") or {}
        cached, written = details.get("cached_tokens") or 0, details.get("cache_write_tokens") or 0
        cost = (prices.cost_usd(MODEL, used["input_tokens"], cached, used["output_tokens"])
                + written * prices.PRICES[MODEL][0] * (CACHE_WRITE - 1) / 1e6)
        for key, value in zip(spent, (used["input_tokens"], cached, written, used["output_tokens"], cost)):
            spent[key] = round(spent[key] + value, 8)
        try:
            v = Verdict.model_validate_json(reply.output_text)
        except ValidationError:
            continue
        if len(v.must_state) == len(q["must_state"]) and len(v.must_not_state) == len(q["must_not_state"]):
            break
    else:
        error = BadVerdict(f"{q['id']}: two replies that don't fit the format")
        error.spent = spent
        raise error

    longest = 0

    def reason(text):
        nonlocal longest
        copied = runlog.copied_words(text, given)
        if copied > runlog.MAX_QUOTE_WORDS:
            return "(left out: it quotes the passage)"
        longest = max(longest, copied)
        return text

    row = {"kind": "verdict", "id": q["id"], **marks(q, v),
           "must_state": [{"stated": p.stated, "reason": reason(p.reason)} for p in v.must_state],
           "must_not_state": [{"stated": p.stated, "reason": reason(p.reason)} for p in v.must_not_state],
           "refused_reason": reason(v.refused_reason), "claims": len(v.claims),
           "unsupported": [{"claim": reason(c.claim), "reason": reason(c.reason)} for c in v.claims if not c.supported]}
    return {**row, "copied_words": longest, "ms": round((time.perf_counter() - start) * 1000), **spent}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True)
    parser.add_argument("--sample", action="store_true", help="only the answers in eval/hand_scores.csv")
    args = parser.parse_args(argv)

    url = runlog.database_url()
    if not re.fullmatch(r"[a-z0-9.-]+", args.run):
        raise SystemExit("REFUSED: --run is a run's name, not a path")
    path = runlog.RUNS / f"{args.run}.jsonl"
    if not path.exists():
        raise SystemExit(f"REFUSED: there is no {path.name}")
    run = Log.read(path)
    if not run.header["finished"]:
        raise SystemExit(f"REFUSED: {args.run} isn't finished")
    hand = score.hand_marks()
    if args.run.startswith("baseline") and (not hand or None in [m for r in hand for m in (r["correct"], r["grounded"])]):
        raise SystemExit("REFUSED: eval/hand_scores.csv isn't filled in, and the author's marks come before the judge")

    questions = {q["id"]: q for name in cq.FILES for q in cq.load(cq.EVAL / name)}
    header = {"kind": "judge", "run": args.run, "run_sha": runlog.file_sha(path), "model": MODEL, "effort": EFFORT,
              "rubric": rubric_hash(), "questions": runlog.sha(cq.digest([cq.EVAL / f for f in cq.FILES]))}
    if header["questions"] != run.header["questions"]:
        raise SystemExit(f"REFUSED: the questions changed since {args.run}")
    log = Log.start(judge_log(args.run), header, SAME)
    wanted = {r["id"] for r in hand if r["run"] == args.run} if args.sample else None
    rows = [r for r in run.of("question") if r["id"] not in log.done("verdict") and (wanted is None or r["id"] in wanted)]

    sys.path.insert(0, str(ROOT))
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("STOPPED: OPENAI_API_KEY isn't set")
    from app import openai_client as prices

    stop = CreditStop()
    client = stop.wrap(openai.OpenAI(timeout=120, max_retries=3))
    engine = create_engine(url)
    jobs = [(questions[r["id"]], runlog.full_answer(args.run, r), runlog.cited_passages(r, engine),
             list(runlog.passage_texts(r, engine).values())) for r in rows]
    engine.dispose()

    failed = None
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = {pool.submit(judge, client, prices, *job): job[0]["id"] for job in jobs}
        for future in as_completed(futures):
            if future.cancelled():
                continue
            try:
                log.add(future.result())
            except Exception as e:
                if hasattr(e, "spent"):
                    log.add({"kind": "failed", "id": futures[future], "error": type(e).__name__, **e.spent})
                failed = failed or e
                for f in futures:
                    f.cancel()
    if failed:
        raise SystemExit(MESSAGE if stop.out else
                         f"STOPPED: {type(failed).__name__}: {failed}\nRun the same command again to carry on.")
    if log.done("verdict") == run.done("question"):
        log.finish()
    verdicts = log.of("verdict")
    print(f"{log.path.name}: {len(verdicts)} of {len(run.of('question'))} judged, US${log.cost():.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
