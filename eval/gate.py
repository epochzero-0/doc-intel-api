"""Has this code been scored, and well enough to deploy? CI runs it before a deploy. It reads the committed logs and git:
no OpenAI key, no documents, no database, no cost.

    python eval/gate.py

Exits 1 unless a finished, judged dev run on the current questions was made by this code, and its counts are inside
eval/floor.json. "This code" is app/processing/ (by code_hash), app/chat.py and process_document_task in app/main.py; the
last two are compared through git with the run's own commit, so the checkout needs the whole history. With several such
runs, the newest one counts. The names in floor.json are those score.summary() gives, and each is a count of questions:

    {"at_least": {"correct": 0}, "at_most": {"wrong_answers": 0}}
"""
import ast
import json
import subprocess
import sys

import check_questions as cq
import runlog
import score
from code_hash import code_hash
from runlog import ROOT, TRIAL, Log

FLOOR = ROOT / "eval" / "floor.json"
SPLIT = "dev"
CHAT, MAIN, TASK = "app/chat.py", "app/main.py", "process_document_task"


class Blocked(Exception):
    pass


def at_commit(commit: str, path: str) -> str:
    """The file as it was in that commit, with LF line endings."""
    shown = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{path}"], capture_output=True)
    if shown.returncode:
        raise Blocked(f"git can't show {path} at {commit[:7]}. CI's checkout needs fetch-depth: 0, and the branch that "
                      "was scored has to be merged with a merge commit, not squashed.")
    return shown.stdout.decode("utf-8").replace("\r\n", "\n")


def now(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def task_source(main_py: str) -> str:
    for node in ast.parse(main_py).body:
        if getattr(node, "name", None) == TASK:
            return ast.get_source_segment(main_py, node)
    raise Blocked(f"there is no {TASK} in {MAIN}")


def changed_since(commit: str) -> list[str]:
    """Which of the two parts code_hash doesn't cover differ from the run's commit."""
    changed = [CHAT] if now(CHAT) != at_commit(commit, CHAT) else []
    if task_source(now(MAIN)) != task_source(at_commit(commit, MAIN)):
        changed.append(f"{TASK} in {MAIN}")
    return changed


def scored_run() -> Log:
    """The newest finished dev run of this code."""
    questions = runlog.sha(cq.digest([cq.EVAL / f for f in cq.FILES]))
    code = code_hash(ROOT)
    runs = []
    for path in sorted(runlog.RUNS.glob("*.jsonl")):
        if path.name.startswith((TRIAL, "judge-")):
            continue
        h = (log := Log.read(path)).header
        if h["kind"] == "run" and h["split"] == SPLIT and h["finished"] and not h["ids"] and not h["dirty"]:
            runs.append(log)
    same_code = [r for r in runs if r.header["code_hash"] == code]
    if not same_code:
        raise Blocked(f"no {SPLIT} run in runs/ was made by this app/processing/ ({code[:12]})")
    same = [r for r in same_code if r.header["questions"] == questions]
    if not same:
        raise Blocked("the questions changed since this code was scored")
    differ = {r.header["name"]: changed_since(r.header["commit"]) for r in same}
    same = [r for r in same if not differ[r.header["name"]]]
    if not same:
        raise Blocked("; ".join(f"{', '.join(what)} changed since {name}" for name, what in differ.items()))
    return max(same, key=lambda r: r.header["started"])


def floor() -> list[tuple[str, str, float]]:
    """(measure, at_least or at_most, number)."""
    if not FLOOR.exists():
        raise Blocked("there is no eval/floor.json")
    data = json.loads(FLOOR.read_text(encoding="utf-8"))
    rows = [(name, way, number) for way, measures in data.items() for name, number in measures.items()]
    if set(data) - {"at_least", "at_most"} or "correct" not in data.get("at_least", {}):
        raise Blocked('eval/floor.json holds "at_least" and "at_most", and "at_least" has to name "correct"')
    return rows


def main() -> int:
    try:
        rows = floor()
        run = scored_run()
        name = run.header["name"]
        verdicts = score.judged(name)
        if not verdicts:
            raise Blocked(f"{name} hasn't been judged to the end under this eval/rubric.md")
        summary = score.summary(run.of("question"), verdicts, score.load_questions())
        below = []
        for measure, way, number in rows:
            if not isinstance(summary.get(measure), (tuple, int, float)):
                raise Blocked(f"eval/floor.json names {measure}, which {name} has no number for")
            value = summary[measure]
            count = value[0] if isinstance(value, tuple) else value
            ok = count >= number if way == "at_least" else count <= number
            line = f"{measure} {score.of(value) if isinstance(value, tuple) else value}, {way.replace('_', ' ')} {number}"
            print(f"{'ok  ' if ok else 'FAIL'} {line}")
            if not ok:
                below.append(measure)
        if below:
            raise Blocked(f"{name} is outside eval/floor.json on {', '.join(below)}")
    except Blocked as e:
        print(f"BLOCKED: {e}")
        return 1
    print(f"ok: this code was scored in {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
