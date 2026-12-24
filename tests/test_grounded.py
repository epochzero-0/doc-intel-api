"""The background check on 1 in 5 demo answers, and that it marks the way eval/ does."""
import json
import re
import sys
from pathlib import Path

import pytest

from app import chat, demo, openai_client
from app.openai_client import cost_usd
from app.processing.search import ANSWER_MODEL
from tests.test_demo import DEMO_EMAIL, QUERY, add_document, ask, demo_headers, no_grounded_check, rows, singtel  # noqa: F401
from tests.test_outage import LIMIT_S, hang, policy, refuse, reply, server  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

import judge
import runlog

ANSWER_COST = cost_usd("text-embedding-3-small", 5, 0, 0) + cost_usd(ANSWER_MODEL, 100, 0, 10)
SHARE = demo.CHECK_SHARE
CHECK_COST = cost_usd("gpt-6.2-sol", 900, 0, 200, tokens_written=400)


def verdict(*supported, content=None):
    claims = {"claims": [{"claim": f"claim {i}", "reason": "r", "supported": s} for i, s in enumerate(supported)]}
    return reply(body={
        "id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": [{
            "index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps(claims) if content is None else content}}],
        "usage": {"prompt_tokens": 900, "completion_tokens": 200, "total_tokens": 1100,
                  "prompt_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 400}}})


@pytest.fixture
def always(no_grounded_check, monkeypatch):  # noqa: F811
    monkeypatch.setattr(demo, "CHECK_SHARE", 1.0)


@pytest.fixture
def checked(client, policy, server, always, monkeypatch):  # noqa: F811
    """Asks one question whose check gets this reply. TestClient returns once the background check is done."""
    monkeypatch.setattr(demo, "CHECK_S", LIMIT_S)

    def go(fault):
        server.answer = [server.answer[0], fault]
        r = ask(client)
        assert (r.status_code, r.json()["answer"], r.json()["refused"]) == (200, "No [1].", False)
        return rows()[-1]
    return go


@pytest.mark.parametrize("supported, grounded", [((True, True), True), ((True, False), False), ((), None)])
def test_the_result_and_its_cost_go_on_the_questions_row(checked, caplog, supported, grounded):
    row = checked(verdict(*supported))
    assert row.grounded is grounded
    assert row.cost_usd == pytest.approx(ANSWER_COST + CHECK_COST)
    assert (row.tokens_in, "grounded" in row.ms_steps) == (105, False)  # what the visitor waited for, and no more
    assert ("1 of 2 claims not supported: ['claim 1']" in caplog.text) == (grounded is False)


@pytest.mark.parametrize("fault, cost, logged", [
    (refuse(500), 0, "InternalServerError"), (refuse(401, "invalid_api_key"), 0, "invalid_api_key"),
    (refuse(400), 0, "BadRequestError"), (hang, 0, "APITimeoutError"),
    (verdict(content="not json"), CHECK_COST, "didn't fit"), (verdict(content=""), CHECK_COST, "didn't fit")])
def test_a_failed_check_leaves_the_answer_alone_and_grounded_null(checked, caplog, fault, cost, logged):
    row = checked(fault)
    assert (row.status, row.error, row.grounded) == (200, None, None)
    assert row.cost_usd == pytest.approx(ANSWER_COST + cost)
    assert "grounded check failed" in caplog.text and logged in caplog.text
    if logged == "invalid_api_key":
        assert "secret-in-the-message" not in caplog.text


def test_a_missing_rubric_fails_the_check_not_the_answer(checked, monkeypatch, caplog):
    monkeypatch.setattr(demo, "RUBRIC", ROOT / "nowhere.md")
    row = checked(verdict(True))
    assert (row.status, row.grounded) == (200, None) and row.cost_usd == pytest.approx(ANSWER_COST)
    assert "FileNotFoundError" in caplog.text


def test_the_check_has_its_own_time_not_what_the_question_left(client, singtel, always, monkeypatch):  # noqa: F811
    left, held = [], []

    def judge_reply(*_, **__):
        left.append(openai_client._time_left())
        held.append(rows()[-1].cost_usd)
        return '{"claims": []}'
    monkeypatch.setattr(openai_client, "QUESTION_S", 5)
    monkeypatch.setattr(demo, "chat", judge_reply)
    assert ask(client).status_code == 200
    assert 55 < left[0] <= 60
    assert held == [0.01] and rows()[-1].cost_usd == pytest.approx(0)  # held against the cap while it ran


@pytest.mark.parametrize("answer, sampled", [
    ("I don't have enough information in your documents.", False),
    ("I don't have enough information in your documents. Motorcycling is excluded [1].", True),
    ("Motorcycling is excluded.", True)])
def test_a_plain_refusal_is_not_sampled(client, singtel, always, monkeypatch, answer, sampled):  # noqa: F811
    seen = []
    monkeypatch.setattr(demo, "check_grounded", lambda *a: seen.append(a))
    monkeypatch.setattr(chat, "generate_answer", lambda q, c: answer)
    ask(client)
    assert bool(seen) == sampled


def test_a_question_a_limit_stopped_is_not_sampled(client, singtel, always, monkeypatch):  # noqa: F811
    seen = []
    monkeypatch.setattr(demo, "check_grounded", lambda *a: seen.append(a))
    monkeypatch.setattr("app.limits.QUESTIONS_PER_DAY", 0)
    assert ask(client).status_code == 429
    monkeypatch.undo()
    assert seen == []


def test_one_in_five_is_sampled(client, singtel, monkeypatch, no_grounded_check):  # noqa: F811
    seen, draws = [], iter([0.0, 0.19, 0.2, 0.5, 0.99])
    monkeypatch.setattr(demo, "CHECK_SHARE", SHARE)
    monkeypatch.setattr(demo, "check_grounded", lambda row_id, *_: seen.append(row_id))
    monkeypatch.setattr(demo.random, "random", lambda: next(draws))
    for _ in range(5):
        ask(client)
    assert seen == [r.id for r in rows()[:2]]


# --- the same as eval/

def test_the_demo_marks_by_section_4_of_the_rubric_word_for_word():
    rubric = (ROOT / "eval" / "rubric.md").read_text(encoding="utf-8")
    section = rubric[rubric.index("## 4. Claims"):]
    assert "\n## " not in section  # it's the last one
    assert demo.check_instructions() == demo.CHECK_INTRO + section
    said = " ".join(rubric.split())
    for sentence in ("You mark one answer that a program gave to a question about one document.",
                     "Mark only what the answer says. Don't use what you know about the subject.",
                     "Never quote more than ten words of a passage in a reason."):
        assert sentence in said and sentence in demo.CHECK_INTRO


def test_the_image_gets_the_rubric():
    copied = "COPY eval/rubric.md ./eval/rubric.md"
    assert copied in (ROOT / "Dockerfile").read_text(encoding="utf-8")
    ignored = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert not {"eval", "eval/", "eval/rubric.md", "*.md", "**/*.md"} & set(ignored)


def test_the_same_model_effort_and_shape_of_a_claim():
    assert (demo.CHECK_MODEL, demo.CHECK_EFFORT) == (judge.MODEL, judge.EFFORT)
    assert demo.Claim.model_json_schema() == judge.Claim.model_json_schema()
    assert openai_client.CACHE_WRITE[judge.MODEL] == judge.CACHE_WRITE


@pytest.mark.parametrize("answer", [
    "No [1].", "a [1, 2] b [2-4]", "a [1][3]\n\nSources:\nx.pdf", "[2–3]; [9]", "no citation", "[0] [1; 2]", "[1-99]"])
def test_the_judge_sees_the_same_question_answer_and_passages(answer):
    texts = [f"passage {i}" for i in range(1, 6)]
    result = {"answer": answer, "metadata": {"chunks": [{"content": t} for t in texts]}}
    numbers = runlog.cited(answer)
    assert demo.cited(answer) == numbers
    theirs = judge.judge_input({"question": "q", "must_state": [], "must_not_state": []}, answer,
                               [(n, texts[n - 1]) for n in numbers if 1 <= n <= 5])
    theirs = re.sub(r"<must_state>.*</must_not_state>\n\n", "", theirs, flags=re.S)
    assert demo.check_input("q", result) == theirs
