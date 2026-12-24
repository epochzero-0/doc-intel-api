"""Count what a judged run got right, and compare two.

    python eval/score.py baseline-dev                     one run
    python eval/score.py baseline-dev sections-dev        what the second fixed and broke against the first
"""
import csv
import math
import sys

import check_questions as cq
import runlog
from runlog import Log, cited

HAND = runlog.ROOT / "eval" / "hand_scores.csv"
HAND_FINAL = runlog.ROOT / "eval" / "hand_scores_final.csv"
HAND_COUNT, AGREE_NEEDED = 20, 18


def hand_marks(path=None) -> list[dict]:
    """The author's marks: correct and grounded as True, False, or None while empty."""
    path = path or HAND
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    value = {"1": True, "0": False, "": None}
    for r in rows:
        for mark in ("correct", "grounded"):
            if r[mark].strip() not in value:
                raise SystemExit(f"{path.name}: {r['id']} has {r[mark]!r} for {mark}; a mark is 0 or 1")
            r[mark] = value[r[mark].strip()]
    return rows


def recalled(row: dict) -> bool:
    return all(g["found"] for g in row["gold"])


def right_page(row: dict, question: dict) -> bool | None:
    """Whether a cited passage is on a gold page. None if this copy of the app keeps no pages."""
    passages = row["passages"]
    if not any(p["pages"] for p in passages):
        return None
    wanted = {place["page"] for g in question["gold"] for place in (g, *g.get("or", []))}
    spans = [passages[n - 1]["pages"] for n in cited(row["answer"]) if 1 <= n <= len(passages)]
    return any(first <= page <= last for first, last in filter(None, spans) for page in wanted)


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    return values[max(0, math.ceil(p * len(values)) - 1)]


def judged(run: str) -> dict[str, dict]:
    """The verdicts by question id, under the current rubric. Empty until every answer in the run is judged."""
    import judge

    path = judge.judge_log(run)
    if not path.exists():
        return {}
    log = Log.read(path)
    if log.header["run_sha"] != runlog.file_sha(runlog.RUNS / f"{run}.jsonl"):
        raise SystemExit(f"{path.name} was made from a different {run}.jsonl")
    return {r["id"]: r for r in log.of("verdict")} if log.header["finished"] else {}


def answered_wrong(verdict: dict) -> bool:
    """For a question the document answers: it got an answer, and the answer is wrong or leaves out a point it must state."""
    return not verdict["correct"] and not verdict["refused"]


def summary(rows: list[dict], verdicts: dict[str, dict], questions: dict[str, dict]) -> dict:
    """Every measure as (count, out of), or None where it can't be measured. `rows` are a run's question rows."""
    answerable = [r for r in rows if not r["refuse"]]
    refuse = [r for r in rows if r["refuse"]]

    def count(of, test):
        return (sum(map(test, of)), len(of)) if verdicts else None

    two_place = [r for r in answerable if r["type"] == "two-place"]
    pages = [right_page(r, questions[r["id"]]) for r in answerable]
    return {
        "correct": count(rows, lambda r: verdicts[r["id"]]["correct"]),
        "grounded": count(rows, lambda r: verdicts[r["id"]]["grounded"]),
        "wrong_answers": count(refuse, lambda r: not verdicts[r["id"]]["refused"]),
        "wrong_refusals": count(answerable, lambda r: verdicts[r["id"]]["refused"]),
        "right_answerable": count(answerable, lambda r: verdicts[r["id"]]["correct"]),
        "answered_wrong": count(answerable, lambda r: answered_wrong(verdicts[r["id"]])),
        "both_places": (sum(map(recalled, two_place)), len(two_place)) if two_place else None,
        "recall": (sum(map(recalled, answerable)), len(answerable)),
        "right_page": None if all(p is None for p in pages) else (sum(map(bool, pages)), len(pages)),
        "p50": percentile([r["ms"] for r in rows], 0.5),
        "p95": percentile([r["ms"] for r in rows], 0.95),
        "usd_per_1000": sum(r["cost_usd"] for r in rows) / len(rows) * 1000,
        "types": {kind: count([r for r in rows if r["type"] == kind], lambda r: verdicts[r["id"]]["correct"])
                  for kind in cq.PER_SPLIT if any(r["type"] == kind for r in rows)},
        "docs": {doc: count([r for r in rows if r["doc"] == doc], lambda r: verdicts[r["id"]]["correct"])
                 for doc in dict.fromkeys(r["doc"] for r in rows)},
    }


