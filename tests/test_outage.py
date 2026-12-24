"""OpenAI slow, down or refusing the account. The real client talks to a real server on this machine that misbehaves;
only the limits are shortened."""
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import chat, main, openai_client
from app.database import SessionLocal
from app.models import Document
from app.processing.embedder import get_embedding, get_embeddings
from app.processing.search import generate_answer
from tests.conftest import register_and_login, upload
from tests.test_demo import DEMO_EMAIL, QUERY, add_document, ask, demo_headers, no_grounded_check, rows  # noqa: F401

LIMIT_S = 2.0
SLACK_S = 1.0  # the database and this machine
UNAVAILABLE = {
    "code": "answer_unavailable", "detail": "The answer service isn't responding. Try again in a minute."}
VECTORS = {"object": "list", "model": "m", "data": [{"object": "embedding", "index": 0, "embedding": [0.1] * 1536}],
           "usage": {"prompt_tokens": 5, "total_tokens": 5}}
ANSWER = {"id": "x", "object": "chat.completion", "created": 0, "model": "m",
          "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(
              {"checks": [], "outcome": "answered", "answer": [{"text": "No.", "passages": [1]}], "nearest": [1]})}}],
          "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}}


def reply(status=200, body=None, after=0.0, **headers):
    def act(handler):
        time.sleep(after)
        data = json.dumps(body).encode()
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(data)))
        for name, value in headers.items():
            handler.send_header(name.replace("_", "-"), value)
        handler.end_headers()
        handler.wfile.write(data)
    return act


def refuse(status, code=None, kind=None, **headers):
    return reply(status, {"error": {"message": "secret-in-the-message", "code": code, "type": kind}}, **headers)


def hang(handler):
    handler.server.over.wait(20)


def trickle(handler):
    """A byte every 0.1 s, so no single read ever times out."""
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", "100000")
    handler.end_headers()
    while not handler.server.over.wait(0.1):
        handler.wfile.write(b" ")
        handler.wfile.flush()


def hang_up(handler):
    handler.close_connection = True
    handler.connection.shutdown(socket.SHUT_RDWR)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self):
        self.over = threading.Event()
        self.embed, self.answer = [reply(body=VECTORS)], [reply(body=ANSWER)]  # the last one repeats
        self.seen = []
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", 0), Handler)

    def handle_error(self, request, client_address):
        pass  # the client gave up on a reply, which is the point


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        step = "embed" if self.path.endswith("/embeddings") else "answer"
        with self.server.lock:
            self.server.seen.append(step)
            actions = getattr(self.server, step)
            act = actions.pop(0) if len(actions) > 1 else actions[0]
        act(self)

    def log_message(self, *_):
        pass


@pytest.fixture
def server(monkeypatch):
    server = Server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    real = openai_client.client
    monkeypatch.setattr(
        openai_client, "client", real.with_options(base_url=f"http://127.0.0.1:{server.server_port}/v1"))
    monkeypatch.setattr(openai_client, "QUESTION_S", LIMIT_S)
    monkeypatch.setattr(openai_client, "TIMEOUT_S", LIMIT_S * 0.75)  # as 30 is to 40
    monkeypatch.setattr(openai_client, "RETRY_WAIT_S", 0.05)
    yield server
    server.over.set()
    server.shutdown()
    server.server_close()


@pytest.fixture
def policy(client, demo_headers, server, monkeypatch):  # noqa: F811
    """A demo document, uploaded with the fake embedding; the questions after it use the real one."""
    doc_id = add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", "14. Motorcycling is excluded.")
    monkeypatch.setattr(main, "get_embedding", get_embedding)
    monkeypatch.setattr(main, "get_embeddings", get_embeddings)
    monkeypatch.setattr(chat, "get_embedding", get_embedding)
    monkeypatch.setattr(chat, "generate_answer", generate_answer)
    return doc_id


