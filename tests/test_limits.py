from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest
from starlette.datastructures import Headers

from app import limits
from app.database import SessionLocal
from app.limits import (
    QUESTIONS_PER_DAY, SEARCHES_PER_DAY, USD_HELD, USD_PER_DAY, LimitReached, take_question, take_search, visitor_id)
from app.models import Request


def add(n=1, **values):
    row = {"route": "demo", "status": 200, "visitor": "v", "cost_usd": 0.0, **values}
    with SessionLocal() as db:
        db.add_all([Request(**row) for _ in range(n)])
        db.commit()


def take(visitor="v"):
    with SessionLocal() as db:
        return take_question(db, visitor=visitor, document_id=1, question="q")


def refused(visitor="v"):
    with pytest.raises(LimitReached) as e:
        take(visitor)
    return e.value.code


def together(n, visitor=lambda i: "v"):
    ready = Barrier(n)

    def one(i):
        with SessionLocal() as db:
            db.connection()  # connecting takes longer than the race lasts
            ready.wait(timeout=10)
            try:
                return take_question(db, visitor=visitor(i), document_id=1, question="q").remaining_today
            except LimitReached as e:
                return e.code
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(one, range(n)))


def test_the_eleventh_question_is_refused_and_another_visitor_is_not():
    assert [take().remaining_today for _ in range(10)] == list(range(9, -1, -1))
    assert refused() == "visitor_limit"
    assert take("someone else").remaining_today == 9


def test_only_one_of_eight_requests_arriving_together_takes_the_last_question():
    add(9)
    assert sorted(together(8), key=str) == [0] + ["visitor_limit"] * 7


def test_only_one_of_eight_requests_arriving_together_takes_the_last_of_the_budget():
    add(cost_usd=0.24, visitor="other")
    assert sorted(together(8, lambda i: f"v{i}"), key=str) == [9] + ["demo_limit"] * 7


def test_the_budget_is_shared_by_all_visitors():
    add(5, cost_usd=0.0495, visitor="other")
    assert refused() == "demo_limit"


def test_signed_in_questions_do_not_use_the_demo_budget():
    add(cost_usd=5.0, route="chat", visitor=None)
    assert take().remaining_today == 9


def test_failed_and_limited_questions_do_not_use_up_the_visitors_ten():
    add(30, status=503)
    add(30, status=500)
    add(30, status=429)
    assert take().remaining_today == 9


def test_a_failed_questions_cost_still_counts_toward_the_budget():
    add(status=503, cost_usd=0.245)
    assert refused() == "demo_limit"


def test_both_limits_reset_at_midnight_utc(monkeypatch):
    midnight = datetime(2026, 12, 25)

    def at(now):
        monkeypatch.setattr(limits, "datetime", SimpleNamespace(utcnow=lambda: now))

    add(10, created_at=midnight - timedelta(seconds=1), cost_usd=0.025)
    at(midnight - timedelta(microseconds=1))
    assert refused() == "visitor_limit"
    assert refused("another") == "demo_limit"
    at(midnight)
    assert take().remaining_today == 9


# --- searches over MCP

def search():
    """The row it took, or the limit that stopped it."""
    with SessionLocal() as db:
        try:
            return take_search(db, document_id=1)
        except LimitReached as e:
            return e.code


def test_a_search_after_the_last_one_is_refused_whoever_asks():
    add(SEARCHES_PER_DAY - 1, route="mcp", visitor="mcp")
    assert isinstance(search(), int)
    assert search() == "search_limit"


def test_only_one_of_eight_searches_arriving_together_takes_the_last_one():
    add(SEARCHES_PER_DAY - 1, route="mcp", visitor="mcp")
    ready = Barrier(8)

    def one(_):
        with SessionLocal() as db:
            db.connection()
            ready.wait(timeout=10)
            try:
                return bool(take_search(db, document_id=1))
            except LimitReached as e:
                return e.code
    with ThreadPoolExecutor(8) as pool:
        assert sorted(pool.map(one, range(8)), key=str) == [True] + ["search_limit"] * 7


def test_questions_and_searches_have_their_own_counts():
    add(QUESTIONS_PER_DAY)
    assert isinstance(search(), int)
    add(SEARCHES_PER_DAY, route="mcp", visitor="mcp")
    assert refused() == "visitor_limit"
    assert take("someone else").remaining_today == QUESTIONS_PER_DAY - 1


def test_questions_and_searches_share_the_budget():
    add(cost_usd=USD_PER_DAY / 2)
    add(cost_usd=USD_PER_DAY / 2 - USD_HELD / 2, route="mcp", visitor="mcp")
    assert search() == "demo_limit"
    assert refused("someone else") == "demo_limit"


def test_the_last_of_the_budget_goes_to_a_question_or_a_search_not_both():
    add(cost_usd=USD_PER_DAY - USD_HELD, visitor="other")
    ready = Barrier(8)

    def one(i):
        with SessionLocal() as db:
            db.connection()
            ready.wait(timeout=10)
            try:
                if i % 2:
                    take_search(db, document_id=1)
                else:
                    take_question(db, visitor=f"v{i}", document_id=1, question="q")
                return "taken"
            except LimitReached as e:
                return e.code
    with ThreadPoolExecutor(8) as pool:
        assert sorted(pool.map(one, range(8))) == ["demo_limit"] * 7 + ["taken"]


def test_the_search_count_resets_at_midnight_utc_and_leaves_out_failures(monkeypatch):
    midnight = datetime(2026, 12, 25)
    add(SEARCHES_PER_DAY, route="mcp", visitor="mcp", created_at=midnight - timedelta(seconds=1))
    add(SEARCHES_PER_DAY, route="mcp", visitor="mcp", created_at=midnight, status=503)
    monkeypatch.setattr(limits, "datetime", SimpleNamespace(utcnow=lambda: midnight - timedelta(microseconds=1)))
    assert search() == "search_limit"
    monkeypatch.setattr(limits, "datetime", SimpleNamespace(utcnow=lambda: midnight))
    assert isinstance(search(), int)


# --- who is asking

def visitor(*headers, host="10.0.0.1"):
    raw = Headers(raw=[(b"x-forwarded-for", h.encode()) for h in headers])
    return visitor_id(SimpleNamespace(headers=raw, client=SimpleNamespace(host=host)))


def test_a_visitor_is_the_last_forwarded_address_whatever_the_browser_put_before_it():
    real = visitor("203.0.113.9")
    assert visitor("1.2.3.4, 203.0.113.9") == real
    assert visitor("1.2.3.4", "5.6.7.8,203.0.113.9") == real
    assert visitor("203.0.113.9, 1.2.3.4") != real
    assert visitor(host="203.0.113.9") == real


def test_the_hash_depends_on_the_servers_key(monkeypatch):
    before = visitor("203.0.113.9")
    assert len(before) == 64
    monkeypatch.setattr(limits, "SECRET_KEY", "another key")
    assert visitor("203.0.113.9") != before
