"""The MCP server, asked by the library's own client over HTTP: the real app under uvicorn, on a free port."""
import asyncio
import json
import random
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import Client
from sqlalchemy import inspect, text

from app import chat, limits, main, mcp_server, openai_client
from app.database import Base, SessionLocal, engine
from app.models import Chunk
from app.processing import search as app_search
from app.processing.embedder import get_embedding
from app.processing.search import Steps
from tests.conftest import SECRET, register_and_login
from tests.fake_openai import FakeOpenAI
from tests.test_demo import DEMO_EMAIL, add, add_document, ask, demo_headers, rows, singtel, someone_elses  # noqa: F401

ALL_STEPS = Steps(fill=True, keyword=True, reword=True, rerank=True)
QUESTION = "Is a scooter crash covered?"
LONG = " ".join(f"{n}. Rule number {n} of this document, and what it says about case {n * 7}." for n in range(1, 160))


def vector(words: str) -> list[float]:
    """The same for the same text, so passages have a real order, unlike the constant one in conftest."""
    picker = random.Random(words.replace("\n", " "))
    return [picker.uniform(-1, 1) for _ in range(1536)]


@pytest.fixture(autouse=True)
def vectors(no_openai, monkeypatch):
    for module in (main, chat, mcp_server):
        monkeypatch.setattr(module, "get_embedding", vector)
    monkeypatch.setattr(main, "get_embeddings", lambda texts: [vector(words) for words in texts])


class Server:
    """One for the whole file: starting it takes a second."""

    def __init__(self):
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.drop_all(bind=engine)
        config = uvicorn.Config(main.app, host="127.0.0.1", port=0, log_config=None)
        self.uvicorn = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.uvicorn.run, daemon=True)
        self.thread.start()
        end = time.monotonic() + 20
        while not self.uvicorn.started:
            assert self.thread.is_alive() and time.monotonic() < end, "the app did not start"
            time.sleep(0.05)
        self.tables_at_start = set(inspect(engine).get_table_names())
        self.port = self.uvicorn.servers[0].sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"

    def stop(self):
        self.uvicorn.should_exit = True
        self.thread.join(timeout=20)
        assert not self.thread.is_alive()


@pytest.fixture(scope="module")
def server():
    server = Server()
    yield server
    server.stop()


@pytest.fixture(params=["2026-07-28", "legacy"])
def protocol(request):
    """Newer clients send no session. Older ones shake hands first."""
    return request.param


@pytest.fixture
def tool(server):
    """Calls one tool; returns the library's result."""
    def call(name, protocol="auto", **arguments):
        async def run():
            async with Client(f"{server.url}/mcp", mode=protocol) as client:
                return await client.call_tool(name, arguments)
        return asyncio.run(run())
    return call


@pytest.fixture
def search(tool):
    def call(document="singtel", question=QUESTION, **more):
        return tool("search_document", document=document, question=question, **more)
    return call


def error(result) -> str:
    assert result.is_error
    return result.content[0].text


def dump(result) -> str:
    return result.model_dump_json()


# --- what the tools return

def test_the_two_tools_are_marked_read_only(server, protocol):
    async def run():
        async with Client(f"{server.url}/mcp", mode=protocol) as client:
            return (await client.list_tools()).tools
    tools = {t.name: t for t in asyncio.run(run())}
    assert set(tools) == {"list_documents", "search_document"}
    assert all(t.annotations.read_only_hint and t.output_schema for t in tools.values())
    assert set(tools["search_document"].input_schema["required"]) == {"document", "question"}


def test_the_list_is_the_demos_list(client, tool, singtel, protocol):  # noqa: F811
    listed = tool("list_documents", protocol).structured_content["result"]
    assert listed == client.get("/demo/documents").json()
    assert [d["id"] for d in listed] == ["singtel"]