@pytest.fixture(params=["/demo/chat", "/documents/chat", "/documents/search"])
def route(request):
    return request.param


@pytest.fixture
def post(client, policy, demo_headers, route):  # noqa: F811
    """Asks on each route in turn; returns the response and how long it took."""
    def send():
        body = {"document": "singtel", "query": QUERY} if route == "/demo/chat" else {
            "query": QUERY, "document_id": policy}
        start = time.perf_counter()
        r = client.post(route, json=body, headers=None if route == "/demo/chat" else demo_headers)
        return r, time.perf_counter() - start
    return send


ROUTE_NAME = {"/demo/chat": "demo", "/documents/chat": "chat", "/documents/search": "search"}


# --- slow or down

def test_a_working_server_answers_on_every_route(post, route, server):
    r, _ = post()
    assert r.status_code == 200
    assert rows()[-1].route == ROUTE_NAME[route] and rows()[-1].status == 200
    assert server.seen == (["embed"] if route == "/documents/search" else ["embed", "answer"])


@pytest.mark.parametrize("fault", [hang, trickle])
def test_a_server_that_never_finishes_is_a_503_inside_the_limit(post, route, server, fault):
    server.embed = [fault]
    r, took = post()
    assert (r.status_code, r.json()) == (503, UNAVAILABLE)
    assert LIMIT_S * 0.75 < took < LIMIT_S + SLACK_S
    (row,) = rows()
    assert (row.route, row.status, row.error) == (ROUTE_NAME[route], 503, "APITimeoutError")


@pytest.mark.parametrize("fault, error", [
    (hang_up, "APIConnectionError"), (refuse(500), "InternalServerError"), (refuse(503), "InternalServerError")])
def test_a_server_that_fails_is_a_503(post, server, fault, error):
    server.embed = [fault]
    r, _ = post()
    assert (r.status_code, r.json()) == (503, UNAVAILABLE)
    assert (rows()[0].status, rows()[0].error) == (503, error)
    assert server.seen == ["embed"] * 2


def test_nothing_listening_is_a_503(post, server):
    server.over.set()
    server.shutdown()
    server.server_close()
    r, took = post()
    assert (r.status_code, r.json()) == (503, UNAVAILABLE)
    assert took < LIMIT_S + SLACK_S
    assert rows()[0].error in ("APIConnectionError", "APITimeoutError")


def test_the_limit_is_on_the_question_not_on_one_call(client, policy, server):
    server.embed = [reply(body=VECTORS, after=LIMIT_S * 0.6)]  # in time by itself
    server.answer = [hang]
    start = time.perf_counter()
    r = ask(client)
    assert (r.status_code, r.json()) == (503, UNAVAILABLE)
    assert time.perf_counter() - start < LIMIT_S + SLACK_S
    (row,) = rows()
    assert (row.status, row.error, row.tokens_in) == (503, "APITimeoutError", 5)  # the embedding is still paid for
    assert 0.01 <= row.cost_usd < 0.0101  # an answer nobody waited for may still be charged
    assert row.ms_steps["embed"] >= 1000 and row.ms_steps["answer"] < 1000


def test_one_failure_is_retried_and_answered(client, policy, server):
    server.answer = [refuse(500), reply(body=ANSWER)]
    r = ask(client)
    assert (r.status_code, r.json()["answer"]) == (200, "No [1].")
    assert server.seen == ["embed", "answer", "answer"]


def test_a_503_does_not_use_up_a_question(client, policy, server):
    server.answer = [refuse(401, "invalid_api_key"), reply(body=ANSWER)]
    assert ask(client).status_code == 503
    assert ask(client).json()["remaining_today"] == 9


# --- the account

@pytest.mark.parametrize("status, code, kind, logged", [
    (429, "credit_balance_exhausted", "billing", "credit_balance_exhausted"),
    (429, "insufficient_quota", "insufficient_quota", "insufficient_quota"),
    (429, None, "insufficient_quota", "insufficient_quota"),
    (401, "invalid_api_key", None, "invalid_api_key"),
    (401, None, None, "AuthenticationError"),
    (403, None, None, "PermissionDeniedError")])
