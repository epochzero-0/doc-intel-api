"""Write RESULTS.md from runs/. Only runs/unlogged.csv (estimates) and runs/causes.csv (why an
answer was wrong) are typed by hand.

    python eval/report.py             write it
    python eval/report.py --verify    recompute it; exit 1 if RESULTS.md says anything else
"""
import argparse
import csv
import difflib
import sys

import runlog
import score
import searching
from runlog import ROOT, TRIAL, Log
from score import names, of

RESULTS = ROOT / "RESULTS.md"
BUDGET_USD = 5.00
REFUSED = "I don't have enough information in your documents to settle this."  # app/processing/search.py's REFUSAL
ALSO_AGAINST = {"combined-dev": "answers-luna-dev"}  # besides the first run and the one before: the same answers, old search
SPLITS = {"test": "Test questions", "dev": "Dev questions, used for tuning", "other": "The tax guide"}


def table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(row) + " |" for row in (head, ["---"] * len(head), *rows)]


def split_section(title: str, runs: list[tuple[Log, dict]], questions: dict) -> list[str]:
    marks, costs, types, docs, wrong, against = [], [], [], [], [], []
    for log, verdicts in runs:
        rows, name = log.of("question"), log.header["name"]
        s = score.summary(rows, verdicts, questions)
        marks.append([name, *(of(s[k]) for k in ("correct", "right_answerable", "wrong_answers", "wrong_refusals", "grounded", "recall",
                                             "both_places", "right_page"))])
        docs.append((name, correct_by_document(rows, verdicts)))
        wrong.append(f"{name} {answered_wrong(rows, verdicts)}")
        costs.append([name, f"{s['p50']:,}", f"{s['p95']:,}", f"{s['usd_per_1000']:.2f}",
                      ", ".join(f"`{m}`" for m in log.header["models"]), f"`{log.header['commit'][:7]}`",
                      f"`{log.header['code_hash'][:12]}`"])
        types.append([name, *(of(s["types"].get(kind)) for kind in score.cq.PER_SPLIT)])

    first, *later = runs
    for i, (log, verdicts) in enumerate(later):
        asked_for = [r for r in runs if r[0].header["name"] == ALSO_AGAINST.get(log.header["name"])]
        for before, before_verdicts in unique(first, runs[i]) + asked_for:
            row = [log.header["name"], before.header["name"]]
            for a, b in ((correct(before_verdicts), correct(verdicts)), (recall(before), recall(log))):
                row += [names(ids) for ids in score.changes(a, b)] if a and b else ["–", "–"]
            against.append(row)

    lines = ["", f"## {title}", "",
             *table(["Run", "Correct", "Correct, answerable", "No-answer questions answered", "Wrong refusals", "Grounded", "Recall@5",
                     "Both places found", "Right page"], marks),
             "", "**Answerable questions that got a wrong or incomplete answer, not a refusal:** " + "; ".join(wrong) + ".",
             "", "Correct by type of question:", "", *table(["Run", *score.cq.PER_SPLIT], types), "",
             *by_document(docs),
             *table(["Run", "p50 ms", "p95 ms", "US$ per 1,000 questions", "Models", "Commit", "Code hash"], costs)]
    if against:
        lines += ["", *table(["Run", "Against", "Correct: fixed", "Correct: broken", "Recall@5: fixed", "Recall@5: broken"], against)]
    return lines


def answered_wrong(rows: list[dict], verdicts: dict) -> str:
    if not verdicts:
        return "–"
    answerable = [r["id"] for r in rows if not r["refuse"]]
    found = sorted(i for i in answerable if score.answered_wrong(verdicts[i]))
    return f"{len(found)} of {len(answerable)}" + (f" ({', '.join(found)})" if found else "")


def correct_by_document(rows: list[dict], verdicts: dict) -> dict:
    marks = {}
    for r in rows:
        marks.setdefault(r["doc"], []).append(verdicts[r["id"]]["correct"] if verdicts else None)
    return {doc: (sum(m), len(m)) if verdicts else None for doc, m in marks.items()}


def by_document(docs: list[tuple[str, dict]]) -> list[str]:
    names_of = list(dict.fromkeys(doc for _, counts in docs for doc in counts))
    if len(names_of) < 2:
        return []
    return ["Correct by document:", "",
            *table(["Run", *names_of], [[name, *(of(counts.get(doc)) for doc in names_of)] for name, counts in docs]), ""]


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


