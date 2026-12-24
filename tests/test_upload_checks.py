"""Which files are taken: type, size, pages, and what a small file unpacks to. And how many are read at once."""
import io
import threading
import time
import zipfile
from pathlib import Path

import docx
import fitz
import pytest

from app import limits, main, uploads
from app.database import SessionLocal
from app.models import Document
from tests.conftest import register_and_login

MB = 1024 * 1024
TOO_BIG = {"code": "file_too_big", "detail": "This file is over 5 MB."}
TOO_MUCH_TEXT = {"code": "too_much_text", "detail": "This file has over 600,000 characters, about 100 pages."}
PDFS = Path(__file__).resolve().parent.parent / "data" / "pdfs"


@pytest.fixture
def a(client):
    return register_and_login(client, "a@example.com")


def send(client, headers, name, data):
    return client.post("/documents/upload", headers=headers, files={"file": (name, data, "application/octet-stream")})


def answer(r):
    return r.status_code, r.json()


def pdf(pages, **save):
    with fitz.open() as doc:
        for n in range(pages):
            doc.new_page().insert_text((72, 400), f"Rule {n}.")
        return doc.tobytes(**save)


def word(text="Rule 1."):
    file = io.BytesIO()
    d = docx.Document()
    d.add_paragraph(text)
    d.save(file)
    return file.getvalue()


def repacked(data, **parts):
    """The .docx with these parts put in or replaced; __ stands for / and _xml for .xml."""
    parts = {name.replace("__", "/").replace("_xml", ".xml"): body for name, body in parts.items()}
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for name, body in {**{name: old.read(name) for name in old.namelist()}, **parts}.items():
            new.writestr(name, body)
    return out.getvalue()


def stored():
    with SessionLocal() as db:
        return [d.status for d in db.query(Document)]


# --- size

def test_five_mb_is_taken_and_one_byte_more_is_not(client, a):
    page = pdf(1)
    assert send(client, a, "a.pdf", page.ljust(5 * MB, b"\n")).status_code == 200
    assert answer(send(client, a, "a.pdf", page.ljust(5 * MB + 1, b"\n"))) == (413, TOO_BIG)
    assert len(stored()) == 1


def test_a_refused_file_does_not_use_up_an_upload(client, a):
    for _ in range(4):
        assert send(client, a, "a.pdf", b"x" * (6 * MB)).status_code == 413
    assert send(client, a, "a.pdf", pdf(1)).status_code == 200


FORM_OPENING = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n'


def form(chunks):
    yield FORM_OPENING
    yield from chunks
    yield b"\r\n--b--\r\n"


FORM = {"Content-Type": "multipart/form-data; boundary=b"}


@pytest.mark.parametrize("length", [{}, {"Content-Length": "100"}, {"Content-Length": "many"}])
def test_a_body_with_no_length_or_a_false_one_is_counted(client, a, length):
    r = client.post("/documents/upload", headers={**a, **FORM, **length}, content=form([b"x" * MB] * 6))
    assert answer(r) == (413, TOO_BIG)
    assert stored() == []


def run(scope_headers, path, chunks):
    """The app with a hand-made request: returns the status and how many chunks were read."""
    import asyncio
    read, sent = [], []

    async def receive():
        read.append(1)
        opening = FORM_OPENING if len(read) == 1 else b""
        return {"type": "http.request", "body": opening + b"x" * MB, "more_body": len(read) < chunks}

    async def respond(message):
        sent.append(message)
    scope = {"type": "http", "method": "POST", "path": path, "raw_path": path.encode(), "query_string": b"",
             "headers": scope_headers, "http_version": "1.1", "scheme": "http", "server": ("x", 80),
             "client": ("x", 1), "root_path": ""}
    asyncio.run(main.app(scope, receive, respond))
    return sent[0]["status"], len(read)


def test_a_true_length_is_refused_before_any_of_the_body_is_read():
    assert run([(b"content-length", b"60000000")], "/documents/upload", 60) == (413, 0)


def test_with_no_length_reading_stops_at_the_limit():
    assert run([(b"content-type", b"multipart/form-data; boundary=b")], "/documents/upload", 60) == (413, 6)
    assert run([(b"content-type", b"application/json")], "/demo/chat", 60) == (413, 1)


@pytest.mark.parametrize("path", ["/demo/chat", "/documents/chat", "/auth/register", "/auth/login", "/demo/feedback"])
def test_every_other_route_takes_64_kb(client, path):
    r = client.post(path, content=b"x" * (64 * 1024 + 1))
    assert answer(r) == (413, {"code": "request_too_big", "detail": "This request is too big."})
    assert client.post(path, content=b"x" * 64 * 1024).status_code in (401, 422)