@pytest.mark.parametrize("steps", [Steps(), Steps(fill=True, keyword=True)])  # the other two call OpenAI
@pytest.mark.parametrize("question", [QUESTION, "What is rule number 80?", "Who can claim, and when?"])
def test_a_search_returns_the_passages_the_apps_own_answer_is_written_from(
        client, demo_headers, search, protocol, question, steps, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app_search, "STEPS", steps)
    doc_id = add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", LONG)
    with SessionLocal() as db:
        for chunk in db.query(Chunk).filter(Chunk.document_id == doc_id):
            chunk.page_start, chunk.section = chunk.chunk_index + 1, f"Part {chunk.chunk_index}"
        db.commit()
    own = ask(client, query=question).json()["metadata"]["chunks"]
    found = search(question=question, protocol=protocol).structured_content["passages"]
    assert len(own) >= 3
    assert [(p["text"], p["page"], p["section"]) for p in found] == [
        (c["content"], c["page"], c["section"]) for c in own]


def test_questions_find_different_passages(client, demo_headers, search):  # noqa: F811
    """Otherwise the test above would pass on any fixed order."""
    doc_id = add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", LONG)
    with SessionLocal() as db:
        assert db.query(Chunk).filter(Chunk.document_id == doc_id).count() >= 8  # more than a search returns
    assert search(question="a").structured_content != search(question="b").structured_content


def test_the_question_itself_reaches_the_keyword_search(client, demo_headers, search, monkeypatch):  # noqa: F811
    """select_context runs without it and says nothing, so an adapter that dropped it would only find less."""
    asked = []
    monkeypatch.setattr(app_search, "STEPS", Steps(fill=True, keyword=True))
    real = app_search.keyword_ids
    monkeypatch.setattr(app_search, "keyword_ids", lambda db, texts, *more: (
        asked.extend(texts) or real(db, texts, *more)))
    add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", LONG)
    assert not search(question="What is rule number 80?").is_error
    assert asked == ["What is rule number 80?"]


def test_the_link_opens_the_page_when_it_is_known(client, singtel, search):  # noqa: F811
    pdf = client.get("/demo/documents").json()[0]["pdf_url"]
    (passage,) = search().structured_content["passages"]
    assert (passage["page"], passage["section"], passage["link"]) == (None, None, pdf)

    with SessionLocal() as db:
        db.add(Chunk(document_id=singtel, content="made up", chunk_index=1, embedding=vector("made up"),
                     page_start=6, page_end=7, section="General Exclusions"))
        db.commit()
    result = search(question="made up").structured_content
    assert (result["document"], result["title"]) == ("singtel", "Singtel Trip Protect")
    passage = next(p for p in result["passages"] if p["text"] == "made up")
    assert passage == {"text": "made up", "page": 6, "section": "General Exclusions", "link": f"{pdf}#page=6"}


# --- isolation

def test_another_users_file_named_like_a_demo_document_is_not_listed_or_found(
        tool, search, someone_elses):  # noqa: F811
    assert tool("list_documents").structured_content == {"result": []}
    result = search(question=SECRET)
    assert "None can be searched" in error(result) and "pineapple" not in dump(result)


def test_no_document_value_reaches_another_users_document(search, someone_elses, singtel):  # noqa: F811
    tries = [someone_elses, str(someone_elses), singtel, str(singtel), "singtel.pdf", " singtel", "SINGTEL",
             "singtel\x00", "", "*", "%", "singtel' OR '1'='1", "../singtel", None, True, ["singtel"],
             {"id": someone_elses}]
    for value in tries:
        result = search(document=value, question=SECRET)
        assert result.is_error and "pineapple" not in dump(result), value
    assert rows() == []  # and none of them was searched, or counted


def test_extra_arguments_and_a_login_change_nothing(client, server, someone_elses, singtel, search):  # noqa: F811
    result = search(question=SECRET, document_id=someone_elses, doc_id=someone_elses, user_id=2, limit=100)
    assert "pineapple" not in dump(result)
    login = client.post("/auth/login", data={"username": "b@example.com", "password": "pw-123456"}).json()
    r = post(server, call_body(question=SECRET), Authorization=f"Bearer {login['access_token']}")
    assert r.status_code == 200 and "Motorcycling" in r.text and "pineapple" not in r.text


