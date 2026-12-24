"""Every demo route against docs/demo-api.md."""
import json
from datetime import datetime, timedelta

import pytest

from app import chat, demo
from app.database import SessionLocal
from app.models import Document, Request, User
from tests.conftest import SECRET, register_and_login, upload

DEMO_EMAIL = "demo@example.com"
QUERY = "Is a scooter crash covered?"


@pytest.fixture(autouse=True)
def no_grounded_check(monkeypatch):
    """1 in 5 answers would start one, and it calls OpenAI. tests/test_grounded.py turns it back on."""
    monkeypatch.setattr(demo, "CHECK_SHARE", 0.0)


@pytest.fixture
def demo_headers(client, monkeypatch):
    monkeypatch.setenv("DEMO_USER_EMAIL", DEMO_EMAIL)
    return register_and_login(client, DEMO_EMAIL)


def rename(email, filename):
    """An uploaded document, through the real upload task. The text goes up as .txt, then gets its name."""
    with SessionLocal() as db:
        doc = db.query(Document).join(User).filter(User.email == email, Document.filename == "up.txt").one()
        assert doc.status == "completed"
        doc.filename = filename
        db.commit()
        return doc.id


def add_document(client, headers, email, filename, body):
    upload(client, headers, "up.txt", body)
    return rename(email, filename)


@pytest.fixture
def singtel(client, demo_headers):
    return add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", "14. Motorcycling is excluded.")


def ask(client, document="singtel", query=QUERY, **headers):
    return client.post("/demo/chat", json={"document": document, "query": query}, headers=headers)


def rows():
    """The questions; an upload has a row too."""
    with SessionLocal() as db:
        return db.query(Request).filter(Request.route != "upload").order_by(Request.id).all()


# --- GET /demo/documents

def test_documents_lists_uploaded_policies_in_the_files_order(client, demo_headers):
    add_document(client, demo_headers, DEMO_EMAIL, "etiqa.pdf", "x")
    add_document(client, demo_headers, DEMO_EMAIL, "singtel.pdf", "x")
    add_document(client, demo_headers, DEMO_EMAIL, "p463.pdf", "x")  # in the file, but not demo = yes
    listed = client.get("/demo/documents").json()
    assert [d["id"] for d in listed] == ["singtel", "etiqa"]
    assert listed[0] == {
        "id": "singtel", "title": "Singtel Trip Protect", "publisher": "Singtel", "pages": 10,
        "pdf_url": "https://singtel.com/content/dam/singtel/personal/products-services/lifestyle-services/"
                   "travelprotect/trip-protect-policy-wording.pdf"}


@pytest.mark.parametrize("status", ["processing", "failed"])
def test_a_policy_that_is_not_ready_is_left_out(client, singtel, status):
    with SessionLocal() as db:
        db.get(Document, singtel).status = status
        db.commit()
    assert client.get("/demo/documents").json() == []
    assert ask(client).status_code == 404


@pytest.mark.parametrize("email", [None, "", "nobody@example.com"])
def test_without_a_demo_account_the_list_is_empty_and_chat_is_404(client, singtel, monkeypatch, email):
    monkeypatch.delenv("DEMO_USER_EMAIL")
    if email is not None:
        monkeypatch.setenv("DEMO_USER_EMAIL", email)
    assert client.get("/demo/documents").json() == []
    r = ask(client)
    assert r.status_code == 404 and isinstance(r.json()["detail"], str)


# --- POST /demo/chat

def test_chat_answers_with_the_signed_in_body_plus_two_fields(client, singtel, demo_headers):
    r = ask(client)
    assert r.status_code == 200
    body = r.json()
    signed_in = client.post("/documents/chat", headers=demo_headers, json={"query": QUERY, "document_id": singtel})
    assert {k: v for k, v in body.items() if k not in ("request_id", "remaining_today")} == signed_in.json()
    assert body["remaining_today"] == 9 and len(body["request_id"]) == 32
    assert body["metadata"]["sources"] == [{"document_id": singtel, "filename": "singtel.pdf"}]
    assert set(body["metadata"]["chunks"][0]) == {
        "id", "document_id", "chunk_index", "content", "reason", "page", "section"}


def test_the_demo_row_holds_the_question_and_a_hash_for_the_visitor(client, singtel):
    r = ask(client, query=f"  {QUERY} ", **{"X-Forwarded-For": "203.0.113.9"}).json()
    (row,) = rows()
    assert (row.public_id, row.route, row.status, row.question) == (r["request_id"], "demo", 200, QUERY)
    assert (row.document_id, row.refused) == (singtel, False)
    assert row.chunk_ids == [c["id"] for c in r["metadata"]["chunks"]]
    assert row.cost_usd == 0  # the held cost is gone; the fake answer made no OpenAI calls
    assert "203.0.113.9" not in json.dumps({c.name: str(getattr(row, c.name)) for c in Request.__table__.columns})


def test_a_refusal_is_a_200_that_uses_a_question(client, singtel, monkeypatch):
    monkeypatch.setattr(chat, "generate_answer", lambda q, c: "I don't have enough information in your documents.")
    r = ask(client)
    assert (r.status_code, r.json()["refused"], r.json()["remaining_today"]) == (200, True, 9)
    assert ask(client).json()["remaining_today"] == 8
    assert rows()[0].refused is True


