import json

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app import chat, openai_client, request_log
from app.database import SessionLocal, engine
from app.models import Chunk, Request
from tests.conftest import register_and_login, upload


def fake_answer(tokens_in=1000, tokens_out=100, reply="Yes [1].", error=None):
    """Replaces generate_answer with one that records a call, as the real one does."""
    def generate(query, chunks):
        call = openai_client.Call(step="answer", model="gpt-4o", ms=5, tokens_in=tokens_in, tokens_out=tokens_out)
        call.cost_usd = openai_client.cost_usd("gpt-4o", tokens_in, 0, tokens_out)
        openai_client._calls.get().append(call)
        if error:
            raise error
        return reply
    return generate


def rows():
    with SessionLocal() as db:
        return db.query(Request).filter(Request.route != "upload").order_by(Request.id).all()


def test_a_signed_in_question_is_logged_as_numbers_only(client, monkeypatch):
    monkeypatch.setattr(chat, "generate_answer", fake_answer())
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    client.post("/documents/chat", headers=headers, json={"query": "is it zanzibar?", "document_id": doc_id})

    (row,) = rows()
    assert (row.route, row.status, row.error, row.document_id, row.refused) == ("chat", 200, None, doc_id, False)
    assert (row.question, row.visitor) == (None, "account:1")
    with SessionLocal() as db:
        assert row.chunk_ids == [c.id for c in db.query(Chunk)]
    assert (row.tokens_in, row.tokens_out) == (1000, 100)
    assert row.cost_usd == pytest.approx(0.0035)
    assert row.ms_steps["answer"] == 5 and row.ms_total >= 0
    with engine.begin() as conn:
        stored = conn.execute(text("SELECT json_agg(requests) FROM requests")).scalar()
    assert "zanzibar" not in json.dumps(stored)


def test_a_failed_question_is_logged_with_its_error(client, monkeypatch):
    monkeypatch.setattr(chat, "generate_answer", fake_answer(error=TimeoutError()))
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    with pytest.raises(TimeoutError):
        client.post("/documents/chat", headers=headers, json={"query": "q", "document_id": doc_id})
    (row,) = rows()
    assert (row.status, row.error, row.refused, row.chunk_ids) == (500, "TimeoutError", None, None)
    assert row.cost_usd > 0


def test_a_database_error_in_the_question_still_gets_a_row():
    with SessionLocal() as db:
        with pytest.raises(Exception):
            with request_log.log_request(db, route="chat"):
                db.execute(text("SELECT 1/0"))
    assert [(r.status, r.error) for r in rows()] == [(500, "DataError")]


def test_an_http_error_is_logged_with_its_own_status_and_cause():
    with SessionLocal() as db:
        with pytest.raises(HTTPException):
            with request_log.log_request(db, route="chat"):
                raise HTTPException(503) from TimeoutError()
    assert [(r.status, r.error) for r in rows()] == [(503, "TimeoutError")]


def test_a_log_that_cannot_be_written_does_not_break_the_answer(client, monkeypatch):
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    # chunk ids that can't be stored as JSON make the write fail, not the answer
    monkeypatch.setattr(request_log, "_measures", lambda *_: {"chunk_ids": object()})
    r = client.post("/documents/chat", headers=headers, json={"query": "launch code", "document_id": doc_id})
    assert r.status_code == 200
    assert "pineapple" in r.json()["answer"]