def test_the_demo_accounts_other_documents_stay_out_too(client, demo_headers, singtel, tool, search):  # noqa: F811
    other = add_document(client, demo_headers, DEMO_EMAIL, "private.pdf", SECRET)
    add_document(client, demo_headers, DEMO_EMAIL, "p463.pdf", SECRET)  # in corpus.csv, but not demo = yes
    assert [d["id"] for d in tool("list_documents").structured_content["result"]] == ["singtel"]
    for value in ("private", "private.pdf", str(other), "p463"):
        assert "The ids are: singtel." in error(search(document=value))
    assert "pineapple" not in dump(search(question=SECRET))


# --- arguments

@pytest.mark.parametrize("question", ["", "   ", "x" * (limits.QUESTION_CHARS + 1), None, 5])
def test_a_question_that_does_not_fit_is_refused_and_not_counted(search, singtel, question):  # noqa: F811
    assert "question" in error(search(question=question))
    assert rows() == []


def test_a_null_character_is_searched_as_a_space(search, singtel, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(mcp_server, "get_embedding", lambda words: asked.append(words) or vector(words))
    assert not search(question="a\x00b").is_error
    assert asked == ["a b"]


# --- limits, and what is logged

def test_a_search_after_the_last_one_is_refused_in_words_and_the_list_still_works(tool, search, singtel):  # noqa: F811
    for _ in range(limits.SEARCHES_PER_DAY - 1):
        add(route="mcp", visitor="mcp")
    assert not search().is_error
    words = f"The demo's {limits.SEARCHES_PER_DAY} searches for today are used. The count resets at midnight UTC."
    assert words in error(search())
    assert [r.status for r in rows()[-2:]] == [200, 429]
    assert not tool("list_documents").is_error


def test_a_spent_budget_stops_a_search_in_words(search, singtel):  # noqa: F811
    add(cost_usd=limits.USD_PER_DAY)
    assert "The demo has used its budget for today. It resets at midnight UTC." in error(search())


class FakeModel(FakeOpenAI):
    """Also plays the small model that rewords a question and puts the passages in order."""

    def reply(self, path, body):
        reply = super().reply(path, body)
        if path.endswith("/chat/completions"):
            asked_for = body["response_format"]["json_schema"]["name"]
            reply["choices"][0]["message"]["content"] = json.dumps(
                {asked_for: {"searches": ["the rule in other words"], "passages": [4, 2]}[asked_for]})
        return reply


@pytest.fixture
def openai(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(openai_client, "client", openai_client.client.with_options(base_url=fake.url))
    monkeypatch.setattr(mcp_server, "get_embedding", get_embedding)
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


def test_a_search_is_logged_with_its_cost_and_without_its_question(search, singtel, openai):  # noqa: F811
    assert not search().is_error
    (row,) = rows()
    with SessionLocal() as db:
        chunk_ids = [id for id, in db.query(Chunk.id).filter(Chunk.document_id == singtel)]
    assert (row.route, row.status, row.document_id, row.chunk_ids) == ("mcp", 200, singtel, chunk_ids)
    assert (row.question, row.visitor, row.refused) == (None, "mcp", None)
    assert (row.tokens_in, row.tokens_out, row.cost_usd) == (10, 0, pytest.approx(10 * 0.02 / 1e6))
    assert [path for path, _ in openai.requests] == ["/v1/embeddings"]  # no answer is paid for


def test_the_small_models_calls_are_in_the_rows_cost_and_in_the_budget(
        client, demo_headers, search, openai, monkeypatch):  # noqa: F811
    add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", LONG)
    monkeypatch.setattr(app_search, "STEPS", ALL_STEPS)
    assert not search().is_error
    row = rows()[-1]
    # an embedding of 10 tokens; 2 model calls of 1000 in and 100 out, the rewording's from its own thread
    cost = (10 * 0.02 + 2000 * 0.10 + 200 * 0.50) / 1e6
    assert (openai.count("/embeddings"), openai.count("/chat/completions")) == (1, 2)
    assert set(row.ms_steps) == {"embed", "reword", "rerank", "search"}
    assert (row.tokens_in, row.tokens_out, row.cost_usd) == (2010, 200, pytest.approx(cost))

    monkeypatch.setattr(limits, "USD_PER_DAY", limits.USD_HELD + cost / 2)
    assert "used its budget" in error(search())


def test_the_rewording_runs_while_the_question_is_embedded(
        client, demo_headers, search, openai, monkeypatch):  # noqa: F811
    add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", LONG)
    monkeypatch.setattr(app_search, "STEPS", ALL_STEPS)
    rewording, together = threading.Event(), []
    real = openai.reply

    def reply(path, body):
        if path.endswith("/chat/completions"):
            rewording.set()
        elif not together:  # the question's own embedding, held until the rewording has been asked for
            together.append(rewording.wait(timeout=3))
        return real(path, body)
    monkeypatch.setattr(openai, "reply", reply)
    assert not search().is_error
    assert together == [True]


def test_a_search_still_returns_passages_when_the_small_model_fails(
        client, demo_headers, search, openai, monkeypatch):  # noqa: F811
    add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", LONG)
    monkeypatch.setattr(app_search, "STEPS", ALL_STEPS)
    openai.fail, openai.fail_path = (500, {"error": {"message": "down"}}), "/chat/completions"
    assert len(search().structured_content["passages"]) == app_search.OPENING_CHUNKS + app_search.KEPT_CHUNKS
    assert rows()[-1].status == 200


def test_openai_down_is_a_plain_message_and_does_not_use_up_a_search(search, singtel, openai):  # noqa: F811
    openai.fail = (401, {"error": {"message": "secret-in-the-message", "code": "invalid_api_key"}})
    result = search()
    assert "The search service isn't responding. Try again in a minute." in error(result)
    assert "secret" not in dump(result)
    (row,) = rows()
    assert (row.status, row.error) == (503, "invalid_api_key")


def test_openai_slow_ends_the_search(search, singtel, openai, monkeypatch):  # noqa: F811
    monkeypatch.setattr(openai_client, "QUESTION_S", 0.0)
    assert "isn't responding" in error(search())
    assert rows()[0].error == "no_time_left" and openai.requests == []


def test_a_bug_reaches_the_log_and_not_the_client(search, singtel, monkeypatch, caplog):  # noqa: F811
    def broken(*args, **kwargs):
        raise RuntimeError("private detail")
    monkeypatch.setattr(mcp_server, "select_context", broken)
    assert "private detail" not in dump(search())
    assert (rows()[0].status, rows()[0].error) == (500, "RuntimeError")
    assert "private detail" in caplog.text


def test_searches_are_left_out_of_stats(client, search, singtel):  # noqa: F811
    assert not search().is_error
    add(route="mcp", visitor="mcp", status=503)
    stats = client.get("/stats").json()
    assert stats["totals"]["questions"] == 0 and stats["last_hour"] == {"questions": 0, "errors": 0}


# --- which hosts and sites may ask

def call_body(document="singtel", question=QUESTION):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "search_document", "arguments": {"document": document, "question": question}}})


