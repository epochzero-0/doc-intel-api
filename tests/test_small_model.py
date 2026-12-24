"""Rewording and re-ranking, with a stand-in for the OpenAI client."""
import json
import threading
import time
from dataclasses import dataclass
from types import SimpleNamespace

import httpx
import openai
import pytest
from sqlalchemy import event

from app import chat, openai_client
from app.database import engine
from app.openai_client import Unavailable, record_calls, time_limit
from app.processing import small_model
from app.processing.embedder import get_embedding
from app.processing.search import Steps, select_context, start_rewording
from app.processing.small_model import MAX_WORDINGS, attempt, rerank, reword
from tests.conftest import register_and_login, upload
from tests.test_search import FILLER, QUESTION, add_document, add_user, db, first_version, picked, vector  # noqa: F401

ALL = Steps(fill=True, keyword=True, reword=True, rerank=True)
REQUEST = httpx.Request("POST", "http://openai.invalid")


def status(kind, code, name):
    return kind("no", response=httpx.Response(code, request=REQUEST), body={"code": name, "type": name})


OUT_OF_CREDITS = status(openai.RateLimitError, 429, "insufficient_quota")
BAD_KEY = status(openai.AuthenticationError, 401, "invalid_api_key")
SERVER_ERROR = status(openai.InternalServerError, 500, None)
BAD_REQUEST = status(openai.BadRequestError, 400, "unsupported_parameter")
TIMEOUT = openai.APITimeoutError(REQUEST)


@dataclass
class Reply:
    value: object


@pytest.fixture
def fake(monkeypatch):
    """fake.searches and fake.passages are what each step gets back: a value, or an error to raise."""
    fake = SimpleNamespace(searches=["formal words"], passages=[1], sent=[])

    def give(value):
        if isinstance(value, list) and value and all(isinstance(v, Reply) for v in value):
            value = value.pop(0).value  # one for each call
        if isinstance(value, Exception):
            raise value
        return value

    def complete(**kw):
        fake.sent.append(kw)
        name = kw["response_format"]["json_schema"]["name"]
        value = give(getattr(fake, name))
        content = value if value is None or isinstance(value, str) else json.dumps({name: value})
        return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
                               choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    def embeddings(**kw):
        fake.sent.append(kw)
        return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=10),
                               data=[SimpleNamespace(embedding=vector(1)) for _ in kw["input"]])

    monkeypatch.setattr(openai_client, "client", SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=complete)),
        embeddings=SimpleNamespace(create=embeddings)))
    monkeypatch.setattr(openai_client, "RETRY_WAIT_S", 0)
    return fake


def test_a_rewording_finds_what_the_question_does_not(db, fake):  # noqa: F811
    user = add_user(db)
    doc = add_document(db, user, FILLER + ["Motorcycling."], distances=[1, 2, 3, 4, 5, 6, 7, 8, 100])
    steps = Steps(keyword=True, reword=True)
    fake.searches = ["motorcycling"]
    assert 8 in dict(picked(select_context(db, QUESTION, user, doc, "scooter?", steps)))
    fake.searches = []
    assert 8 not in dict(picked(select_context(db, QUESTION, user, doc, "scooter?", steps)))


def test_rewordings_are_cleaned_and_capped(fake):
    fake.searches = ["q", " a  b ", "a b", "", "c", "d", "e"]
    assert reword("q") == ["a b", "c", "d"] and MAX_WORDINGS == 3


def test_the_models_order_comes_first_and_the_rest_keep_theirs(fake):
    fake.passages = [3, 3, 99, 0, -1, 1]
    assert rerank("q", ["a", "b", "c", "d"]) == [2, 0, 1, 3]


@pytest.mark.parametrize("reply", [None, "", "not json", "[]", "{}", '{"passages": 3}', '{"passages": "12"}', '{"passages": [[1]]}',
                                   '{"passages": ["2", null, true, 1.5]}', '{"passages": []}', '{"passages": null}'])