def test_an_unknown_policy_is_404_and_is_not_logged(client, singtel):
    r = ask(client, document="nope")
    assert r.status_code == 404 and isinstance(r.json()["detail"], str)
    assert rows() == []


@pytest.mark.parametrize("query", ["", "   ", "x" * 501, "a\x00b", None, 5])
def test_a_bad_query_is_422_and_is_not_logged(client, singtel, query):
    r = ask(client, query=query)
    assert r.status_code == 422 and isinstance(r.json()["detail"], list)
    assert rows() == []


def test_a_500_character_query_is_accepted(client, singtel):
    assert ask(client, query="x" * 500).status_code == 200


def test_half_an_emoji_is_answered_not_a_crash(client, singtel):
    r = client.post("/demo/chat", content=b'{"document": "singtel", "query": "scooter \\ud83d"}')
    assert r.status_code == 200
    assert rows()[0].question == "scooter ?"
    assert client.post("/demo/chat", content=b'{"document": "\\ud83d", "query": "q"}').status_code == 404


def test_the_visitor_limit_is_a_429_with_the_contracts_body(client, singtel):
    for _ in range(10):
        assert ask(client).status_code == 200
    r = ask(client)
    assert r.status_code == 429
    assert r.json() == {
        "code": "visitor_limit",
        "detail": "You've asked today's 10 questions. The count resets at midnight UTC."}
    assert (rows()[-1].status, rows()[-1].error) == (429, "visitor_limit")
    assert ask(client, **{"X-Forwarded-For": "203.0.113.9"}).status_code == 200


def test_the_demo_limit_is_a_429_with_the_contracts_body(client, singtel):
    add(cost_usd=0.25)
    r = ask(client)
    assert r.status_code == 429
    assert r.json() == {
        "code": "demo_limit", "detail": "The demo has used its budget for today. It resets at midnight UTC."}


def test_a_failed_question_is_logged_and_does_not_use_one_up(client, singtel, monkeypatch):
    real = chat.generate_answer

    def fail(query, chunks):
        raise TimeoutError
    monkeypatch.setattr(chat, "generate_answer", fail)
    with pytest.raises(TimeoutError):
        ask(client)
    (row,) = rows()
    assert (row.status, row.error, row.question, row.cost_usd) == (500, "TimeoutError", QUERY, 0)
    monkeypatch.setattr(chat, "generate_answer", real)
    assert ask(client).json()["remaining_today"] == 9


def test_an_answer_whose_log_fails_is_still_sent_and_still_counts(client, singtel, monkeypatch):
    # chunk ids that can't be stored as JSON make the write fail, not the answer
    monkeypatch.setattr("app.request_log._measures", lambda *_: {"chunk_ids": object()})
    assert ask(client).status_code == 200
    (row,) = rows()
    assert (row.status, row.cost_usd) == (0, 0.01)
    monkeypatch.undo()
    monkeypatch.setenv("DEMO_USER_EMAIL", DEMO_EMAIL)
    monkeypatch.setattr(demo, "answer_question", lambda *a, **k: {
        "answer": "", "refused": False, "metadata": {"chunks": []}})
    assert ask(client).json()["remaining_today"] == 8


# --- isolation: nothing sent to a demo route reaches a document the demo account doesn't own

@pytest.fixture
def someone_elses(client, demo_headers):
    """Another user's document, with a policy's filename and the passage closest to every question."""
    headers = register_and_login(client, "b@example.com")
    return add_document(client, headers, "b@example.com", "singtel.pdf", SECRET)


def test_another_users_file_named_like_a_policy_is_not_in_the_demo(client, someone_elses):
    assert client.get("/demo/documents").json() == []
    assert ask(client).status_code == 404


def test_no_document_value_reaches_another_users_document(client, someone_elses, singtel):
    tries = [someone_elses, str(someone_elses), "singtel.pdf", " singtel", "SINGTEL", "singtel\x00", "", "*", "%",
             "singtel' OR '1'='1", "../singtel", None, True, ["singtel"], {"id": someone_elses}]
    for value in tries:
        r = ask(client, document=value, query="what is the launch code?")
        assert r.status_code in (404, 422), value
        assert "pineapple" not in r.text


def test_extra_fields_and_a_login_change_nothing(client, someone_elses, singtel):
    login = client.post("/auth/login", data={"username": "b@example.com", "password": "pw-123456"}).json()
    r = client.post(
        f"/demo/chat?document_id={someone_elses}&user_id=2&doc_id={someone_elses}",
        headers={"Authorization": f"Bearer {login['access_token']}"},
        json={"document": "singtel", "query": SECRET, "document_id": someone_elses, "doc_id": someone_elses,
              "user_id": 2, "limit": 100})
    assert r.status_code == 200
    assert {c["document_id"] for c in r.json()["metadata"]["chunks"]} == {singtel}
    assert "pineapple" not in r.text