def test_a_refused_account_is_a_503_logged_by_name_and_not_retried(post, server, caplog, status, code, kind, logged):
    server.embed = [refuse(status, code, kind)]
    r, took = post()
    assert (r.status_code, r.json()) == (503, UNAVAILABLE)
    assert took < LIMIT_S * 0.75
    assert server.seen == ["embed"]
    assert (rows()[0].status, rows()[0].error) == (503, logged)
    assert f"openai embed: {logged} (status {status}" in caplog.text
    assert "secret-in-the-message" not in caplog.text


def test_a_rate_limit_is_retried_after_the_wait_it_asks_for(client, policy, server):
    server.answer = [refuse(429, "rate_limit_exceeded", retry_after="0.5"), reply(body=ANSWER)]
    start = time.perf_counter()
    assert ask(client).status_code == 200
    assert time.perf_counter() - start >= 0.5


def test_a_rate_limit_longer_than_the_time_left_fails_at_once(client, policy, server):
    server.answer = [refuse(429, "rate_limit_exceeded", retry_after="60")]
    start = time.perf_counter()
    assert ask(client).status_code == 503
    assert time.perf_counter() - start < LIMIT_S * 0.75
    assert (server.seen, rows()[0].error) == (["embed", "answer"], "RateLimitError")


# --- our own bugs

@pytest.mark.parametrize("status, error", [(400, "BadRequestError"), (404, "NotFoundError")])
def test_a_request_openai_rejects_stays_a_500(client, policy, server, status, error):
    server.answer = [refuse(status)]
    with pytest.raises(Exception) as raised:
        ask(client)
    assert type(raised.value).__name__ == error
    assert (rows()[0].status, rows()[0].error, server.seen) == (500, error, ["embed", "answer"])


# --- reading an uploaded document

def test_an_upload_is_not_a_question_but_does_not_hang(client, policy, demo_headers, server, monkeypatch):  # noqa: F811
    server.embed = [hang]
    monkeypatch.setattr(openai_client, "QUESTION_S", 0.0)  # would fail every call if it applied
    start = time.perf_counter()
    doc_id = upload(client, demo_headers)
    took = time.perf_counter() - start
    assert LIMIT_S * 1.5 <= took < LIMIT_S * 1.5 + SLACK_S  # two whole attempts, then it gives up
    with SessionLocal() as db:
        assert db.get(Document, doc_id).status == "failed"
    assert rows() == []


def test_an_upload_works_with_no_question_time_at_all(client, policy, demo_headers, server, monkeypatch):  # noqa: F811
    monkeypatch.setattr(openai_client, "QUESTION_S", 0.0)
    doc_id = upload(client, demo_headers)
    with SessionLocal() as db:
        assert db.get(Document, doc_id).status == "completed"


def test_a_block_can_have_its_own_limit_or_none(server):
    server.embed = [hang]
    start = time.perf_counter()
    with openai_client.time_limit(0.3), pytest.raises(openai_client.Unavailable, match="APITimeoutError"):
        openai_client.embed(["a"])
    assert time.perf_counter() - start < 0.3 + SLACK_S
    server.embed = [reply(body=VECTORS)]
    with openai_client.time_limit(0), pytest.raises(openai_client.Unavailable, match="no_time_left"):
        openai_client.embed(["a"])
    with openai_client.time_limit(0), openai_client.time_limit(None):
        assert len(openai_client.embed(["a"])) == 1


def test_the_limits_leave_time_for_the_rest_of_the_45_seconds():
    assert openai_client.QUESTION_S <= 40 and openai_client.TIMEOUT_S <= openai_client.QUESTION_S
    assert openai_client.client.max_retries == 0  # the library's retries don't know about the limit
