"""Compare ways of searching by where the right passage lands. Dev questions only, and no answers written.

    python eval/searching.py --name search-dev                         every variant
    python eval/searching.py --name trial-x --variants "+ fill;+ keyword"    some of them

Each row of runs/<name>.jsonl is one question under one variant: for each place in its gold, the rank of the first passage
holding it among those select_context gives (None: not given), what the search took, and what it cost. The scooter question
is asked of three policies as well; it isn't one of the 40 and doesn't count towards recall.
"""
import argparse
import sys
import time

import check_questions as cq
import runlog
from credit_stop import CreditStop
from run import TOP, AppCopy, check_pdfs, code_hash, git, gold_ranks, usage
from runlog import ROOT, TRIAL, Log

DEEP = 10  # matches asked for, to see what keeping more than the app does would find
SCOOTER = "I rented a scooter in Bali and crashed. Does my travel insurance pay?"
SCOOTER_RULE = {"singtel": "14. Motorcycling", "directasia": "motorcycling unless", "etiqa": "v. Motorcycling"}

# name: (what it is compared with, the steps that are on, constants of app/processing it changes)
VARIANTS = {
    "vector only": (None, "", {}),
    "+ fill": ("vector only", "fill", {}),
    "+ keyword": ("+ fill", "fill keyword", {}),
    "+ reword": ("+ keyword", "fill keyword reword", {}),
    "+ rerank": ("+ reword", "fill keyword reword rerank", {}),
    "all four again": ("+ rerank", "fill keyword reword rerank", {}),
    "all but fill": ("+ rerank", "keyword reword rerank", {}),
    "all but keyword": ("+ rerank", "fill reword rerank", {}),
    "all but reword": ("+ rerank", "fill keyword rerank", {}),
    "rerank reads 20": ("+ rerank", "fill keyword reword rerank", {"RERANK_DEPTH": 20}),
    "rerank reads 40": ("+ rerank", "fill keyword reword rerank", {"RERANK_DEPTH": 40}),
    # Once the calls that don't need each other ran at once. All but the last ran on the commit in their log, where the
    # rewordings were searched by vector too: "at once, keyword only" won, and the code for the others is gone.
    "at once": (None, "fill keyword reword rerank", {}),
    "at once, keyword only": ("at once", "fill keyword reword rerank", {}),
    "at once, reads 20": ("at once", "fill keyword reword rerank", {"RERANK_DEPTH": 20}),
    "one keyword query": (None, "fill keyword reword rerank", {}),
}


def questions() -> list[dict]:
    rows = [q for q in cq.load(cq.EVAL / "questions.jsonl") if q["split"] == "dev" and not q["refuse"]]
    return rows + [{"id": f"scooter-{doc}", "doc": doc, "type": "scooter", "question": SCOOTER, "gold": [{"terms": [rule]}]}
                   for doc, rule in SCOOTER_RULE.items()]


def found(row: dict, top: int = TOP) -> bool:
    return all(rank is not None and rank <= top for rank in row["ranks"])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    parser.add_argument("--variants", default=";".join(VARIANTS), help="separated by semicolons")
    args = parser.parse_args(argv)
    dirty = bool(git(ROOT, "status", "--porcelain", "--", "app"))
    if dirty and not args.name.startswith(TRIAL):
        raise SystemExit("REFUSED: commit the changes in app/ first, so the log can name them")

    log = Log.start(runlog.RUNS / f"{args.name}.jsonl", {
        "kind": "searching", "name": args.name, "split": "dev", "commit": git(ROOT, "rev-parse", "HEAD"), "dirty": dirty,
        "code_hash": code_hash(ROOT)}, ("commit", "code_hash"))
    asked = questions()
    docs = sorted({q["doc"] for q in asked})
    check_pdfs(docs)
    copy = AppCopy(ROOT, runlog.database_url(), CreditStop())
    from app.processing import small_model

    search = copy.search
    for doc in docs:
        if copy.loaded(doc) is None:
            with copy.openai.record_calls() as calls:
                count = copy.load(doc)
            log.add({"kind": "load", "doc": doc, "passages": count, **usage(calls)})
    ids = {doc: copy.loaded(doc) for doc in docs}

    for name in args.variants.split(";"):
        _, on, constants = VARIANTS[name]
        done = {r["id"] for r in log.of("search") if r["variant"] == name}
        steps = search.Steps(**{step: True for step in on.split()})
        # Without fill, asking for more matches would change which are left after the openers are taken out.
        changed = {"KEPT_CHUNKS": DEEP if steps.fill else search.MATCHED_CHUNKS, **constants}
        before = {(m, k): getattr(m, k) for k in changed for m in (search, small_model) if hasattr(m, k)}
        for m, k in before:
            setattr(m, k, changed[k])
        for q in asked:
            if q["id"] in done:
                continue
            with copy.main.SessionLocal() as db, copy.openai.record_calls() as calls:
                start = time.perf_counter()
                wordings = search.start_rewording(q["question"], steps)  # in the order app/chat.py does it
                picked = search.select_context(db, copy.embedder.get_embedding(q["question"]), copy.user_id, ids[q["doc"]],
                                               q["question"], steps, wordings)
                ms = round((time.perf_counter() - start) * 1000)
                texts = [c.content for c, _ in picked]
            log.add({"kind": "search", "variant": name, "id": q["id"], "doc": q["doc"],
                     "ranks": [g["rank"] for g in gold_ranks(q["gold"], texts)], "ms": ms,
                     "steps": [{"step": c.step, "ms": c.ms, "error": c.error} for c in calls], **usage(calls)})
        for (m, k), value in before.items():
            setattr(m, k, value)
        print(line(log, name), flush=True)
    log.finish()
    return 0


def of_variant(log: Log, name: str) -> dict[str, dict]:
    return {r["id"]: r for r in log.of("search") if r["variant"] == name}


def line(log: Log, name: str) -> str:
    rows = of_variant(log, name)
    dev = [r for i, r in rows.items() if not i.startswith("scooter-")]
    missed = {r["id"]: r["ranks"] for r in dev if not found(r)}
    return (f"{name}: " + ", ".join(f"@{k} {sum(found(r, k) for r in dev)}" for k in (5, 6, 7, 8, 10, 12)) +
            f" of {len(dev)}; scooter {[r['ranks'][0] for i, r in rows.items() if i.startswith('scooter-')]}; "
            f"{sorted(r['ms'] for r in dev)[len(dev) // 2]} ms, US${sum(r['cost_usd'] for r in dev) / len(dev) * 1000:.3f}/1,000; "
            f"errors {sum(bool(s['error']) for r in rows.values() for s in r['steps'])}; missed {missed}")


if __name__ == "__main__":
    sys.exit(main())
