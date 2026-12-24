"""Write RESULTS.md from runs/. Nothing in it is typed by hand.

    python eval/report.py             write it
    python eval/report.py --verify    recompute it; exit 1 if RESULTS.md says anything else
"""
import argparse
import difflib
import sys

import runlog
import score
from runlog import ROOT, TRIAL, Log
from score import names, of

RESULTS = ROOT / "RESULTS.md"
BUDGET_USD = 5.00
SPLITS = {"test": "Test questions", "dev": "Dev questions, used for tuning", "other": "The tax guide"}


def table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(row) + " |" for row in (head, ["---"] * len(head), *rows)]


def split_section(title: str, runs: list[tuple[Log, dict]], questions: dict) -> list[str]:
    marks, costs, types, against = [], [], [], []
    for log, verdicts in runs:
        rows, name = log.of("question"), log.header["name"]
        s = score.summary(rows, verdicts, questions)
        marks.append([name, *(of(s[k]) for k in ("correct", "grounded", "wrong_answers", "wrong_refusals", "recall", "right_page"))])
        costs.append([name, f"{s['p50']:,}", f"{s['p95']:,}", f"{s['usd_per_1000']:.2f}",
                      ", ".join(f"`{m}`" for m in log.header["models"]), f"`{log.header['commit'][:7]}`",
                      f"`{log.header['code_hash'][:12]}`"])
        types.append([name, *(of(s["types"].get(kind)) for kind in score.cq.PER_SPLIT)])

    first, *later = runs
    for i, (log, verdicts) in enumerate(later):
        for before, before_verdicts in unique(first, runs[i]):
            row = [log.header["name"], before.header["name"]]
            for a, b in ((correct(before_verdicts), correct(verdicts)), (recall(before), recall(log))):
                row += [names(ids) for ids in score.changes(a, b)] if a and b else ["–", "–"]
            against.append(row)

    lines = ["", f"## {title}", "",
             *table(["Run", "Correct", "Grounded", "Wrong answers given", "Wrong refusals", "Recall@5", "Right page"], marks),
             "", "Correct by type of question:", "", *table(["Run", *score.cq.PER_SPLIT], types), "",
             *table(["Run", "p50 ms", "p95 ms", "US$ per 1,000 questions", "Models", "Commit", "Code hash"], costs)]
    if against:
        lines += ["", *table(["Run", "Against", "Correct: fixed", "Correct: broken", "Recall@5: fixed", "Recall@5: broken"], against)]
    return lines


def unique(first, previous):
    return [first] if first is previous else [first, previous]


def correct(verdicts: dict) -> dict:
    return {i: v["correct"] for i, v in verdicts.items()}


def recall(log: Log) -> dict:
    return {r["id"]: score.recalled(r) for r in log.of("question") if not r["refuse"]}


def reading_section(logs: list[Log]) -> list[str]:
    logs = [log for log in logs if log.header["kind"] == "reading" and log.header["finished"]]
    if not logs:
        return []
    rows = []
    for log in logs:
        for variant in dict.fromkeys(r["variant"] for r in log.of("ranks")):
            mine = [r for r in log.of("ranks") if r["variant"] == variant]
            rows.append([f"`{log.header['name']}`", variant, of((sum(r["found"] for r in mine), len(mine))),
                         f"{sum({r['doc']: r['passages'] for r in mine}.values()):,}", f"`{log.header['commit'][:7]}`"])
    return ["", "## Ways to split the documents", "",
            "Compared on the dev questions the documents answer, by recall@5 alone, with no answers written. The app uses 1,100 characters, "
            "with the document's title left off.", "",
            *table(["Log", "Passage", "Recall@5", "Passages in those documents", "Commit"], rows)]


def judge_section() -> list[str]:
    match = score.hand_agreement()
    if not match:
        return []
    verdict = "passes" if match["both"] >= score.AGREE_NEEDED else "fails"
    return ["", "## Checking the judge", "",
            "These answers were chosen to test the judge, so they are not a random sample: every answer that wasn't the fixed "
            "refusal first, then fixed refusals to fill up. Agreement on them says nothing about how often the current "
            "version is right.", "",
            f"The author marked {match['n']} answers by hand before the judge ran. Both of the judge's marks match on "
            f"**{match['both']} of {match['n']}**. It needs {score.AGREE_NEEDED}, so it {verdict}.", "",
            *table(["Mark", "Same"], [["Correct", of((match["correct"], match["n"]))],
                                      ["Grounded", of((match["grounded"], match["n"]))]]),
            "", f"Answers where they differ: {names(match['differ'])}.", "",
            *rubric_versions(score.attempts())]


def rubric_versions(tried: list[tuple[str, dict]]) -> list[str]:
    if len(tried) == 1:
        return ["One version of the rubric was tried."]
    return [f"{len(tried)} versions of the rubric were tried on these answers. Each later one was written after reading where "
            "the one before differed, so its agreement is not a fresh test.", "",
            *table(["Rubric", "Both marks", "Correct", "Grounded", "Differ on"],
                   [[f"`{rubric}`", *(of((m[k], m["n"])) for k in ("both", "correct", "grounded")), names(m["differ"])]
                    for rubric, m in tried])]


def render() -> str:
    logs = [Log.read(p) for p in sorted(runlog.RUNS.glob("*.jsonl"))]
    runs = [log for log in logs if log.header["kind"] == "run" and log.header["finished"]
            and not log.header["name"].startswith(TRIAL)]
    runs.sort(key=lambda log: (log.header["started"], log.header["name"]))
    questions = score.load_questions()

    lines = ["# Results", "", "Written by `eval/report.py` from the logs in `runs/`. `python eval/report.py --verify` checks it."]
    if runs:
        lines += ["", "- **Correct:** the answer states every point a right answer must, and none it mustn't. For a question the "
                  "document doesn't answer, correct is saying so.",
                  "- **Grounded:** every claim is supported by the passage it cites. A plain refusal claims nothing, so it counts "
                  "as grounded.",
                  "- **Recall@5:** the passages a right answer needs are in the first five found.",
                  "- **Right page:** a cited passage is on a page that holds the answer. A dash means that version keeps no pages.",
                  "- Correct, grounded and refusals are marked by a model, `gpt-6.2-sol`, against `eval/rubric.md`.",
                  "- With 40 questions, a gap of one or two is not a difference."]
    else:
        lines += ["", "No finished runs yet."]
    for split, title in SPLITS.items():
        chosen = [(log, score.judged(log.header["name"])) for log in runs if log.header["split"] == split]
        if chosen:
            lines += split_section(title, chosen, questions)
    lines += reading_section(logs) + judge_section()

    total = sum(log.cost() for log in logs)
    lines += ["", "## Spent on OpenAI", "",
              *table(["What", "US$"], [*([f"`{log.path.name}`", f"{log.cost():.4f}"] for log in logs),
                                       ["**All runs**", f"**{total:.4f}** of {BUDGET_USD:.2f}"]])]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    text = render()
    if not args.verify:
        RESULTS.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {RESULTS.name}")
        return 0
    current = RESULTS.read_text(encoding="utf-8") if RESULTS.exists() else ""
    diff = list(difflib.unified_diff(current.splitlines(), text.splitlines(), "RESULTS.md", "from runs/", lineterm=""))
    print("\n".join(diff) or "RESULTS.md matches runs/")
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