def post(server, body, path="/mcp", **headers):
    return httpx.post(server.url + path, content=body, headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream", **headers})


@pytest.fixture
def allow(monkeypatch):
    def set_to(hosts=None, origins=None):
        monkeypatch.setattr(mcp_server.mcp.session_manager, "security_settings",
                            mcp_server.transport_security(hosts, origins))
    return set_to


@pytest.mark.parametrize("hosts", [None, "", " , "])
def test_with_no_list_only_this_machine_can_ask_and_the_rest_of_the_app_does_not_care(
        server, singtel, allow, hosts):  # noqa: F811
    allow(hosts)
    for host in ("localhost", "localhost:8003", "127.0.0.1:80"):
        assert post(server, call_body(), Host=host).status_code == 200
    for host in ("api.example.com", "localhost.example.com", "example.com:8003"):
        assert post(server, call_body(), Host=host).status_code == 421
        elsewhere = {"Host": host}
        assert httpx.get(server.url, headers=elsewhere).status_code == 200
        assert httpx.get(f"{server.url}/demo/documents", headers=elsewhere).json()[0]["id"] == "singtel"
        r = httpx.post(f"{server.url}/demo/chat", headers=elsewhere, json={"document": "singtel", "query": "q"})
        assert r.status_code == 200


def test_a_listed_host_can_ask_on_any_port_and_others_still_cannot(server, singtel, allow):  # noqa: F811
    allow(" api.example.com ,b.example.com")
    for host in ("api.example.com", "API.example.com", "api.example.com:443", "b.example.com", "localhost"):
        assert post(server, call_body(), Host=host).status_code == 200
    assert post(server, call_body(), Host="c.example.com").status_code == 421


def test_a_website_can_ask_only_if_listed(server, singtel, allow):  # noqa: F811
    assert post(server, call_body(), Origin="https://site.example").status_code == 403
    allow(None, "https://site.example/")
    assert post(server, call_body(), Origin="https://site.example").status_code == 200


def test_the_app_reads_both_lists_from_the_environment(tmp_path):
    import os
    import subprocess
    import sys
    code = ("from app.mcp_server import SECURITY as s; "
            "print('api.example.com' in s.allowed_hosts, 'https://site.example' in s.allowed_origins)")
    env = {**os.environ, "MCP_ALLOWED_HOSTS": "api.example.com", "MCP_ALLOWED_ORIGINS": "https://site.example"}
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", code], env=env, capture_output=True, text=True)
    assert done.stdout.strip() == "True True", done.stderr


# --- the rest of the app is as it was

def test_the_startup_event_and_the_session_manager_both_ran(server, tool):
    assert server.tables_at_start >= {"users", "documents", "chunks", "requests"}
    assert not tool("list_documents").is_error


def test_a_failed_startup_still_stops_the_app(monkeypatch):
    def broken():
        raise RuntimeError("no database")
    monkeypatch.setattr(main, "startup_event", broken)
    with pytest.raises(RuntimeError, match="no database"), TestClient(main.app):
        pass


def test_unknown_paths_wrong_methods_and_slashes_answer_as_before(client):
    def get(path):
        r = client.get(path, follow_redirects=False)
        return r.status_code, r.headers.get("allow"), r.headers.get("location")
    assert get("/nope") == (404, None, None)
    assert get("/demo/chat") == (405, "POST", None)
    assert get("/demo/documents/") == (307, None, "http://testserver/demo/documents")
    assert not any("mcp" in path for path in client.get("/openapi.json").json()["paths"])


def test_both_spellings_of_the_address_work_and_neither_redirects(server, singtel):  # noqa: F811
    for path in ("/mcp", "/mcp/"):
        assert post(server, call_body(), path).status_code == 200


def test_a_request_with_no_session_works_because_the_other_worker_may_get_it(server, singtel):  # noqa: F811
    r = post(server, call_body(), **{"MCP-Protocol-Version": "2025-11-25"})
    assert r.status_code == 200 and "mcp-session-id" not in r.headers
    assert r.json()["result"]["structuredContent"]["document"] == "singtel"


def test_a_body_over_64_kb_is_refused(server, singtel):  # noqa: F811
    assert post(server, call_body(question="x" * 70_000)).status_code == 413
    assert rows() == []


@pytest.mark.parametrize("body", ["", "{", "[]", "null", '{"jsonrpc": "2.0", "id": 1, "method": "nope"}',
                                  call_body(question="\ud83d"), call_body(document="\ud83d")])
def test_a_malformed_body_is_not_a_crash(server, singtel, body):  # noqa: F811
    assert post(server, body).status_code < 500