SEARCHES = {  # what each variant in searching.py is, for a reader
    "vector only": "nearest by vector, as before",
    "+ fill": "and an opening passage no longer uses up a match's place",
    "+ keyword": "and Postgres keyword search",
    "+ reword": "and the question reworded three ways",
    "+ rerank": "and the best 30 put in order by a small model",
    "all four again": "the same once more, to see how much a repeat moves",
    "all but fill": "without the freed places",
    "all but keyword": "without keyword search",
    "all but reword": "without the rewording",
    "rerank reads 20": "re-ranking the best 20",
    "rerank reads 40": "re-ranking the best 40",
    "at once": "all four, with the question embedded and searched while it is reworded",
    "at once, keyword only": "the rewordings searched by keyword and not by vector",
    "at once, reads 20": "re-ranking the best 20",
    "one keyword query": "what the app does: the rewordings by keyword only, in one query with the question",
}
SEQUENTIAL = "search-dev"  # its times leave out embedding the question; its costs, cache writes


def searching_section(logs: list[Log]) -> list[str]:
    logs = [log for log in logs if log.header["kind"] == "searching" and log.header["finished"]
            and not log.header["name"].startswith(TRIAL)]
    if not logs:
        return []
    lines = ["", "## Ways to search", "",
             "Compared on the dev questions the documents answer, by where the right passages land, with no answers written. "
             "Each row is compared with the one named beside it. The model reading the passages isn't fully repeatable, so the "
             "same search can move by a question or two. The app does all four, and gives the answering model seven passages: the "
             f"document's first two and the five best matches. `{SEQUENTIAL}` ran one call after another. Its times leave out "
             "embedding the question, about 0.4 s, and its costs leave out OpenAI's charge for writing its prompt cache, at most a "
             "quarter more on what the small model reads. Every other log here includes both.", "",
             "The scooter question (\"I rented a scooter in Bali and crashed. Does my travel insurance pay?\") isn't one of the 40. "
             "Its column is the place of the motorcycling rule for DirectAsia, Etiqa and Singtel."]
    for log in logs:
        found = {name: searching.of_variant(log, name) for name in searching.VARIANTS}
        table_rows = []
        for name, rows in found.items():
            if not rows:
                continue
            dev = [r for i, r in rows.items() if not i.startswith("scooter-")]
            against = searching.VARIANTS[name][0]
            moved = ["–", "–"]
            if against:
                before, after = ({i: searching.found(r) for i, r in found[v].items() if not i.startswith("scooter-")}
                                 for v in (against, name))
                moved = [names(ids) for ids in score.changes(before, after)]
            table_rows.append([
                f"{name}: {SEARCHES[name]}", against or "–", *(of((sum(searching.found(r, k) for r in dev), len(dev))) for k in (5, 6)),
                *moved, ", ".join(str(rows[f"scooter-{doc}"]["ranks"][0] or "not found") for doc in sorted(searching.SCOOTER_RULE)),
                f"{score.percentile([r['ms'] for r in dev], 0.5):,}", f"{score.percentile([r['ms'] for r in dev], 0.95):,}",
                f"{sum(r['cost_usd'] for r in dev) / len(dev) * 1000:.2f}"])
        lines += ["", f"`{log.header['name']}`, commit `{log.header['commit'][:7]}`:", "",
                  *table(["Search", "Against", "Recall@5", "Recall@6", "Recall@5: fixed", "Recall@5: broken", "Scooter rule",
                          "Search p50 ms", "Search p95 ms", "Search US$ per 1,000"], table_rows)]
    return lines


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


def final_judge_section() -> list[str]:
    match = score.hand_agreement(score.HAND_FINAL)
    if not match:
        return []
    return ["", "### Ten more, from the final version", "",
            f"The author marked {match['n']} answers from `final-dev`, two of each type of question. Both of the judge's marks "
            f"match on **{match['both']} of {match['n']}**: correct on {match['correct']}, grounded on {match['grounded']}. "
            f"They differ on {names(match['differ'])}.", "",
            "This isn't a blind check: the author had seen the run's totals and a suggested set of marks before marking. "
            "Neither the rubric nor the marks were changed after comparing."]