@pytest.mark.parametrize("chunked", [False, True])
def test_a_browser_can_read_the_refusal(client, a, chunked):
    origin = {"Origin": "http://localhost:3000"}
    body = b"x" * (6 * MB)
    r = client.post("/documents/upload", headers={**a, **FORM, **origin}, content=form([body]) if chunked else body)
    assert r.status_code == 413 and r.headers["access-control-allow-origin"] == "http://localhost:3000"


# --- type

@pytest.mark.parametrize("name", ["a.md", "a.doc", "a.exe", "a", "pdf", ".pdf"])
def test_an_unsupported_type_is_refused_at_once(client, a, name):
    assert answer(send(client, a, name, b"text")) == (
        415, {"code": "unsupported_type", "detail": "This file isn't a PDF, Word (.docx) or text (.txt) file."})
    assert stored() == []


def test_an_image_called_pdf_is_refused(client, a):
    image = fitz.Pixmap(fitz.csRGB, 20, 20, bytes(1200), False).tobytes("png")
    r = send(client, a, "a.pdf", image)
    assert answer(r) == (415, {
        "code": "unsupported_type", "detail": "This file isn't a PDF, though its name says it is."})


@pytest.mark.parametrize("name, data", [("A.PDF", pdf(1)), ("a.docx", word()), ("a.txt", b"Rule 1.")])
def test_each_supported_type_is_still_read(client, a, name, data):
    assert send(client, a, name, data).status_code == 200
    assert stored() == ["completed"]