def changes(before: dict[str, bool], after: dict[str, bool]) -> tuple[list[str], list[str]]:
    """(fixed, broken) question ids."""
    if before.keys() != after.keys():
        raise SystemExit("the two runs didn't answer the same questions")
    return ([i for i in sorted(after) if after[i] and not before[i]], [i for i in sorted(after) if before[i] and not after[i]])


def agreement(hand: list[dict], verdicts: dict[tuple[str, str], dict]) -> dict:
    """The judge agrees on an answer when both of its marks match. verdicts are by (run, id)."""
    pairs = [(h, verdicts[h["run"], h["id"]]) for h in hand]
    same = {mark: [h[mark] == v[mark] for h, v in pairs] for mark in ("correct", "grounded")}
    both = [a and b for a, b in zip(same["correct"], same["grounded"])]
    return {"n": len(pairs), "both": sum(both), "correct": sum(same["correct"]), "grounded": sum(same["grounded"]),
            "differ": [h["id"] for (h, _), ok in zip(pairs, both) if not ok]}


def attempts(path=None) -> list[tuple[str, dict]]:
    """(rubric hash, agreement) for every rubric that marked all the answers the author did, oldest first."""
    hand = hand_marks(path)
    if not hand or any(None in (h["correct"], h["grounded"]) for h in hand):
        return []
    verdicts, started = {}, {}
    for run in {h["run"] for h in hand}:
        for path in runlog.RUNS.glob(f"judge-{run}.*.jsonl"):
            log, rubric = Log.read(path), path.name.split(".")[-2]
            verdicts.setdefault(rubric, {}).update({(run, r["id"]): r for r in log.of("verdict")})
            started[rubric] = min(started.get(rubric, "~"), log.header.get("started", ""))
    whole = [r for r in verdicts if all((h["run"], h["id"]) in verdicts[r] for h in hand)]
    return [(r, agreement(hand, verdicts[r])) for r in sorted(whole, key=lambda r: (started[r], r))]


def hand_agreement(path=None) -> dict | None:
    """Under the current rubric. None until all the author's marks are in and the judge has marked the same answers."""
    import judge

    return dict(attempts(path)).get(judge.rubric_hash())


def load_questions() -> dict[str, dict]:
    return {q["id"]: q for name in cq.FILES for q in cq.load(cq.EVAL / name)}


def of(pair) -> str:
    return "–" if pair is None else f"{pair[0]} of {pair[1]}"


def names(ids: list[str]) -> str:
    return f"{len(ids)}" + (f" ({', '.join(ids)})" if ids else "")


def main(argv=None) -> int:
    runs = sys.argv[1:] if argv is None else argv
    if not 1 <= len(runs) <= 2:
        raise SystemExit(__doc__)
    loaded = [(name, Log.read(runlog.RUNS / f"{name}.jsonl").of("question"), judged(name)) for name in runs]
    for name, rows, verdicts in loaded:
        s = summary(rows, verdicts, load_questions())
        print(f"{name}: correct {of(s['correct'])}, grounded {of(s['grounded'])}, recall@5 {of(s['recall'])}, no-answer questions "
              f"answered {of(s['wrong_answers'])}, wrong refusals {of(s['wrong_refusals'])}, right page {of(s['right_page'])}, "
              f"p50 {s['p50']:,} ms, p95 {s['p95']:,} ms, US${s['usd_per_1000']:.2f} per 1,000")
        print("  correct by type: " + ", ".join(f"{kind} {of(pair)}" for kind, pair in s["types"].items()))
    if len(loaded) == 2:
        (_, a, va), (_, b, vb) = loaded
        if va and vb:
            fixed, broken = changes({i: v["correct"] for i, v in va.items()}, {i: v["correct"] for i, v in vb.items()})
            print(f"correct: fixed {names(fixed)}, broken {names(broken)}")
        fixed, broken = changes(*({r["id"]: recalled(r) for r in rows if not r["refuse"]} for rows in (a, b)))
        print(f"recall@5: fixed {names(fixed)}, broken {names(broken)}")
    match = hand_agreement()
    if match:
        print(f"judge and author agree on {match['both']} of {match['n']} (needs {AGREE_NEEDED}); correct {match['correct']}, "
              f"grounded {match['grounded']}; differ on {names(match['differ'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
