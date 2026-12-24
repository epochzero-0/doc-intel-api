"""The public demo: no login, only the demo account's documents. The contract is docs/demo-api.md."""
import csv
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request as HttpRequest
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy import Date, and_, case, cast, func, or_
from sqlalchemy.orm import Session

from app.chat import answer_question
from app.database import get_db
from app.limits import LimitReached, take_question, visitor_id
from app.models import Document, Request, User
from app.openai_client import question_clock
from app.request_log import log_request

router = APIRouter(tags=["demo"])

with open(Path(__file__).resolve().parent.parent / "data" / "corpus.csv", encoding="utf-8", newline="") as f:
    DEMO_ROWS = [row for row in csv.DictReader(f) if row["demo"] == "yes"]


class DemoDocument(BaseModel):
    id: str
    title: str
    publisher: str
    pages: int
    pdf_url: str


class Body(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def encodable(cls, value):
        """Half an emoji ("\\ud83d") becomes "?". FastAPI's own 422 for one crashes, because it quotes it."""
        return value.encode("utf-8", "replace").decode() if isinstance(value, str) else value


class DemoQuestion(Body):
    document: str
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

    @field_validator("query")
    @classmethod
    def storable(cls, value: str) -> str:
        if "\x00" in value:  # Postgres can't store one
            raise ValueError("query can't contain a null character")
        return value


class Feedback(Body):
    request_id: str
    thumbs: int

    @field_validator("thumbs")
    @classmethod
    def up_or_down(cls, value: int) -> int:
        if value not in (1, -1):
            raise ValueError("thumbs must be 1 or -1")
        return value


def demo_documents(db: Session) -> tuple[int | None, dict[str, int]]:
    """The demo account's user id, and the document id of each policy it has uploaded. The account is the one
    whose email is in DEMO_USER_EMAIL. Of two uploads of one policy, the newer is used."""
    email = os.getenv("DEMO_USER_EMAIL")
    user_id = db.query(User.id).filter(User.email == email).scalar() if email else None
    if user_id is None:
        return None, {}
    uploaded = db.query(Document.filename, Document.id).filter(
        Document.user_id == user_id, Document.status == "completed"
    ).order_by(Document.id)
    by_filename = {filename: doc_id for filename, doc_id in uploaded}
    return user_id, {
        row["id"]: by_filename[f"{row['id']}.pdf"] for row in DEMO_ROWS if f"{row['id']}.pdf" in by_filename
    }


@router.get("/demo/documents", response_model=list[DemoDocument])
def list_demo_documents(db: Session = Depends(get_db)):
    _, documents = demo_documents(db)
    return [{**row, "pdf_url": row["url"]} for row in DEMO_ROWS if row["id"] in documents]


@router.post("/demo/chat", dependencies=[Depends(question_clock)])
def ask_demo(body: DemoQuestion, request: HttpRequest, db: Session = Depends(get_db)):
    user_id, documents = demo_documents(db)
    document_id = documents.get(body.document)
    if document_id is None:
        raise HTTPException(status_code=404, detail="There's no such policy in the demo.")
    try:
        taken = take_question(db, visitor=visitor_id(request), document_id=document_id, question=body.query)
    except LimitReached as limit:
        return JSONResponse({"code": limit.code, "detail": limit.detail}, status_code=429)

    with log_request(db, route="demo", row_id=taken.row_id) as entry:
        entry.result = answer_question(db, body.query, user_id=user_id, doc_id=document_id)
    return {"request_id": taken.request_id, "remaining_today": taken.remaining_today, **entry.result}


@router.post("/demo/feedback", status_code=204)
def give_feedback(body: Feedback, db: Session = Depends(get_db)):
    # isalnum: a null character would be an error in Postgres, not an unknown id
    updated = body.request_id.isalnum() and db.query(Request).filter(
        Request.public_id == body.request_id, Request.route == "demo", Request.status == 200
    ).update({"thumbs": body.thumbs})
    db.commit()
    if not updated:
        raise HTTPException(status_code=404, detail="There's no such answer.")


# What /stats counts: a question that got an answer, a refusal or a server error. Not one a limit stopped,
# nor one still being answered, nor a passages-only search, which has no answer.
COUNTED = and_(Request.route.notin_(["search", "mcp"]),or_(Request.status == 200, Request.status >= 500))


def _count(condition):
    return func.count(case((condition, 1)))


def _percentile_ms(share: float):
    return func.round(func.percentile_cont(share).within_group(Request.ms_total))


MEASURES = {
    "questions": func.count(),
    "refused": _count(Request.refused.is_(True)),
    "errors": _count(Request.status >= 500),
    "grounded_checked": func.count(Request.grounded),
    "grounded": _count(Request.grounded.is_(True)),
    "p50_ms": _percentile_ms(0.5),
    "p95_ms": _percentile_ms(0.95),
    "cost_per_question_usd": func.sum(Request.cost_usd) / func.nullif(func.count(), 0),
    "thumbs_up": _count(Request.thumbs == 1),
    "thumbs_down": _count(Request.thumbs == -1),
}
COLUMNS = [measure.label(name) for name, measure in MEASURES.items()]


def _measured(row) -> dict:
    values = {name: getattr(row, name) for name in MEASURES}
    for name in ("p50_ms", "p95_ms"):
        values[name] = None if values[name] is None else int(values[name])
    if values["cost_per_question_usd"] is not None:
        values["cost_per_question_usd"] = round(values["cost_per_question_usd"], 6)
    return values


@router.get("/stats")
def stats(days: Annotated[int, Query(ge=1, le=90)] = 30, db: Session = Depends(get_db)):
    """Today and the days before it, by UTC day."""
    now = datetime.utcnow()
    first_day = now.date() - timedelta(days=days - 1)
    day = cast(Request.created_at, Date)
    counted = db.query(Request).filter(COUNTED, day >= first_day)

    totals = _measured(counted.with_entities(*COLUMNS).one())
    by_day = {row.day: _measured(row) for row in counted.with_entities(day.label("day"), *COLUMNS).group_by(day)}
    no_questions = {name: None if name.endswith(("_ms", "_usd")) else 0 for name in MEASURES}
    last_hour = db.query(MEASURES["questions"].label("questions"), MEASURES["errors"].label("errors")).select_from(
        Request).filter(COUNTED, Request.created_at >= now - timedelta(hours=1)).one()
    dates = [first_day + timedelta(days=i) for i in range(days)]
    return {
        "days": days,
        "totals": totals,
        "daily": [{"date": d.isoformat(), **by_day.get(d, no_questions)} for d in dates],
        "last_hour": {"questions": last_hour.questions, "errors": last_hour.errors},
    }
