"""eval/gate.py as CI runs it: its own process, in a made-up repo with a made-up app, questions and logs."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_eval_run import question

import judge
from check_questions import FILES, digest
from code_hash import code_hash
from runlog import Log, file_sha, sha

REAL = Path(__file__).resolve().parent.parent
FLOOR = {"at_least": {"correct": 2, "grounded": 2, "recall": 1}, "at_most": {"wrong_answers": 0}}
IDS = ("q001", "q002", "q003")
APP = {
    "app/processing/search.py": 'PROMPT = "Use only the passages."\n',
    "app/chat.py": 'NOTHING_FOUND = "Nothing found."\n',
    "app/main.py": 'HOME = "welcome"\n\n\ndef process_document_task(doc_id, key):\n    chunks = split(key)\n    save(chunks)\n',
}


def git(folder, *args):
    who = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false")
    done = subprocess.run(["git", *who, *args], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


class Repo:
    def __init__(self, root):
        self.root = root

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "x")
        return git(self.root, "rev-parse", "HEAD")

    def edit(self, path, old, new):
        file = self.root / path
        body = file.read_text(encoding="utf-8")
        assert old in body
        file.write_text(body.replace(old, new, 1), encoding="utf-8")

    def floor(self, value):
        (self.root / "eval" / "floor.json").write_text(json.dumps(value), encoding="utf-8")

    def score(self, name="final-dev", right=IDS, started="1", judged=True, **header):
        """What a scoring session leaves: a run of the code as committed now, its verdicts, and a commit."""
        header = {"kind": "run", "name": name, "commit": git(self.root, "rev-parse", "HEAD"), "dirty": False,
                  "split": "dev", "ids": None, "code_hash": code_hash(self.root), "started": started, "finished": "x",
                  "questions": sha(digest([self.root / "eval" / f for f in FILES])), **header}
        rows = [{"kind": "question", "id": i, "type": "refuse" if i == "q003" else "exclusion", "refuse": i == "q003",
                 "answer": "No [1].", "ms": 100, "cost_usd": 0.004, "passages": [{"id": 1, "pages": [2, 2]}],
                 "gold": [] if i == "q003" else [{"found": True, "rank": 1}]} for i in IDS]
        log = Log(self.root / "runs" / f"{name}.jsonl", header, rows)
        log.save()
        if judged:
            verdicts = [{"kind": "verdict", "id": i, "correct": i in right, "grounded": True,
                         "refused": i == "q003" and i in right} for i in IDS]
            Log(self.root / "runs" / f"judge-{name}.{judge.rubric_hash()}.jsonl",
                {"kind": "judge", "run_sha": file_sha(log.path), "finished": "x"}, verdicts).save()
        return self.commit()

    def gate(self, root=None):
        """(exit code, what it printed), with no key and no database set."""
        env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "DATABASE_URL", "EVAL_DATABASE_URL")}
        done = subprocess.run([sys.executable, "-X", "utf8", "eval/gate.py"], cwd=root or self.root, env=env,
                              capture_output=True, text=True, encoding="utf-8")
        assert not done.stderr, done.stderr
        return done.returncode, done.stdout


@pytest.fixture(autouse=True)
def fresh_db():
    """These tests need no database."""


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    for path, body in APP.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    shutil.copytree(REAL / "eval", root / "eval", ignore=shutil.ignore_patterns("__pycache__", "floor.json", "review*"))
    (root / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    rows = [question(i) for i in IDS[:2]] + [question("q003", type="refuse", refuse=True, gold=[], must_state=[])]
    (root / "eval" / "questions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (root / "eval" / "other.jsonl").write_text("", encoding="utf-8")
    git(tmp_path, "init", "-q", "repo")
    repo = Repo(root)
    repo.floor(FLOOR)
    repo.commit()
    return repo


def test_code_that_was_scored_well_enough_passes(repo):
    repo.score()
    code, out = repo.gate()
    assert code == 0 and "this code was scored in final-dev" in out and "ok   correct 3 of 3, at least 2" in out


@pytest.mark.parametrize("path, old, new, said", [
    ("app/processing/search.py", "Use only", "Use", "no dev run"),  # the prompt
    ("app/chat.py", "Nothing found", "Sorry", "app/chat.py changed since final-dev"),
    ("app/main.py", "save(chunks)", "save(chunks[1:])",
     "process_document_task in app/main.py changed since final-dev"),
    ("eval/questions.jsonl", "scooter crash?", "scooter?", "the questions changed"),
    ("eval/rubric.md", "#", "##", "hasn't been judged"),
])
def test_one_changed_line_is_blocked_until_it_is_scored(repo, path, old, new, said):
    repo.score()
    repo.edit(path, old, new)
    repo.commit()
    code, out = repo.gate()
    assert code == 1 and "BLOCKED" in out and said in out, out


def test_scoring_the_changed_code_unblocks_it(repo):
    repo.score()
    repo.edit("app/chat.py", "Nothing found", "Sorry")
    repo.commit()
    assert repo.gate()[0] == 1
    repo.score("next-dev", started="2")
    code, out = repo.gate()
    assert code == 0 and "scored in next-dev" in out


def test_the_rest_of_main_py_can_change(repo):
    repo.score()
    repo.edit("app/main.py", "welcome", "hello")
    repo.commit()
    assert repo.gate()[0] == 0


@pytest.mark.parametrize("floor, said", [
    ({"at_least": {"correct": 3}}, "outside eval/floor.json on correct"),
    ({"at_least": {"correct": 1}, "at_most": {"wrong_answers": 0}}, "outside eval/floor.json on wrong_answers"),
    ({"at_least": {"correct": 1, "charm": 1}}, "names charm"),
    ({"at_most": {"wrong_answers": 1}}, "has to name"),
    ({}, "has to name"),
])
def test_a_run_outside_the_floor_or_a_floor_that_checks_nothing_is_blocked(repo, floor, said):
    repo.score(right=("q001", "q002"))
    repo.floor(floor)
    code, out = repo.gate()
    assert code == 1 and said in out, out


def test_no_floor_is_blocked(repo):
    repo.score()
    (repo.root / "eval" / "floor.json").unlink()
    code, out = repo.gate()
    assert code == 1 and "no eval/floor.json" in out


def test_a_newer_worse_run_is_the_one_that_counts(repo):
    repo.score("good-dev", started="1")
    repo.score("worse-dev", started="2", right=("q001",))
    code, out = repo.gate()
    assert code == 1 and "worse-dev is outside" in out


@pytest.mark.parametrize("name, header", [
    ("final-test", {"split": "test"}), ("trial-now", {}), ("some-dev", {"ids": ["q001"]}), ("half-dev", {"finished": None}),
    ("dirty-dev", {"dirty": True})])
def test_runs_that_do_not_count(repo, name, header):
    repo.score(name, **header)
    code, out = repo.gate()
    assert code == 1 and "no dev run" in out


def test_a_run_that_is_not_judged_is_blocked(repo):
    repo.score(judged=False)
    code, out = repo.gate()
    assert code == 1 and "hasn't been judged" in out


def test_a_checkout_without_the_history_says_what_it_needs(repo, tmp_path):
    repo.score()
    git(tmp_path, "clone", "-q", "--depth", "1", repo.root.as_uri(), "shallow")
    code, out = repo.gate(tmp_path / "shallow")
    assert code == 1 and "fetch-depth: 0" in out
    git(tmp_path, "clone", "-q", repo.root.as_uri(), "whole")
    assert repo.gate(tmp_path / "whole")[0] == 0


def test_the_real_task_is_found():
    import gate

    assert gate.task_source(gate.now(gate.MAIN)).startswith(f"def {gate.TASK}(")


def test_ci_fetches_the_history_the_gate_needs():
    ci = (REAL / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    test_job = ci[ci.index("  test:"):ci.index("  deploy:")]
    assert "fetch-depth: 0" in test_job and "run: python eval/gate.py" in test_job and "needs: test" in ci