@pytest.mark.parametrize("name, data", [
    ("a.pdf", b"%PDF-1.7 broken"), ("a.docx", b"not a zip"), ("a.txt", b"\xff\xfe\x00"), ("a.txt", b""),
    ("locked.pdf", pdf(1, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"))])
def test_a_file_that_cannot_be_read_is_accepted_and_fails_as_before(client, a, name, data):
    assert send(client, a, name, data).status_code == 200
    assert stored() == ["failed"]


# --- pages and characters

def test_100_pages_are_taken_and_101_are_not(client, a):
    assert send(client, a, "a.pdf", pdf(100)).status_code == 200
    assert answer(send(client, a, "a.pdf", pdf(101))) == (
        413, {"code": "too_many_pages", "detail": "This PDF has 101 pages. The most is 100."})
    assert stored() == ["completed"]


@pytest.mark.parametrize("name, make, spare", [
    ("a.txt", str.encode, 0), ("a.docx", word, 100)])  # the space between a .docx's tags is counted too
def test_600000_characters_are_taken_and_more_are_not(client, a, name, make, spare):
    text = ("word " * 120_000)[:-1] + "."
    assert send(client, a, name, make(text[spare:])).status_code == 200
    assert answer(send(client, a, name, make(text + "."))) == (413, TOO_MUCH_TEXT)


def test_a_word_zip_bomb_is_refused_without_unpacking_it(client, a, monkeypatch):
    bomb = repacked(word(), word__media__a=b"\0" * (200 * MB))
    assert len(bomb) < MB
    monkeypatch.setattr(zipfile.ZipFile, "read", lambda *_: pytest.fail("unpacked"))
    assert answer(send(client, a, "a.docx", bomb)) == (413, {
        "code": "file_too_big", "detail": "This file unpacks to over 20 MB. Try it with fewer pictures."})
    assert stored() == []


def test_a_zip_bomb_that_lies_about_its_size_never_unpacks_past_the_lie(client, a):
    """Its text declares 1,000 bytes and holds 200 MB."""
    size = 200 * MB
    bomb = bytearray(repacked(word(), zz=b" " * size))
    real, false = size.to_bytes(4, "little"), (1000).to_bytes(4, "little")
    assert bomb.count(real) >= 1
    bomb = bytes(bomb).replace(real, false)
    with zipfile.ZipFile(io.BytesIO(bomb)) as parts:
        with parts.open("zz") as part:
            try:
                assert len(part.read()) <= 1000
            except zipfile.BadZipFile:
                pass  # the checksum doesn't match
    assert send(client, a, "a.docx", bomb).status_code == 200


def page_drawing(instructions):
    """One page drawn by these instructions."""
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 400), "x")
        doc.update_stream(page.get_contents()[0], instructions)
        return doc.tobytes(deflate=True)


LINE = b"(the rules of this cover apply to all) Tj T* "


@pytest.mark.parametrize("instructions", [
    b"BT /helv 9 Tf 1 0 0 1 72 400 Tm " + LINE * 600 + b"ET",  # 22,200 characters, over each other
    b"BT /helv 9 Tf 1 0 0 1 72 400 Tm " + LINE * 400_000 + b"ET",  # 52 KB that would take minutes to read
    b"0 0 m 9 9 l S " * 400_000])
def test_a_page_made_to_be_slow_to_read_is_refused(client, a, instructions):
    start = time.perf_counter()
    r = send(client, a, "a.pdf", page_drawing(instructions))
    assert answer(r) == (413, {"code": "too_much_text", "detail": "Page 1 of this PDF holds too much to read."})
    assert time.perf_counter() - start < 5


def test_a_full_page_is_taken(client, a):
    body = b"BT /helv 9 Tf 9 TL 1 0 0 1 72 780 Tm " + LINE * 85 + b"ET"
    assert send(client, a, "a.pdf", page_drawing(body)).status_code == 200
    assert stored() == ["completed"]


def table(span):
    """A .docx with a table whose first cell has this inside its properties."""
    file = io.BytesIO()
    d = docx.Document()
    d.add_table(2, 2).cell(0, 0).text = "Limit"
    d.save(file)
    with zipfile.ZipFile(file) as parts:
        xml = parts.read("word/document.xml").replace(b"<w:tcPr>", b"<w:tcPr>" + span, 1)
    return repacked(file.getvalue(), word__document_xml=xml)


@pytest.mark.parametrize("span, status", [
    (b'<w:gridSpan w:val="2"/>', 200), (b'<w:gridSpan w:val="63"/>', 200), (b'<w:gridSpan w:val="64"/>', 413),
    (b'<w:gridSpan w:val="300000000"/>', 413), (b"<w:gridSpan w:val='300000000'></w:gridSpan>", 413),
    (b'<w:gridSpan w:val="&#51;00000000"/>', 413)])
def test_a_cell_that_claims_to_span_millions_of_columns_is_refused(client, a, span, status):
    r = send(client, a, "a.docx", table(span))
    assert r.status_code == status
    if status == 413:
        assert r.json()["detail"] == "This file has a table that is too wide to read."


# --- a file inside every limit that turns into too much

@pytest.mark.parametrize("texts, ok", [
    (["x"] * 2000, True), (["x"] * 2001, False), (["x" * 8000], True), (["x" * 8001], False),
    (["x" * 1000] * 2000, True), (["x" * 1001] * 2000, False), ([], True)])
def test_a_document_that_makes_too_many_passages_costs_nothing(monkeypatch, texts, ok):
    paid = []
    monkeypatch.undo()  # the real get_embeddings
    monkeypatch.setattr("app.processing.embedder.embed", lambda batch: paid.append(1) or batch)
    if ok:
        assert len(main.get_embeddings(texts)) == len(texts)
    else:
        with pytest.raises(ValueError):
            main.get_embeddings(texts)
        assert paid == []


# --- the demo's own documents

@pytest.mark.skipif(not PDFS.exists(), reason="the policies aren't downloaded (scripts/fetch_corpus.py)")
def test_every_document_in_the_corpus_is_inside_the_limits():
    for path in PDFS.glob("*.pdf"):
        with open(path, "rb") as file:
            uploads.check_file(file, ".pdf")


def test_a_policy_as_big_as_the_largest_is_taken(client, a):
    """1.9 MB and 46 pages are the most in the demo."""
    assert send(client, a, "a.pdf", pdf(46).ljust(1_932_321, b"\n")).status_code == 200


def test_every_policys_page_count_is_inside_the_limit():
    from app.demo import DEMO_ROWS
    assert max(int(row["pages"]) for row in DEMO_ROWS) <= limits.FILE_PAGES


# --- one at a time

def test_one_document_is_read_at_a_time_and_the_rest_wait_as_processing(client, monkeypatch):
    headers = [register_and_login(client, f"{i}@example.com") for i in range(3)]
    now, most, seen = [], [], []

    def read(doc_id, key):
        now.append(doc_id)
        most.append(len(now))
        time.sleep(0.3)
        seen.append(stored())
        now.remove(doc_id)
    monkeypatch.setattr(main, "process_document_task", read)
    threads = [threading.Thread(target=send, args=(client, h, "a.txt", b"x")) for h in headers]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert most == [1, 1, 1]
    assert seen[-1] == ["processing"] * 3


def test_a_waiting_upload_holds_no_database_connection(client, a, monkeypatch):
    from app.database import engine
    held = []
    monkeypatch.setattr(main, "process_document_task", lambda *_: held.append(engine.pool.checkedout()))
    assert send(client, a, "a.txt", b"x").status_code == 200
    assert held == [0]
