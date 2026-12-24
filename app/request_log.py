"""One row in `requests` per question: what it took, whether it was refused, how it failed.

    with log_request(db, route="chat", document_id=7) as entry:
        entry.result = answer_question(...)

If the block raises, the row gets the status and the error, and the exception carries on.
"""
import logging
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.limits import USD_HELD
from app.models import Request
from app.openai_client import Call, Unavailable, record_calls

log = logging.getLogger("docintel")


class Entry:
    result: dict | None = None  # what answer_question() returned


@contextmanager
def log_request(db: Session, *, route: str, document_id: int | None = None, row_id: int | None = None):
    """Finishes the row row_id if there is one (limits.py made it), else adds one. Whatever the block left
    uncommitted in db is rolled back first."""
    entry = Entry()
    created_at = datetime.utcnow()
    start = time.perf_counter()
    status, error = 500, None
    with record_calls() as calls:
        try:
            yield entry
            status = 200
        except Exception as e:
            error = type(e).__name__
            if isinstance(e, HTTPException):
                status = e.status_code
                error = type(e.__cause__ or e).__name__  # what went wrong, not "HTTPException"
            elif isinstance(e, Unavailable):
                status, error = 503, e.cause
            raise
        finally:
            ms_total = round((time.perf_counter() - start) * 1000)
            values = {"status": status, "error": error, **_measures(entry.result, calls, ms_total)}
            _save(db, row_id, values, created_at=created_at, route=route, document_id=document_id)


def _measures(result: dict | None, calls: list[Call], ms_total: int) -> dict:
    ms_steps = Counter()
    for call in calls:
        ms_steps[call.step] += call.ms
    # everything outside OpenAI, nearly all of it the database search
    ms_steps["search"] += max(0, ms_total - sum(ms_steps.values()))
    return {
        "refused": result["refused"] if result else None,
        "chunk_ids": [c["id"] for c in result["metadata"]["chunks"]] if result else None,
        "ms_total": ms_total,
        "ms_steps": dict(ms_steps),
        "tokens_in": sum(c.tokens_in for c in calls),
        "tokens_out": sum(c.tokens_out for c in calls),
        "cost_usd": sum(c.cost_usd for c in calls) + USD_HELD * _gave_up(calls),
    }


def _gave_up(calls: list[Call]) -> int:
    """Answers we stopped waiting for. OpenAI may charge for one but never says how much, so it costs what was held:
    at nothing, a question made to time out could be asked all day."""
    return sum(c.step == "answer" and c.error == "APITimeoutError" for c in calls)


def _save(db: Session, row_id: int | None, values: dict, **new_row) -> None:
    """The caller's own session: a second connection per question could empty the pool."""
    try:
        db.rollback()  # the question may have left the transaction broken
        if row_id is None:
            db.add(Request(**new_row, **values))
        else:
            db.execute(update(Request).where(Request.id == row_id).values(**values))
        db.commit()
    except Exception:
        log.exception("a question was not logged")
        try:
            db.rollback()
        except Exception:
            log.exception("rollback failed too")
