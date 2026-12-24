"""The daily limits on what anyone can use without a login: the demo's questions and the MCP server's searches.
Counted from `requests` because there are two server processes.

take_question() and take_search() count and add the row under one lock, so two requests arriving together can't
both take the last one. log_request() fills the row in when the answer is done.
"""
import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from fastapi import Request as HttpRequest
from sqlalchemy import func, text, true
from sqlalchemy.orm import Session

from app.auth import SECRET_KEY
from app.models import Request

QUESTIONS_PER_DAY = 20
# From everyone together: Claude asks from Anthropic's servers, so its users can't be told apart.
SEARCHES_PER_DAY = 30
USD_PER_DAY = 0.50  # questions and searches together
# Held against the budget while a question is being answered, then replaced by its real cost. About twice
# what an answer costs. If the server dies or the log can't be written, it stays until midnight.
# A grounded check holds as much again while it runs.
USD_HELD = 0.01
IN_PROGRESS = 0  # the status of a row whose answer isn't done
LOCK = 463002  # startup uses 463001

VISITOR_LIMIT = "visitor_limit"
DEMO_LIMIT = "demo_limit"
SEARCH_LIMIT = "search_limit"
MESSAGES = {
    SEARCH_LIMIT: f"The demo's {SEARCHES_PER_DAY} searches for today are used. The count resets at midnight UTC.",
    VISITOR_LIMIT: f"You've asked today's {QUESTIONS_PER_DAY} questions. The count resets at midnight UTC.",
    DEMO_LIMIT: "The demo has used its budget for today. It resets at midnight UTC.",
}


class LimitReached(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
        self.detail = MESSAGES[code]


@dataclass
class Taken:
    row_id: int
    request_id: str
    remaining_today: int


def visitor_id(request: HttpRequest) -> str:
    """A keyed hash of the last address in X-Forwarded-For: CloudFront adds that one, anything before it is
    whatever the browser sent. Without the key, hashing every address would reveal who asked."""
    forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
    address = forwarded.rsplit(",", 1)[-1].strip() or (request.client.host if request.client else "")
    return hmac.new(SECRET_KEY.encode(), f"visitor:{address}".encode(), hashlib.sha256).hexdigest()


def take_question(db: Session, *, visitor: str, document_id: int, question: str) -> Taken:
    """Commits a row for this question, or raises LimitReached. A question that failed (5xx) isn't counted
    against the visitor; what it cost still counts toward the budget."""
    return _take(db, Request.visitor == visitor, QUESTIONS_PER_DAY, VISITOR_LIMIT,
                 route="demo", document_id=document_id, visitor=visitor, question=question)


def take_search(db: Session, *, document_id: int) -> int:
    """The same for one MCP search, counted over everyone. Returns the row's id. The question isn't stored."""
    return _take(db, true(), SEARCHES_PER_DAY, SEARCH_LIMIT, route="mcp", document_id=document_id).row_id


def _take(db: Session, whose, per_day: int, count_limit: str, *, route: str, **columns) -> Taken:
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK})  # held until the commit
    now = datetime.utcnow()
    today = db.query(Request).filter(
        Request.route.in_(["demo", "mcp"]),
        Request.created_at >= now.replace(hour=0, minute=0, second=0, microsecond=0)
    )
    used = today.filter(Request.route == route, whose, Request.status.in_([200, IN_PROGRESS])).count()
    spent = today.with_entities(func.coalesce(func.sum(Request.cost_usd), 0.0)).scalar()

    limit = None
    if used >= per_day:
        limit = count_limit
    elif round(spent + USD_HELD, 6) > USD_PER_DAY:
        limit = DEMO_LIMIT

    row = Request(
        public_id=uuid4().hex, created_at=now, route=route, status=429 if limit else IN_PROGRESS, error=limit,
        cost_usd=0.0 if limit else USD_HELD, **columns,
    )
    db.add(row)
    db.flush()
    taken = Taken(row.id, row.public_id, per_day - used - 1)
    db.commit()
    if limit:
        raise LimitReached(limit)
    return taken