def flag_section(runs: list[tuple[Log, dict]], questions: dict) -> list[str]:
    """Runs of a version that has the API's `refused` flag: it is set when the answer opens with this sentence."""
    rows = []
    for log, verdicts in runs:
        answers = log.of("question")
        refused = {r["id"]: r["answer"].startswith(REFUSED) for r in answers}
        if not verdicts or not any(refused.values()):
            continue
        no_answer = [r["id"] for r in answers if r["refuse"]]
        rows.append([log.header["name"], of((sum(not verdicts[i]["refused"] for i in no_answer), len(no_answer))),
                     of((sum(not refused[i] for i in no_answer), len(no_answer))),
                     of((sum(verdicts[i]["refused"] and not refused[i] for i in refused), len(refused)))])
    if not rows:
        return []
    return ["", "## Known limit: the `refused` flag", "",
            "The API's `refused` can be false on a reply whose text says the document doesn't settle the question, so the demo "
            "shows it as an answer. The tables above go by the judge, who reads the text.", "",
            *table(["Run", "No-answer questions answered, by the judge", "The same, by the flag",
                    "Judge says refused, flag says answered"], rows)]


def rubric_versions(tried: list[tuple[str, dict]]) -> list[str]:
    if len(tried) == 1:
        return ["One version of the rubric was tried."]
    return [f"{len(tried)} versions of the rubric were tried on these answers. Each later one was written after reading where "
            "the one before differed, so its agreement is not a fresh test.", "",
            *table(["Rubric", "Both marks", "Correct", "Grounded", "Differ on"],
                   [[f"`{rubric}`", *(of((m[k], m["n"])) for k in ("both", "correct", "grounded")), names(m["differ"])]
                    for rubric, m in tried])]


def causes_section(runs: list[tuple[Log, dict]]) -> list[str]:
    """Why each wrong answer was wrong, for the tax guide's runs and the final test run."""
    path = runlog.RUNS / "causes.csv"
    runs = [r for r in runs if r[0].header["name"].endswith("-tax") or r[0].header["name"] == "final-test"]
    if not runs or not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        causes = {(r["run"], r["id"]): r["cause"] for r in csv.DictReader(f)}
    rows = []
    for log, verdicts in runs:
        name = log.header["name"]
        wrong = sorted(i for i, v in verdicts.items() if not v["correct"])
        if set(wrong) != {i for run, i in causes if run == name}:
            raise SystemExit(f"runs/causes.csv doesn't name the wrong answers of {name}: {', '.join(wrong)}")
        rows += [[name, i, causes[name, i]] for i in wrong]
    return ["", "Why each wrong answer was wrong, written by hand after reading it:", "",
            *table(["Run", "Question", "Cause"], rows)]


TAX_NOTE = ["", "15 questions is a small set: 11 the guide answers and 4 it doesn't. Each version ran once, and nothing in the app "
            "was changed for this document or after seeing these scores."]


def unlogged() -> list[dict]:
    """Spending no log holds, as {what, usd}: estimates."""
    path = runlog.RUNS / "unlogged.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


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
                  "- **No-answer questions answered:** out of the questions the document doesn't answer only. 0 there doesn't mean "
                  "no wrong answers: a wrong answer to a question the document does answer is on its own line under each table.",
                  "- **Both places found:** for questions whose answer is in two places, both are in the first five.",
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
            lines += TAX_NOTE if split == "other" else []
            lines += causes_section(chosen)
    lines += reading_section(logs) + searching_section(logs) + judge_section() + final_judge_section()
    lines += flag_section([(log, score.judged(log.header["name"])) for log in runs], questions)

    estimates = unlogged()
    total = sum(log.cost() for log in logs) + sum(float(r["usd"]) for r in estimates)
    label = "**All runs and the estimates**" if estimates else "**All runs**"
    lines += ["", "## Spent on OpenAI", "",
              *table(["What", "US$"], [*([f"`{log.path.name}`", f"{log.cost():.4f}"] for log in logs),
                                       *([r["what"], f"about {float(r['usd']):.2f}, estimate"] for r in estimates),
                                       [label, f"**{total:.4f}** of {BUDGET_USD:.2f}"]])]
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
