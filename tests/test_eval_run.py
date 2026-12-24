"""eval/run.py as its own process, on made-up PDFs and a fake OpenAI."""
import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import fitz
import pytest

from tests.conftest import TEST_DATABASE_URL
from app.openai_client import cost_usd
from app.processing import search, small_model
from tests.fake_openai import OUT_OF_CREDITS, FakeOpenAI

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

import run
import runlog
from code_hash import code_hash

BASELINE = ROOT.parent / "doc-intel-baseline"
DRIVER = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
folder = Path(sys.argv[2])
import {script}, runlog
runlog.RUNS = folder / "runs"
{setup}
sys.exit({script}.main(sys.argv[3:]))
"""
RUN_SETUP = 'run.PDFS, run.CORPUS, run.QUESTIONS = folder, folder / "corpus.csv", folder'


def question(id, **changes):
    return {"id": id, "split": "dev", "doc": "singtel", "type": "exclusion", "question": f"{id}: scooter crash?",
            "must_state": ["excluded"], "must_not_state": [], "gold": [{"page": 2, "terms": ["14. Motorcycling"]}],
            "refuse": False, "source": "own", **changes}


@pytest.fixture
def openai():
    return FakeOpenAI()


@pytest.fixture
def folder(tmp_path):
    with fitz.open() as pdf:
        for line in ("This policy does not cover any claims arising from", "14. Motorcycling; 15. Manual work"):
            pdf.new_page().insert_text((50, 50), line)
        pdf.save(tmp_path / "singtel.pdf")
    with (tmp_path / "corpus.csv").open("w", encoding="utf-8", newline="") as f:
        sha = hashlib.sha256((tmp_path / "singtel.pdf").read_bytes()).hexdigest()
        csv.writer(f).writerows([["id", "sha256", "url"], ["singtel", sha, "https://example.com/p.pdf"]])
    rows = [question("q001"), question("q002", gold=[{"page": 2, "terms": ["$500"]}]), question("q003", split="test")]
    (tmp_path / "questions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (tmp_path / "other.jsonl").write_text("", encoding="utf-8")
    return tmp_path


def script(name, setup, folder, openai, *args, url=TEST_DATABASE_URL):
    env = {**os.environ, "OPENAI_BASE_URL": openai.url, "OPENAI_API_KEY": "sk-test-fake", "EVAL_DATABASE_URL": url,
           "DATABASE_URL": "postgresql://nobody@remote.example.com/live"}
    return subprocess.run([sys.executable, "-X", "utf8", "-c", DRIVER.format(script=name, setup=setup),
                           str(ROOT / "eval"), str(folder), *args], capture_output=True, text=True, encoding="utf-8",
                          cwd=folder, env=env, timeout=120)


def ask(folder, openai, *extra, name="trial-a", ids="q001,q002", split="dev", **kw):
    return script("run", RUN_SETUP, folder, openai, "--name", name, "--split", split, "--ids", ids, *extra, **kw)


def lines(folder, name="trial-a"):
    return [json.loads(l) for l in (folder / "runs" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("app_dir", [ROOT, BASELINE], ids=["this", "baseline"])
def test_a_run_logs_what_was_found_and_no_passage_text(folder, openai, app_dir):
    if not app_dir.exists():
        pytest.skip("no baseline checkout beside this one")
    done = ask(folder, openai, "--app-dir", str(app_dir))
    assert done.returncode == 0, done.stderr
    header, load, first, second = lines(folder)
    model = "gpt-4o" if app_dir == BASELINE else search.ANSWER_MODEL
    # This version also rewords the question. The one passage is an opening one, so there is nothing to re-rank.
    small = [] if app_dir == BASELINE else [small_model.MODEL]
    assert header["models"] == sorted({model, *small, "text-embedding-3-small"}) and header["finished"]
    assert header["code_hash"] == code_hash(app_dir) and header["split"] == "dev" and len(header["commit"]) == 40
    assert (load["kind"], load["doc"], load["passages"], load["tokens_in"]) == ("load", "singtel", 1, 10)
    assert first["gold"] == [{"found": True, "rank": 1}] and second["gold"] == [{"found": False, "rank": None}]
    assert first["passages"][0]["index"] == 0 and first["answer"] == openai.answer
    assert first["tokens_in"] == 1010 + 1000 * len(small)
    assert first["cost_usd"] == pytest.approx(sum(cost_usd(m, 1000, 0, 100) for m in (model, *small)) + 10 * 0.02 / 1e6)
    assert "Manual work" not in (folder / "runs" / "trial-a.jsonl").read_text(encoding="utf-8")
    prompt = openai.requests[-1][1]["messages"][-1]["content"]
    assert "(File: singtel.pdf)" in prompt


def test_out_of_credits_stops_at_once_and_the_run_carries_on_later(folder, openai):
    openai.fail, openai.fail_path = (429, OUT_OF_CREDITS), "/chat/completions"
    stopped = ask(folder, openai)
    assert stopped.returncode != 0 and "no credits left" in stopped.stderr
    assert openai.count("/chat/completions") == 1
    header, *rows = lines(folder)
    assert not header["finished"] and [r["kind"] for r in rows] == ["load", "failed"]

    openai.fail = None
    assert ask(folder, openai).returncode == 0
    header, *rows = lines(folder)
    assert header["finished"] and [r["kind"] for r in rows] == ["load", "failed", "question", "question"]

    before = (folder / "runs" / "trial-a.jsonl").read_bytes()
    again = ask(folder, openai)
    assert again.returncode != 0 and "finished run" in again.stderr
    assert (folder / "runs" / "trial-a.jsonl").read_bytes() == before


def test_out_of_credits_while_loading_a_document(folder, openai):
    openai.fail = (429, OUT_OF_CREDITS)
    stopped = ask(folder, openai)
    assert "no credits left" in stopped.stderr and openai.count("/embeddings") == 1
    assert not (folder / "runs").exists()


def test_a_rate_limit_is_still_retried(folder, openai):
    openai.fail = (429, {"error": {"message": "slow down", "type": "requests", "code": "rate_limit_exceeded"}})
    assert ask(folder, openai).returncode != 0
    assert openai.count("/embeddings") > 1


@pytest.mark.parametrize("url", ["postgresql://u:p@db.example.com/live", "postgresql://u@localhost/x?host=db.example.com"])
def test_refuses_any_other_database(folder, openai, url):
    refused = ask(folder, openai, url=url)
    assert refused.returncode != 0 and "localhost" in refused.stderr and not openai.requests


@pytest.mark.parametrize("kw", [{"name": "baseline-dev"}, {"ids": "q003"}, {"name": "judge-x"}])
def test_refuses_a_part_run_under_a_real_name_and_a_question_from_another_split(folder, openai, kw):
    refused = ask(folder, openai, **kw)
    assert refused.returncode != 0 and "REFUSED" in refused.stderr and not openai.requests


def test_code_hash_ignores_line_endings_and_sees_a_change(tmp_path):
    folder = tmp_path / "app" / "processing"
    folder.mkdir(parents=True)
    (folder / "a.py").write_bytes(b"x = 1\ny = 2\n")
    first = code_hash(tmp_path)
    (folder / "a.py").write_bytes(b"x = 1\r\ny = 2\r\n")
    assert code_hash(tmp_path) == first
    (folder / "a.py").write_bytes(b"x = 1\ny = 3\n")
    assert code_hash(tmp_path) != first


def test_gold_rank():
    gold = [{"page": 1, "terms": ["excess", "$500"], "or": [{"page": 4, "terms": ["maximum S$500"]}]}]
    assert run.gold_ranks(gold, ["excess $50", "$500"]) == [{"found": False, "rank": None}]
    assert run.gold_ranks(gold, ["-", "the maximum S$500."]) == [{"found": True, "rank": 2}]
    assert run.gold_ranks(gold, ["-"] * 5 + ["$500 excess"]) == [{"found": False, "rank": 6}]


def test_citations():
    assert runlog.cited("Yes [2]. No [1][4], see [2, 3] and [5-6]. [sic] [2024 rules]") == [2, 1, 4, 3, 5, 6]


def test_copied_words():
    assert runlog.copied_words("It says we will not pay for skiing [1].", ["and WE will\nnot pay for diving"]) == 5