def test_a_malformed_ranking_keeps_the_merged_order(fake, reply):
    fake.passages = reply
    assert rerank("q", ["a", "b", "c"]) == [0, 1, 2]


@pytest.mark.parametrize("empty", [None, ""])
def test_an_empty_reply_is_asked_again_once_and_both_calls_are_paid_for(fake, empty):
    fake.passages = [Reply(empty), Reply([3, 1])]
    fake.searches = [Reply(empty), Reply(["formal words"])]
    with record_calls() as calls:
        assert rerank("q", ["a", "b", "c"]) == [2, 0, 1]
        assert reword("q") == ["formal words"]
    assert [c.step for c in calls] == ["rerank", "rerank", "reword", "reword"]
    assert all(c.cost_usd > 0 for c in calls)


def test_two_empty_replies_keep_the_merged_order_and_no_rewording(fake):
    fake.passages = fake.searches = None
    assert rerank("q", ["a", "b", "c"]) == [0, 1, 2] and reword("q") == []
    assert len(fake.sent) == 4


def test_asking_again_stays_within_the_steps_limit(fake, monkeypatch):
    monkeypatch.setattr(small_model, "RERANK_S", 0)
    fake.passages = [Reply(None), Reply([2, 1])]
    assert rerank("q", ["a", "b"]) == [0, 1] and len(fake.sent) == 0

    monkeypatch.setattr(small_model, "RERANK_S", 0.5)
    limits = []
    real = small_model.chat

    def slow(*args, **kw):
        limits.append(openai_client._time_left())
        time.sleep(0.2)
        return real(*args, **kw)

    monkeypatch.setattr(small_model, "chat", slow)
    assert rerank("q", ["a", "b"]) == [1, 0]
    assert limits[1] < 0.35 < limits[0]


@pytest.mark.parametrize("error", [SERVER_ERROR, BAD_REQUEST, TIMEOUT, ValueError("odd")])
def test_a_failing_step_never_fails_the_question(db, fake, error):  # noqa: F811
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    fake.searches = fake.passages = error
    assert picked(select_context(db, QUESTION, user, doc, "zzz", ALL)) == [
        (0, "opening"), (1, "opening"), (2, "match"), (3, "match"), (4, "match"), (5, "match"), (6, "match")]
    fake.searches = ["zzz too"]  # now only the ranking fails
    assert len(select_context(db, QUESTION, user, doc, "zzz", ALL)) == 7


@pytest.mark.parametrize("error", [OUT_OF_CREDITS, BAD_KEY])
@pytest.mark.parametrize("broken", ["searches", "passages"])
def test_no_credits_or_a_refused_key_does_fail_it(db, fake, error, broken):  # noqa: F811
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    setattr(fake, broken, error)
    with pytest.raises(Unavailable):
        select_context(db, QUESTION, user, doc, "zzz", ALL)


def test_a_step_stops_at_its_own_limit_and_never_adds_to_the_questions(fake):
    def slow():
        with record_calls():
            openai_client._within(openai_client._time_left(), lambda s: time.sleep(5))

    start = time.monotonic()
    assert attempt("x", 0.2, slow) is None
    with time_limit(0.2):
        assert attempt("x", 30, slow) is None
        assert openai_client._time_left() < 0.1
    assert time.monotonic() - start < 2


def test_each_call_is_logged_under_its_own_step(db, fake):  # noqa: F811
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    with record_calls() as calls:
        select_context(db, QUESTION, user, doc, "zzz", ALL)
    assert [c.step for c in calls] == ["reword", "rerank"]
    assert all(c.cost_usd > 0 for c in calls)