def test_the_demo_accounts_other_documents_stay_out_too(client, demo_headers, singtel):
    other = add_document(client, demo_headers, DEMO_EMAIL, "private.pdf", SECRET)
    for value in ("private", "private.pdf", str(other)):
        assert ask(client, document=value).status_code == 404
    assert "pineapple" not in ask(client, query=SECRET).text


# --- POST /demo/feedback

def rate(client, request_id, thumbs):
    return client.post("/demo/feedback", json={"request_id": request_id, "thumbs": thumbs})


def test_feedback_is_stored_and_a_second_one_replaces_it(client, singtel):
    request_id = ask(client).json()["request_id"]
    r = rate(client, request_id, 1)
    assert (r.status_code, r.content) == (204, b"")
    assert rows()[0].thumbs == 1
    assert rate(client, request_id, -1).status_code == 204
    assert rows()[0].thumbs == -1


def test_feedback_only_works_on_demo_answers(client, singtel, demo_headers):
    client.post("/documents/chat", headers=demo_headers, json={"query": "q", "document_id": singtel})
    add(status=429)
    for row in rows():
        assert rate(client, row.public_id, 1).status_code == 404
    assert [r.thumbs for r in rows()] == [None, None]


@pytest.mark.parametrize("request_id", ["0" * 32, "", "\x00", "%"])
def test_an_unknown_request_id_is_404(client, request_id):
    assert rate(client, request_id, 1).status_code == 404


@pytest.mark.parametrize("thumbs", [0, 2, "up", None, 1.5])
def test_other_thumbs_are_422(client, thumbs):
    assert rate(client, "0" * 32, thumbs).status_code == 422


# --- GET /stats

EMPTY = {"questions": 0, "refused": 0, "errors": 0, "grounded_checked": 0, "grounded": 0, "p50_ms": None,
         "p95_ms": None, "cost_per_question_usd": None, "thumbs_up": 0, "thumbs_down": 0}


def add(**values):
    with SessionLocal() as db:
        db.add(Request(**{"route": "demo", "status": 200, "visitor": "v", "refused": False, "cost_usd": 0.0,
                          "ms_total": 100, **values}))
        db.commit()


def test_stats_with_no_questions_at_all(client):
    r = client.get("/stats").json()
    assert (r["days"], r["totals"], r["last_hour"]) == (30, EMPTY, {"questions": 0, "errors": 0})
    today = datetime.utcnow().date()
    assert r["daily"] == [{"date": str(today - timedelta(days=n)), **EMPTY} for n in range(29, -1, -1)]


def test_stats_arithmetic(client):
    now = datetime.utcnow()
    two_days_ago = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=2)  # a day's first instant
    add(ms_total=100, cost_usd=0.002, grounded=True, thumbs=1, question="zanzibar")
    add(ms_total=200, cost_usd=0.004, refused=True, grounded=False, thumbs=-1)
    add(ms_total=300, cost_usd=0.000, status=503, refused=None, error="APITimeoutError")
    add(ms_total=1000, cost_usd=0.010, route="chat", visitor=None, created_at=two_days_ago)
    add(created_at=two_days_ago - timedelta(microseconds=1))  # the day before the window
    add(status=429, error="visitor_limit", refused=None, ms_total=None)  # none of these four counts
    add(status=0, refused=None, ms_total=None, cost_usd=0.01)
    add(route="search", visitor=None, refused=None)
    add(route="upload", visitor="account:1", refused=None, cost_usd=0.01)

    r = client.get("/stats", params={"days": 3}).json()
    today = {"questions": 3, "refused": 1, "errors": 1, "grounded_checked": 2, "grounded": 1, "p50_ms": 200,
             "p95_ms": 290, "cost_per_question_usd": 0.002, "thumbs_up": 1, "thumbs_down": 1}
    assert r["daily"] == [
        {"date": str(two_days_ago.date()), **EMPTY, "questions": 1, "p50_ms": 1000, "p95_ms": 1000,
         "cost_per_question_usd": 0.01},
        {"date": str((now - timedelta(days=1)).date()), **EMPTY},
        {"date": str(now.date()), **today}]
    assert r["totals"] == {**today, "questions": 4, "p50_ms": 250, "p95_ms": 895, "cost_per_question_usd": 0.004}
    assert "zanzibar" not in json.dumps(r)


def test_last_hour_counts_only_the_last_hour(client):
    now = datetime.utcnow()
    add(created_at=now - timedelta(minutes=59))
    add(created_at=now - timedelta(minutes=59), status=500)
    add(created_at=now - timedelta(minutes=61), status=500)
    assert client.get("/stats").json()["last_hour"] == {"questions": 2, "errors": 1}


@pytest.mark.parametrize("days, status", [(0, 422), (1, 200), (90, 200), (91, 422), ("x", 422)])
def test_stats_takes_1_to_90_days(client, days, status):
    r = client.get("/stats", params={"days": days})
    assert r.status_code == status
    if status == 200:
        assert len(r.json()["daily"]) == days


def test_the_image_gets_the_list_of_policies():
    with open("Dockerfile", encoding="utf-8") as f:
        assert "COPY data/corpus.csv ./data/corpus.csv" in f.read()
