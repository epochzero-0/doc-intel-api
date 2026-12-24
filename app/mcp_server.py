"""Search the demo's documents from an assistant such as Claude, over MCP at /mcp. No login, only the demo account's
documents. How to add it: docs/mcp.md.

It returns passages and the asking assistant writes the answer. main.py adds `routes` and holds
`running()` open in its lifespan.
"""
import os
from contextlib import asynccontextmanager
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session
from starlette.routing import Route

from app import openai_client
from app.database import SessionLocal
from app.demo import DEMO_ROWS, DemoDocument, demo_documents, list_demo_documents
from app.limits import QUESTION_CHARS, LimitReached, take_search
from app.models import Chunk
from app.openai_client import Unavailable, time_limit
from app.processing.embedder import get_embedding
from app.processing.search import select_context, start_rewording
from app.request_log import log_request

mcp = MCPServer(
    "doc-intel",
    title="Doc-Intel",
    instructions=(
        "Searches a small set of public documents. Call list_documents for the ids, then search_document. Answer only "
        "from the passages it returns, and cite each one by its page and link when it has a page. Passages can hold "
        "part of a rule: if they don't settle the question, search once or twice more in other words, then say the "
        "document doesn't settle it."),
    log_level=None,  # main.py sets up logging
    subscriptions=False,  # nothing here changes, so nobody needs to hold a stream open
)


class Passage(BaseModel):
    text: str
    page: int | None = Field(description="The page of the PDF it starts on. Null if unknown")
    section: str | None = Field(description="The heading it's under. Null if unknown")
    link: str = Field(description="The PDF, opened at that page if it's known")


class SearchResult(BaseModel):
    document: str
    title: str
    passages: list[Passage]


def find_passages(db: Session, question: str, *, user_id: int, doc_id: int) -> list[Chunk]:
    """The passages the app's own answer would be written from, in the same order. Keep it in step with
    chat.answer_question(); tests/test_mcp.py compares the two."""
    wordings = start_rewording(question)  # runs while the question is embedded
    picked = select_context(
        db, get_embedding(question), user_id=user_id, doc_id=doc_id, question=question, wordings=wordings)
    return [c for c, _ in picked]


def pdf_link(url: str, page: int | None) -> str:
    return url if page is None else f"{url}#page={page}"


@mcp.tool(title="List documents", annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def list_documents() -> list[DemoDocument]:
    """The documents that can be searched. Each has the id search_document takes, and a title with its version."""
    with SessionLocal() as db:
        return [DemoDocument(**row) for row in list_demo_documents(db)]


@mcp.tool(title="Search a document", annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def search_document(
    document: Annotated[str, Field(description="An id from list_documents")],
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=QUESTION_CHARS),
        Field(description="The person's question, with the facts that could matter to the answer and no names")],
) -> SearchResult:
    """Finds the passages of one document closest to a question, each with its page, section and a link to the PDF at
    that page. The first ones are the document's opening, whatever the question. It returns passages, not an answer."""
    question = question.replace("\x00", " ")  # Postgres can't take one
    with SessionLocal() as db, time_limit(openai_client.QUESTION_S):
        user_id, documents = demo_documents(db)
        document_id = documents.get(document)
        if document_id is None:
            known = f"The ids are: {', '.join(documents)}." if documents else "None can be searched right now."
            raise ToolError(f"There's no document with that id. {known}")
        try:
            row_id = take_search(db, document_id=document_id)
        except LimitReached as limit:
            raise ToolError(limit.detail) from None

        row = next(row for row in DEMO_ROWS if row["id"] == document)
        try:
            with log_request(db, route="mcp", row_id=row_id) as entry:
                chunks = find_passages(db, question, user_id=user_id, doc_id=document_id)
                passages = [
                    Passage(text=c.content, page=c.page_start, section=c.section,
                            link=pdf_link(row["url"], c.page_start))
                    for c in chunks]
                entry.result = {"refused": None, "metadata": {"chunks": [{"id": c.id} for c in chunks]}}
        except Unavailable:
            raise ToolError("The search service isn't responding. Try again in a minute.") from None
    return SearchResult(document=document, title=row["title"], passages=passages)


def _listed(value: str | None) -> list[str]:
    return [item.strip().rstrip("/") for item in (value or "").split(",") if item.strip()]


def transport_security(hosts: str | None, origins: str | None) -> TransportSecuritySettings:
    """MCP_ALLOWED_HOSTS and MCP_ALLOWED_ORIGINS, comma-separated, on top of this machine. A host is the Host header
    as it reaches the app, which behind a proxy may not be the public name. Any other Host is a 421, any other
    Origin a 403."""
    names = ["localhost", "127.0.0.1", "[::1]"]
    return TransportSecuritySettings(
        allowed_hosts=[entry for name in names + _listed(hosts) for entry in (name, f"{name}:*")],
        allowed_origins=[f"http://{name}:*" for name in names] + _listed(origins),
    )


SECURITY = transport_security(os.getenv("MCP_ALLOWED_HOSTS"), os.getenv("MCP_ALLOWED_ORIGINS"))


@asynccontextmanager
async def running():
    """Serves /mcp for as long as the block lasts. A session manager can only run once, so each start of the app
    makes its own."""
    mcp.streamable_http_app(  # called for the manager it makes; its routes are replaced by the ones below
        stateless_http=True,  # an older client's next request can reach the other worker
        json_response=True,
        transport_security=SECURITY,
    )
    async with mcp.session_manager.run():
        yield


class Endpoint:
    async def __call__(self, scope, receive, send):
        await mcp.session_manager.handle_request(scope, receive, send)


# Two routes, not a mount: mounted at "/", it would catch every unknown path, and the app's own 405s and
# trailing-slash redirects would turn into 404s. Without its own route, /mcp/ would redirect to a private address.
routes = [Route("/mcp", Endpoint()), Route("/mcp/", Endpoint())]
