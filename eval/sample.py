"""Pick 20 answers for the author to mark, before the judge marks any.

    python eval/sample.py        from runs/baseline-dev.jsonl and runs/baseline-test.jsonl

Writes eval/hand_scores.csv, with the marks empty, and eval/review-grade.md, everything needed to fill them in.

The 20 are chosen to test the judge, so they are not a random sample: agreement on them says nothing about how often the
app is right. Every answer that isn't exactly the app's fixed refusal is in, then fixed refusals fill up to 20, at least
one to a question the document answers and one to a question it doesn't. With more than 20 other answers, 20 of those are
drawn, spread evenly over split and type of question. The pick is the same every time, from a fixed seed. It looks at the
answer's text, never at a mark or a score.
"""
import argparse
import csv
import random
import sys
from collections import defaultdict
from pathlib import Path

import runlog
import score
from runlog import ROOT, Log

SEED = 463
FIXED_REFUSAL = "I don't have enough information in your documents."
FIELDS = ["id", "run", "correct", "grounded", "note"]
REVIEW = ROOT / "eval" / "review-grade.md"
CORPUS = ROOT / "data" / "corpus.csv"

INTRO = """# {n} answers to mark

For each answer, write two marks in `eval/hand_scores.csv`, on the row with the same id: `1` for yes, `0` for no. `note`
is optional.

- **correct:** it says everything under "A right answer says" and nothing under "It mustn't say". "You're covered" with a
  condition left out is `0`. If the document doesn't answer the question, `1` means the answer says so; giving the
  related rule first is fine.
- **grounded:** the passages under the answer back up everything it says about the document. Check each sentence against
  the numbers it cites. A list item doesn't back up "this is excluded" if the passage doesn't show what the list is of.
  An answer that cites nothing but makes a claim is `0`; one that makes no claim is `1`. Saying that something isn't in
  the document is not a claim.

A passage is shown exactly as the app cut it, so it can start or stop in the middle of a word, and a table runs on as
plain text.
"""


def pick(rows: list[dict], n: int) -> list[dict]:
    """rows have id, run, type, refuse, answer. The rule is at the top of this file."""
    rng = random.Random(SEED)
    fixed = [r for r in rows if r["answer"].strip() == FIXED_REFUSAL]
    picked = spread([r for r in rows if r["answer"].strip() != FIXED_REFUSAL], n, rng)
    for refuse in (True, False):
        picked += spread([r for r in fixed if r["refuse"] == refuse], min(1, n - len(picked)), rng)
    picked += spread([r for r in fixed if r not in picked], n - len(picked), rng)
    rng.shuffle(picked)
    return picked


def spread(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    """Takes one from each (run, type) in turn until there are n."""
    cells = defaultdict(list)
    for r in sorted(rows, key=lambda r: (r["run"], r["type"], r["id"])):
        cells[r["run"], r["type"]].append(r)
    for cell in cells.values():
        rng.shuffle(cell)
    picked = []
    while len(picked) < min(n, len(rows)):
        for cell in cells.values():
            if cell and len(picked) < n:
                picked.append(cell.pop())
    return picked


def quoted(text: str) -> str:
    return "\n".join(f"> {line}".rstrip() for line in text.strip().splitlines())


def card(number: int, row: dict, question: dict, doc: dict, passages: list[tuple[int, str]]) -> str:
    if question["refuse"]:
        right = ["the document doesn't answer this"]
        link = f"[the document]({doc['url']})"
    else:
        right = question["must_state"]
        pages = dict.fromkeys(g["page"] for g in question["gold"])
        link = ", ".join(f"[p. {page}]({doc['url']}#page={page})" for page in pages)
    parts = [f"## {number}. {row['id']} · {doc['title']}", f"**Question:** {question['question']}",
             "**A right answer says:**\n" + "\n".join(f"- {p}" for p in right)]
    if question["must_not_state"]:
        parts.append("**It mustn't say:**\n" + "\n".join(f"- {p}" for p in question["must_not_state"]))
    parts += [f"**Where:** {link}", f"**The answer:**\n\n{quoted(row['answer'])}", "**The passages it cites:**"]
    parts += [f"[{n}]\n\n{quoted(body)}" for n, body in passages] or ["It cites none."]
    parts.append(f"Marks go in the row `{row['id']}`.\n\n---")
    return "\n\n".join(parts)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", nargs="+", default=["baseline-dev", "baseline-test"])
    parser.add_argument("--out", type=Path, help="write both files here instead, to try it out")
    args = parser.parse_args(argv)

    hand, review = (args.out / "hand_scores.csv", args.out / REVIEW.name) if args.out else (score.HAND, REVIEW)
    if not args.out:
        if any(name.startswith(runlog.TRIAL) for name in args.runs):
            raise SystemExit("REFUSED: a trial run goes to --out")
        if any(r["correct"] is not None or r["grounded"] is not None or r["note"] for r in score.hand_marks()):
            raise SystemExit("REFUSED: hand_scores.csv already has marks in it")
    rows = []
    for name in args.runs:
        log = Log.read(runlog.RUNS / f"{name}.jsonl")
        if not log.header["finished"]:
            raise SystemExit(f"REFUSED: {name} isn't finished")
        rows += [{**r, "run": name, "answer": runlog.full_answer(name, r)} for r in log.of("question")]
    questions = score.load_questions()
    with CORPUS.open(encoding="utf-8", newline="") as f:
        docs = {d["id"]: d for d in csv.DictReader(f)}

    picked = pick(rows, score.HAND_COUNT)
    cards = [card(i, r, questions[r["id"]], docs[r["doc"]], runlog.cited_passages(r)) for i, r in enumerate(picked, 1)]
    review.write_text("\n\n".join([INTRO.format(n=len(picked)).strip(), *cards]) + "\n", encoding="utf-8", newline="\n")
    with hand.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, FIELDS, lineterminator="\n")
        out.writeheader()
        out.writerows({"id": r["id"], "run": r["run"], "correct": "", "grounded": "", "note": ""} for r in picked)
    print(f"{len(picked)} answers to mark: {hand}, {review}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