def test_every_step_stays_with_the_users_documents(db, fake):  # noqa: F811
    mine, other = add_user(db), add_user(db, "b@example.com")
    first = add_document(db, mine, ["umbrella one", "umbrella two"])
    second = add_document(db, mine, ["umbrella three"])
    theirs = add_document(db, other, ["umbrella secret"])
    assert {c.document_id for c, _ in select_context(db, QUESTION, mine, None, "umbrella", ALL)} == {first, second}
    assert {c.document_id for c, _ in select_context(db, QUESTION, mine, second, "umbrella", ALL)} == {second}
    assert select_context(db, QUESTION, mine, theirs, "umbrella", ALL) == []
    assert "secret" not in str(fake.sent)


def test_every_step_off_calls_no_model(db, fake):  # noqa: F811
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    assert select_context(db, QUESTION, user, doc, "q", Steps()) == first_version(db, user, doc)
    assert fake.sent == []


def test_the_prompts_name_no_subject():
    text = (small_model.REWORD + small_model.RERANK).lower()
    assert not [w for w in ("insur", "polic", "claim", "motorcycl", "luggage", "tax", "travel", "scooter") if w in text]


def test_the_app_runs_every_step_on_a_question(client, fake, monkeypatch):
    monkeypatch.setattr("app.processing.search.STEPS", ALL)
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    r = client.post("/documents/chat", headers=headers, json={"query": "launch code", "document_id": doc_id})
    assert r.status_code == 200 and [c["reason"] for c in r.json()["metadata"]["chunks"]] == ["opening"]
    fake.searches = OUT_OF_CREDITS
    r = client.post("/documents/chat", headers=headers, json={"query": "launch code", "document_id": doc_id})
    assert r.status_code == 503


def slow(work, seconds):
    def later(**kw):
        time.sleep(seconds)
        return work(**kw)
    return later


@pytest.fixture
def slow_openai(fake, monkeypatch):
    """Each call takes 0.4 s."""
    openai_now = openai_client.client
    openai_now.chat.completions.create = slow(openai_now.chat.completions.create, 0.4)
    openai_now.embeddings.create = slow(openai_now.embeddings.create, 0.4)
    monkeypatch.setattr(chat, "get_embedding", get_embedding)
    monkeypatch.setattr("app.processing.search.STEPS", ALL)
    return fake


def test_the_question_is_embedded_while_it_is_reworded(db, slow_openai):  # noqa: F811
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    start = time.monotonic()
    with record_calls() as calls:
        chat.answer_question(db, "zzz", user, doc)
    assert time.monotonic() - start < 1.15  # three calls of 0.4 s, two of them at once
    assert sorted(c.step for c in calls) == ["embed", "rerank", "reword"]


def test_the_questions_clock_runs_in_the_thread(slow_openai):
    start = time.monotonic()
    with time_limit(0.1):
        wordings = start_rewording("q")
    assert wordings() == [] and time.monotonic() - start < 0.35


def test_no_credits_in_the_thread_reaches_the_caller(slow_openai):
    slow_openai.searches = OUT_OF_CREDITS
    with record_calls() as calls, pytest.raises(Unavailable) as error:
        start_rewording("q")()
    assert error.value.cause == "insufficient_quota" and [c.error for c in calls] == ["insufficient_quota"]


def test_only_the_callers_thread_uses_the_database(db, slow_openai):  # noqa: F811
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    threads = set()

    def seen(*args):
        threads.add(threading.get_ident())

    event.listen(engine, "before_cursor_execute", seen)
    try:
        chat.answer_question(db, "zzz", user, doc)
    finally:
        event.remove(engine, "before_cursor_execute", seen)
    assert threads == {threading.get_ident()}


def test_a_question_takes_one_database_connection(client, slow_openai):
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    held, most = set(), []

    def out(connection, record, proxy):
        held.add(id(record))
        most.append(len(held))

    def back(connection, record):
        held.discard(id(record))

    event.listen(engine, "checkout", out)
    event.listen(engine, "checkin", back)
    try:
        r = client.post("/documents/chat", headers=headers, json={"query": "launch code", "document_id": doc_id})
    finally:
        event.remove(engine, "checkout", out)
        event.remove(engine, "checkin", back)
    assert r.status_code == 200 and max(most) == 1
