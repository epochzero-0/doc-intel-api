"""What a signed-in account can use in a day, and how many accounts a day can be made: the last one allowed, the first
one refused, two arriving together, and the next day."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest

from app import chat, limits, main
from app.database import SessionLocal
from app.limits import LimitReached
from app.models import Document, Request, User
from app.openai_client import Unavailable
from tests.conftest import register_and_login, upload

QUESTIONS_USED = {"code": "question_limit",
                  "detail": "You've asked today's 10 questions. The count resets at midnight UTC."}
BUDGET_USED = {"code": "accounts_budget",
               "detail": "The site has used its budget for signed-in accounts today. It resets at midnight UTC."}
UPLOADS_USED = {"code": "upload_limit", "detail": "You've made today's 3 uploads. The count resets at midnight UTC."}
DOCUMENTS_FULL = {"code": "document_limit",
                  "detail": "An account can store 5 documents. Delete one or more to add another."}
NO_MORE_ACCOUNTS = {"code": "registration_limit",
                    "detail": "Today's new accounts are all taken. Try the demo at /demo, or come back tomorrow."}


@pytest.fixture
def a(client):
    return register_and_login(client, "a@example.com")


def add(n=1, **values):
    row = {"route": "chat", "status": 200, "visitor": "account:1", "cost_usd": 0.0, **values}
    with SessionLocal() as db:
        db.add_all([Request(**row) for _ in range(n)])
        db.commit()


def add_documents(n, user_id=1):
    with SessionLocal() as db:
        db.add_all([Document(filename=f"old{i}.txt", user_id=user_id, status="completed") for i in range(n)])
        db.commit()


def rows(route):
    with SessionLocal() as db:
        return db.query(Request).filter(Request.route == route).order_by(Request.id).all()


def ask(client, headers, route="chat", **body):
    return client.post(f"/documents/{route}", headers=headers, json={"query": "q", **body})


def send(client, headers, name="notes.txt"):
    return client.post("/documents/upload", headers=headers, files={"file": (name, b"some text", "text/plain")})


def answer(r):
    return r.status_code, r.json()


def at(monkeypatch, now):
    monkeypatch.setattr(limits, "datetime", SimpleNamespace(utcnow=lambda: now))


def together(n, take):
    ready = Barrier(n)

    def one(i):
        with SessionLocal() as db:
            db.connection()  # connecting takes longer than the race lasts
            ready.wait(timeout=10)
            try:
                take(db, i)
                return "taken"
            except LimitReached as e:
                return e.code
    with ThreadPoolExecutor(n) as pool:
        return sorted(pool.map(one, range(n)))


def user(i=1):
    return SimpleNamespace(id=i, email=f"{i}@example.com")


def tomorrow():
    return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)


# --- questions

def test_the_eleventh_question_is_refused_chat_and_search_counted_together(client, a):
    for i in range(10):
        assert ask(client, a, "chat" if i % 2 else "search").status_code == 200
    assert answer(ask(client, a, "chat")) == answer(ask(client, a, "search")) == (429, QUESTIONS_USED)
    b = register_and_login(client, "b@example.com")
    assert ask(client, b).status_code == 200


def test_only_one_of_eight_requests_together_takes_the_last_question(client, a):
    add(9)
    got = together(8, lambda db, i: limits.take_account_question(
        db, user=user(), route="chat" if i % 2 else "search", document_id=None))
    assert got == ["question_limit"] * 7 + ["taken"]


def test_only_one_of_eight_accounts_together_takes_the_last_of_the_budget():
    add(cost_usd=0.24, visitor="account:99")
    got = together(8, lambda db, i: limits.take_account_question(db, user=user(i), route="chat", document_id=None))
    assert got == ["accounts_budget"] * 7 + ["taken"]


def test_the_budget_stops_questions_and_uploads_from_every_account(client, a):
    add(cost_usd=0.24, visitor="account:99")
    assert ask(client, a).status_code == 200
    add(cost_usd=0.001, visitor="account:99", status=503)  # a failed question's cost counts
    assert answer(ask(client, a)) == answer(ask(client, a, "search")) == answer(send(client, a)) == (429, BUDGET_USED)
    assert client.get("/documents", headers=a).json() == []


def test_the_demos_budget_and_the_accounts_are_apart(client, a):
    add(cost_usd=5.0, route="demo", visitor="v")
    assert ask(client, a).status_code == 200


def test_a_question_that_failed_is_not_counted(client, a, monkeypatch):
    add(9)
    real = chat.generate_answer

    def fail(query, chunks):
        raise Unavailable("InternalServerError")
    upload(client, a)
    monkeypatch.setattr(chat, "generate_answer", fail)
    assert [ask(client, a).status_code for _ in range(3)] == [503] * 3
    monkeypatch.setattr(chat, "generate_answer", real)
    assert [ask(client, a).status_code for _ in range(2)] == [200, 429]


def test_the_limits_reset_at_midnight_utc(client, a, monkeypatch):
    before = tomorrow() - timedelta(seconds=1)
    add(10, cost_usd=0.025, created_at=before)
    add(3, route="upload", created_at=before)
    at(monkeypatch, tomorrow() - timedelta(microseconds=1))
    assert ask(client, a).json() == QUESTIONS_USED and send(client, a).json() == UPLOADS_USED
    at(monkeypatch, tomorrow())
    assert ask(client, a).status_code == send(client, a).status_code == 200


def test_refusals_are_logged_once_a_day_so_they_cannot_fill_the_disk(client, a):
    add(10)
    add(3, route="upload")
    for _ in range(5):
        ask(client, a)
        send(client, a)
    assert [(r.status, r.error, r.cost_usd) for r in rows("chat")[10:]] == [(429, "question_limit", 0)]
    assert [(r.status, r.error) for r in rows("upload")[3:]] == [(429, "upload_limit")]


@pytest.mark.parametrize("route", ["chat", "search"])
def test_a_question_over_500_characters_is_refused_and_not_counted(client, a, route):
    assert ask(client, a, route, query="x" * 500).status_code == 200
    assert answer(ask(client, a, route, query="x" * 501)) == (
        422, {"code": "question_too_long", "detail": "This question is over 500 characters. Shorten it."})
    assert len(rows(route)) == 1


@pytest.mark.parametrize("limit, status", [(-1, 422), (0, 200), (40, 200), (41, 422)])
def test_search_returns_at_most_40(client, a, limit, status):
    assert ask(client, a, "search", limit=limit).status_code == status


# --- uploads

def test_the_fourth_upload_is_refused_even_after_deleting(client, a):
    first = [upload(client, a) for _ in range(3)][0]
    assert answer(send(client, a)) == (429, UPLOADS_USED)
    client.delete(f"/documents/{first}", headers=a)
    assert answer(send(client, a)) == (429, UPLOADS_USED)
    assert send(client, register_and_login(client, "b@example.com")).status_code == 200


def test_the_sixth_document_is_refused_until_one_is_deleted(client, a):
    add_documents(4)
    fifth = upload(client, a)
    assert answer(send(client, a)) == (429, DOCUMENTS_FULL)
    client.delete(f"/documents/{fifth}", headers=a)
    assert send(client, a).status_code == 200


def test_an_old_account_with_eight_documents_keeps_and_asks_about_them_all(client, a):
    doc_id = upload(client, a)
    add_documents(7)
    assert answer(send(client, a)) == (429, DOCUMENTS_FULL)
    assert len(client.get("/documents", headers=a).json()) == 8
    r = ask(client, a, document_id=doc_id)
    assert r.status_code == 200 and "pineapple" in r.json()["answer"]


def test_only_one_of_eight_requests_together_takes_the_last_upload(client, a):
    add(2, route="upload")
    got = together(8, lambda db, i: limits.take_upload(db, user=user(), filename="a.txt", storage_key=str(i)))
    assert got == ["taken"] + ["upload_limit"] * 7


def test_only_one_of_eight_requests_together_takes_the_last_place(client, a):
    add_documents(4)
    got = together(8, lambda db, i: limits.take_upload(db, user=user(), filename="a.txt", storage_key=str(i)))
    assert got == ["document_limit"] * 7 + ["taken"]


def test_a_file_that_could_not_be_stored_leaves_nothing_and_is_not_counted(client, a, monkeypatch):
    def fail(key, file):
        raise OSError("disk full")
    monkeypatch.setattr(main.storage, "save", fail)
    with pytest.raises(OSError):
        send(client, a)
    assert client.get("/documents", headers=a).json() == []
    assert [(r.status, r.cost_usd) for r in rows("upload")] == [(500, 0)]


def test_what_reading_an_upload_cost_goes_in_its_row(client, a, monkeypatch):
    from app import openai_client

    def embeddings(texts):
        openai_client._calls.get().append(openai_client.Call(step="embed", model="m", ms=1, cost_usd=0.002))
        return [[0.1] * 1536 for _ in texts]
    monkeypatch.setattr(main, "get_embeddings", embeddings)
    doc_id = upload(client, a)
    (row,) = rows("upload")
    assert (row.status, row.cost_usd, row.document_id, row.visitor) == (200, 0.002, doc_id, "account:1")


# --- the demo account

def test_the_demo_account_can_store_seven_and_a_second_copy_of_each(client, monkeypatch):
    monkeypatch.setenv("DEMO_USER_EMAIL", "demo@example.com")
    demo = register_and_login(client, "demo@example.com")
    add(cost_usd=1.0, visitor="account:99")  # nor is it stopped by what other accounts spent
    assert [send(client, demo).status_code for _ in range(14)] == [200] * 14
    assert ask(client, demo).json() == BUDGET_USED  # its questions are like anyone's


@pytest.mark.parametrize("email", [
    "DEMO@example.com", "Demo@example.com", " demo@example.com", "demo@example.com ", "demo+1@example.com",
    "demo@EXAMPLE.com", "d\u0435mo@example.com"])  # the last has a Cyrillic letter
def test_no_similar_address_is_exempt(client, monkeypatch, email):
    monkeypatch.setenv("DEMO_USER_EMAIL", "demo@example.com")
    register_and_login(client, "demo@example.com")
    r = client.post("/auth/register", json={"email": email, "password": "pw-123456"})
    if r.status_code == 400:  # stored as the same address, so it's the demo account's own
        return
    assert r.status_code == 200
    with SessionLocal() as db:
        assert not limits.is_demo_account(db.get(User, r.json()["id"]))


def test_with_no_demo_email_set_nobody_is_exempt(monkeypatch):
    monkeypatch.delenv("DEMO_USER_EMAIL", raising=False)
    assert not limits.is_demo_account(user())
    monkeypatch.setenv("DEMO_USER_EMAIL", "")
    assert not limits.is_demo_account(user())


# --- new accounts

def new_account(client, name):
    return client.post("/auth/register", json={"email": f"{name}@example.com", "password": "pw-123456"})


def add_users(n, **values):
    with SessionLocal() as db:
        db.add_all([User(email=f"u{i}@example.com", password_hash="x", **values) for i in range(n)])
        db.commit()


def test_the_eleventh_account_of_the_day_is_refused(client, monkeypatch):
    add_users(9)
    assert new_account(client, "tenth").status_code == 200
    assert answer(new_account(client, "eleventh")) == (429, NO_MORE_ACCOUNTS)
    assert new_account(client, "tenth").status_code == 400  # still told that it exists
    assert client.post("/auth/login", data={"username": "tenth@example.com", "password": "pw-123456"}).status_code == 200
    at(monkeypatch, tomorrow())
    assert new_account(client, "eleventh").status_code == 200


def test_only_one_of_eight_together_takes_the_last_account():
    add_users(9)

    def register(db, i):
        limits.check_registrations(db)
        db.add(User(email=f"new{i}@example.com", password_hash="x"))
        db.commit()
    assert together(8, register) == ["registration_limit"] * 7 + ["taken"]
