"""What a request's body and an uploaded file are checked for before anything is kept. The limits are in app/limits.py."""
import logging
import os
import re
import shutil
import tempfile
import threading
import zipfile
import zlib
from typing import BinaryIO

import fitz  # PyMuPDF
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from app import limits
from app.limits import Refused

log = logging.getLogger("docintel")

MB = 1024 * 1024
UPLOAD_PATH = "/documents/upload"
EXTENSIONS = (".pdf", ".docx", ".txt")  # those app/processing/parser.py has a reader for
FORM_BYTES = 64 * 1024  # what the form adds around the file
_one_at_a_time = threading.Lock()


def file_too_big() -> Refused:
    return Refused(413, "file_too_big", f"This file is over {limits.FILE_MB} MB.")


def too_much_text() -> Refused:
    return Refused(413, "too_much_text",
                   f"This file has over {limits.FILE_CHARS:,} characters, about {limits.FILE_PAGES} pages.")


class BodyLimit:
    """Refuses a body that is too big, by its Content-Length before any of it is read, or by counting what arrives when
    that is missing or false. FastAPI reads the whole body before it checks who is asking, on every route."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"] == UPLOAD_PATH:
            most, refusal = limits.FILE_MB * MB + FORM_BYTES, file_too_big()
        else:
            most, refusal = limits.BODY_KB * 1024, Refused(413, "request_too_big", "This request is too big.")

        length = Headers(scope=scope).get("content-length", "")
        if re.fullmatch(r"[0-9]{1,20}", length) and int(length) > most:
            response = JSONResponse({"code": refusal.code, "detail": refusal.detail}, status_code=refusal.status_code)
            return await response(scope, receive, send)

        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > most:
                raise refusal  # an HTTPException, so FastAPI passes it on to main.py's handler
            return message

        await self.app(scope, counted, send)


def check_file(file: BinaryIO, extension: str) -> None:
    """Raises Refused if the file is of a type or size the service doesn't take. One that can't be opened passes: it is
    read like any other and ends as "failed"."""
    if extension not in EXTENSIONS:
        raise Refused(415, "unsupported_type", "This file isn't a PDF, Word (.docx) or text (.txt) file.")
    if file.seek(0, os.SEEK_END) > limits.FILE_MB * MB:
        raise file_too_big()
    file.seek(0)
    # On disk with its extension, so that PyMuPDF takes it for the same type here as when it's read
    fd, path = tempfile.mkstemp(suffix=extension)
    try:
        with os.fdopen(fd, "wb") as copy:
            shutil.copyfileobj(file, copy)
        with _one_at_a_time:
            {".pdf": _check_pdf, ".docx": _check_docx, ".txt": _check_txt}[extension](path)
    except Refused:
        raise
    except Exception as e:
        log.warning("an uploaded %s could not be opened: %s", extension, type(e).__name__)
    finally:
        os.remove(path)
        file.seek(0)


def _check_pdf(path: str) -> None:
    with fitz.open(path) as doc:
        if not doc.is_pdf:  # PyMuPDF goes by the content, and opens e-books and images too
            raise Refused(415, "unsupported_type", "This file isn't a PDF, though its name says it is.")
        if doc.page_count > limits.FILE_PAGES:
            raise Refused(413, "too_many_pages",
                          f"This PDF has {doc.page_count:,} pages. The most is {limits.FILE_PAGES}.")


        chars = 0
        for page in doc:
            if _unpacked(page) > limits.PAGE_UNPACKED_MB * MB:
                raise page_too_full(page)
            on_page = len(page.get_text())
            if on_page > limits.PAGE_CHARS:
                raise page_too_full(page)
            chars += on_page
        if chars > limits.FILE_CHARS:
            raise too_much_text()


def page_too_full(page) -> Refused:
    return Refused(413, "too_much_text", f"Page {page.number + 1} of this PDF holds too much to read.")


def _unpacked(page) -> int:
    """The bytes of instructions that draw the page, not unpacking more than is needed to tell it's too many."""
    most, total = limits.PAGE_UNPACKED_MB * MB, 0
    for xref in {*page.get_contents(), *(form[0] for form in page.get_xobjects())}:
        raw = page.parent.xref_stream_raw(xref) or b""
        if "FlateDecode" in page.parent.xref_get_key(xref, "Filter")[1]:
            try:
                raw = zlib.decompressobj().decompress(raw, most + 1)
            except zlib.error:
                pass  # PyMuPDF reads what it can of a damaged one
        total += len(raw)
        if total > most:
            break
    return total


GRID = re.compile(rb"<[^/>][^>]*?grid(?:Span|Before|After)\b[^>]*>")
COLUMNS = re.compile(rb"""val\s*=\s*["'](\d{1,2})["']""")


def _check_docx(path: str) -> None:
    with zipfile.ZipFile(path) as parts:
        # The sizes the file declares. zipfile never unpacks more than that, whatever the part really holds.
        if sum(part.file_size for part in parts.infolist()) > limits.DOCX_UNPACKED_MB * MB:
            raise Refused(413, "file_too_big",
                          f"This file unpacks to over {limits.DOCX_UNPACKED_MB} MB. Try it with fewer pictures.")
        xml = parts.read("word/document.xml")
    # python-docx repeats a cell once for every column it says it spans
    for tag in GRID.findall(xml):
        columns = COLUMNS.search(tag)
        if not columns or int(columns.group(1)) > limits.DOCX_COLUMNS:
            raise Refused(413, "file_too_big", "This file has a table that is too wide to read.")
    text = re.sub(rb"<[^>]*>", b"", xml)
    if len(text.decode("utf-8", "replace")) > limits.FILE_CHARS:
        raise too_much_text()


def _check_txt(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        if len(f.read()) > limits.FILE_CHARS:
            raise too_much_text()


def check_passages(texts: list[str]) -> None:
    """The last check before a document costs anything. One within every limit above can still be built to repeat a
    long heading over thousands of passages."""
    if (len(texts) > limits.PASSAGES or sum(map(len, texts)) > limits.PASSAGES_CHARS
            or max(map(len, texts), default=0) > limits.PASSAGE_CHARS):
        raise ValueError(f"{len(texts)} passages with {sum(map(len, texts))} characters: more than a document may make")
