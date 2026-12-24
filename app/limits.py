"""Every limit on what one person, or everyone together, may use in a day (a UTC day). The numbers are here;
app/uploads.py checks a file against its own.

Questions, MCP searches and uploads are counted from `requests`, and accounts from `users`, because there are two server
processes.
Each take_...() counts and adds its row under one lock, so two requests arriving together can't both take the last
one. log_request() fills a question's row in when the answer is done.
"""
import hashlib
import hmac
import os
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException, Request as HttpRequest
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.auth import SECRET_KEY
from app.models import Document, Request, User

# The demo
QUESTIONS_PER_DAY = 10  # one visitor
USD_PER_DAY = 0.25  # its questions and the MCP server's searches together
# The MCP server, everyone together: Claude asks from Anthropic's servers, so its users can't be told apart
SEARCHES_PER_DAY = 30
# Signed-in accounts
ACCOUNT_QUESTIONS_PER_DAY = 10  # /documents/chat and /documents/search together
ACCOUNT_USD_PER_DAY = 0.25  # every account together: questions, and reading uploads
UPLOADS_PER_DAY = 3
STORED_DOCUMENTS = 5
ACCOUNTS_PER_DAY = 10  # new ones, on the whole site
# One question
QUESTION_CHARS = 500
SEARCH_RESULTS = 40  # what the app's own passage search asks for
# One file
FILE_MB = 5
FILE_PAGES = 100
FILE_CHARS = 600_000  # about 100 pages: the densest policy or tax guide in data/corpus.csv has 4,600 a page
DOCX_UNPACKED_MB = 20
# Files made to be slow or huge to read. The fullest page in data/corpus.csv has 6,068 characters and 0.3 MB of drawing
# instructions, and Word allows a table 63 columns.
PAGE_CHARS = 20_000
PAGE_UNPACKED_MB = 5
DOCX_COLUMNS = 63
# What a file may turn into once it's read. The longest document in data/corpus.csv makes 422 passages, 308,507
# characters in all, 1,426 in the longest.
PASSAGES = 2000
PASSAGE_CHARS = 8000
PASSAGES_CHARS = 2_000_000  # US$0.01 of embeddings
# A request that isn't an upload
BODY_KB = 64

# Held against the budget while a question is being answered, then replaced by its real cost. Many
# times what an answer costs. If the server dies or the log can't be written, it stays until midnight.
# A grounded check holds as much again while it runs, and so does an upload while it waits and is read.
USD_HELD = 0.01
IN_PROGRESS = 0  # the status of a row whose answer isn't done
LOCK = 463002  # startup uses 463001

VISITOR_LIMIT = "visitor_limit"
DEMO_LIMIT = "demo_limit"
SEARCH_LIMIT = "search_limit"
QUESTION_LIMIT = "question_limit"
ACCOUNTS_BUDGET = "accounts_budget"
UPLOAD_LIMIT = "upload_limit"
DOCUMENT_LIMIT = "document_limit"
REGISTRATION_LIMIT = "registration_limit"
MESSAGES = {
    VISITOR_LIMIT: f"You've asked today's {QUESTIONS_PER_DAY} questions. The count resets at midnight UTC.",
    DEMO_LIMIT: "The demo has used its budget for today. It resets at midnight UTC.",
    SEARCH_LIMIT: f"The demo's {SEARCHES_PER_DAY} searches for today are used. The count resets at midnight UTC.",
    QUESTION_LIMIT: f"You've asked today's {ACCOUNT_QUESTIONS_PER_DAY} questions. The count resets at midnight UTC.",
    ACCOUNTS_BUDGET: "The site has used its budget for signed-in accounts today. It resets at midnight UTC.",
    UPLOAD_LIMIT: f"You've made today's {UPLOADS_PER_DAY} uploads. The count resets at midnight UTC.",
    DOCUMENT_LIMIT: f"An account can store {STORED_DOCUMENTS} documents. Delete one or more to add another.",
    REGISTRATION_LIMIT: "Today's new accounts are all taken. Try the demo at /demo, or come back tomorrow.",
}


class Refused(HTTPException):
    """A refusal with a sentence to show as it is and a code. main.py sends {"code", "detail"}."""

    def __init__(self, status_code: int, code: str, detail: str):
        super().__init__(status_code, detail)
        self.code = code


class LimitReached(Refused):
    def __init__(self, code: str):
        super().__init__(429, code, MESSAGES[code])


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


def account_id(user: User) -> str:
    """What an account's rows hold in `visitor`. A visitor's hash has no colon, so the two can't be mixed up."""
    return f"account:{user.id}"


def is_demo_account(user: User) -> bool:
    """Compared exactly, and an email is unique, so no other account can be the demo's."""
    return user.email == os.getenv("DEMO_USER_EMAIL")


def check_question(query: str) -> None:
    if len(query) > QUESTION_CHARS:
        raise Refused(422, "question_too_long", f"This question is over {QUESTION_CHARS} characters. Shorten it.")


