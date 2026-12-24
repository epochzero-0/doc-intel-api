"""Pick 10 answers of the final version for the author to mark by hand.

    python eval/sample_final.py --run final-dev

Writes eval/review-final.md, with everything needed to mark them, and eval/hand_scores_final.csv, with the marks empty.

Two from each type of question, from a fixed seed. Left out: questions the prompt was reworded for, and refusals that cite
nothing, because they leave nothing to check. The pick never reads a judge's mark.
"""
import argparse
import csv
import random
import sys
from pathlib import Path

import runlog
import sample
import score
from runlog import ROOT, Log

COUNT = 10
REWORDED_FOR = {"q001", "q007", "q013", "q015", "q019", "q027", "q033", "q039", "q047", "q055", "q059", "q069", "q071", "q073", "q075"}
REVIEW = ROOT / "eval" / "review-final.md"
HAND = ROOT / "eval" / "hand_scores_final.csv"


def pick(rows: list[dict]) -> list[dict]:
    """rows have id, run, type, answer."""
    rng = random.Random(sample.SEED)
    picked = sample.spread([r for r in rows if r["id"] not in REWORDED_FOR and runlog.cited(r["answer"])], COUNT, rng)
    rng.shuffle(picked)
    return picked


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True)
    parser.add_argument("--out", type=Path, help="write both files here instead, to try it out")
    args = parser.parse_args(argv)
    review, hand = (args.out / REVIEW.name, args.out / HAND.name) if args.out else (REVIEW, HAND)
    if hand.exists():
        with hand.open(encoding="utf-8-sig", newline="") as f:
            if any(r["correct"] or r["grounded"] or r["note"] for r in csv.DictReader(f)):
                raise SystemExit(f"REFUSED: {hand.name} already has marks in it")
    log = Log.read(runlog.RUNS / f"{args.run}.jsonl")
    if not log.header["finished"]:
        raise SystemExit(f"REFUSED: {args.run} isn't finished")
    if log.header["split"] != "dev":
        raise SystemExit("REFUSED: these marks come before the test run, so they are of dev answers")

    rows = [{**r, "run": args.run, "answer": runlog.full_answer(args.run, r)} for r in log.of("question")]
    questions = score.load_questions()
    with sample.CORPUS.open(encoding="utf-8", newline="") as f:
        docs = {d["id"]: d for d in csv.DictReader(f)}
    picked = pick(rows)
    cards = [sample.card(i, r, questions[r["id"]], docs[r["doc"]], runlog.cited_passages(r)) for i, r in enumerate(picked, 1)]
    intro = sample.INTRO.format(n=len(picked)).replace("hand_scores.csv", HAND.name).split("A passage is shown")[0]
    intro += "A passage starts with the headings above it, and a table row is written with | between its columns.\n\n"
    intro += (f"Two answers from each type of question. The sample leaves out the {len(REWORDED_FOR)} questions the prompt was reworded "
              "for, and refusals that cite nothing.")
    review.write_text("\n\n".join([intro, *cards]) + "\n", encoding="utf-8", newline="\n")
    with hand.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, sample.FIELDS, lineterminator="\n")
        out.writeheader()
        out.writerows({"id": r["id"], "run": r["run"], "correct": "", "grounded": "", "note": ""} for r in picked)
    print(f"{len(picked)} answers to mark: {hand}, {review}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