def take_question(db: Session, *, visitor: str, document_id: int, question: str) -> Taken:
    """Commits a row for this question, or raises LimitReached. A question that failed (5xx) isn't counted
    against the visitor; what it cost still counts toward the budget."""
    _lock(db)
    used = _used(db, ["demo"], visitor)
    limit = VISITOR_LIMIT if used >= QUESTIONS_PER_DAY else None
    if not limit and _spent(db, DEMO_ROUTES, USD_PER_DAY):
        limit = DEMO_LIMIT
    row = _add_row(db, limit, route="demo", document_id=document_id, visitor=visitor, question=question)
    return Taken(row.id, row.public_id, QUESTIONS_PER_DAY - used - 1)


def take_search(db: Session, *, document_id: int) -> int:
    """The same for one MCP search. Returns the row's id. The question isn't stored."""
    _lock(db)
    limit = None
    if _used(db, ["mcp"], MCP_VISITOR) >= SEARCHES_PER_DAY:
        limit = SEARCH_LIMIT
    elif _spent(db, DEMO_ROUTES, USD_PER_DAY):
        limit = DEMO_LIMIT
    return _add_row(db, limit, route="mcp", document_id=document_id, visitor=MCP_VISITOR).id


def take_account_question(db: Session, *, user: User, route: str, document_id: int | None) -> int:
    """The same for a signed-in account, on route "chat" or "search". Returns the row's id. The question isn't
    stored."""
    account = account_id(user)
    _lock(db)
    limit = None
    if _used(db, ["chat", "search"], account) >= ACCOUNT_QUESTIONS_PER_DAY:
        limit = QUESTION_LIMIT
    elif _spent(db, ACCOUNT_ROUTES, ACCOUNT_USD_PER_DAY):
        limit = ACCOUNTS_BUDGET
    return _add_row(db, limit, route=route, document_id=document_id, visitor=account).id


def take_upload(db: Session, *, user: User, filename: str, storage_key: str) -> tuple[Document, int]:
    """Commits the document and a row for the upload, and returns the document and the row's id. The row outlives the
    document, so deleting one doesn't give an upload back. finish_upload() fills the row in."""
    account, user_id = account_id(user), user.id
    exempt = is_demo_account(user)  # scripts/seed_demo.py uploads eight, and --replace needs both copies for a moment
    _lock(db)
    limit = None
    if not exempt:
        if _used(db, ["upload"], account) >= UPLOADS_PER_DAY:
            limit = UPLOAD_LIMIT
        elif db.query(Document).filter(Document.user_id == user_id).count() >= STORED_DOCUMENTS:
            limit = DOCUMENT_LIMIT
        elif _spent(db, ACCOUNT_ROUTES, ACCOUNT_USD_PER_DAY):
            limit = ACCOUNTS_BUDGET
    document = Document(filename=filename, storage_key=storage_key, user_id=user_id)
    if not limit:
        db.add(document)
        db.flush()
    row = _add_row(db, limit, route="upload", document_id=document.id, visitor=account)
    return document, row.id


def finish_upload(db: Session, row_id: int, *, status: int, cost_usd: float) -> None:
    db.query(Request).filter(Request.id == row_id).update({"status": status, "cost_usd": cost_usd})
    db.commit()


def check_registrations(db: Session) -> None:
    """Holds the lock until the caller commits the new account."""
    _lock(db)
    if db.query(User).filter(User.created_at >= _midnight()).count() >= ACCOUNTS_PER_DAY:
        db.rollback()
        raise LimitReached(REGISTRATION_LIMIT)


DEMO_ROUTES = ["demo", "mcp"]
ACCOUNT_ROUTES = ["chat", "search", "upload"]
MCP_VISITOR = "mcp"  # everyone


def _midnight() -> datetime:
    return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)


def _lock(db: Session) -> None:
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK})  # held until the commit


def _today(db: Session, routes: list[str]):
    return db.query(Request).filter(Request.route.in_(routes), Request.created_at >= _midnight())


def _used(db: Session, routes: list[str], who: str) -> int:
    return _today(db, routes).filter(Request.visitor == who, Request.status.in_([200, IN_PROGRESS])).count()


def _spent(db: Session, routes: list[str], usd_per_day: float) -> bool:
    """Would one more go over the budget?"""
    spent = _today(db, routes).with_entities(func.coalesce(func.sum(Request.cost_usd), 0.0)).scalar()
    return round(spent + USD_HELD, 6) > usd_per_day


def _add_row(db: Session, limit: str | None, *, route: str, visitor: str, **columns) -> Request:
    """Commits, which lets go of the lock. A refusal is logged once a day for each person and limit: one row for
    every refusal would let anybody fill the disk."""
    if limit and _today(db, [route]).filter(Request.visitor == visitor, Request.error == limit).first():
        db.rollback()
        raise LimitReached(limit)
    row = Request(
        public_id=uuid4().hex, created_at=datetime.utcnow(), route=route, visitor=visitor,
        status=429 if limit else IN_PROGRESS, error=limit, cost_usd=0.0 if limit else USD_HELD, **columns,
    )
    db.add(row)
    db.commit()
    if limit:
        raise LimitReached(limit)
    return row
