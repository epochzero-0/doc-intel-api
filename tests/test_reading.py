"""Reading a file and splitting it. The PDFs are made here: a real policy can't be committed."""
import fitz
import pytest
from docx import Document as Word

from app.database import SessionLocal
from app.models import Chunk, Document, User
from app.processing import embedder
from app.processing.embedder import PASSAGE, make_passages
from app.processing.parser import Block, read_blocks
from tests.conftest import FAKE_VECTOR, register_and_login

BOLD = "hebo"


class Pdf:
    """Lines put where they're told, on A4 pages."""

    def __init__(self):
        self.doc = fitz.open()

    def page(self, number=None, of=None):
        self.now = self.doc.new_page()
        if number:
            self.write(270, 810, f"Page {number} of {of}")
        return self

    def write(self, x, y, text, font="helv", size=9, color=(0, 0, 0)):
        self.now.insert_text((x, y), text, fontname=font, fontsize=size, color=color)
        return self

    def grid(self, xs, ys):
        for x in xs:
            self.now.draw_line((x, ys[0]), (x, ys[-1]))
        for y in ys:
            self.now.draw_line((xs[0], y), (xs[-1], y))
        return self

    def read(self, tmp_path):
        path = tmp_path / "made-up.pdf"
        self.doc.save(path)
        return read_blocks(str(path))


def passages(blocks):
    return make_passages(blocks)


def holding(found, text):
    (one,) = [p for p in found if text in (p.content if hasattr(p, "content") else p.text)]
    return one


def exclusions():
    """A list that starts under a heading on one page and goes on over the next."""
    pdf = Pdf().page(1, 3)
    pdf.write(48, 60, "The club agrees to lend members a kayak on the terms set out in this short document.")
    pdf.write(48, 100, "WHAT WE LEAVE OUT", BOLD)
    pdf.write(48, 125, "This agreement does not cover any loss arising directly or indirectly from:")
    y = 150
    for n, item in enumerate(("Storms at sea and any flooding that follows them, wherever they happen;",
                              "Fire, unless the fire brigade was called at once;", "Theft from an unlocked boat house;"), 1):
        pdf.write(48, y, f"{n}.", BOLD).write(70, y, item)
        y += 22
    pdf.page(2, 3).write(48, 60, "4.", BOLD).write(70, 60, "Juggling;")
    pdf.write(48, 82, "5.", BOLD).write(70, 82, "Use of the kayak by anyone who isn't a member of the club, or who has")
    pdf.write(70, 93, "let their membership lapse.")
    pdf.write(48, 130, "RETURNING THE KAYAK", BOLD).write(48, 150, "Bring it back clean and dry before the end of the day.")
    pdf.page(3, 3).write(48, 60, "Ask the club secretary about anything this document leaves unclear.")
    return pdf


def test_a_list_item_carries_its_lead_in_and_heading_over_a_page_break(tmp_path):
    item = holding(exclusions().read(tmp_path), "Juggling")
    assert item.section == "WHAT WE LEAVE OUT" and "does not cover" in item.lead
    assert (item.page_start, item.page_end) == (2, 2)

    passage = holding(passages(exclusions().read(tmp_path)), "Juggling")
    assert "does not cover" in passage.content and "WHAT WE LEAVE OUT" in passage.content


def test_the_list_ends_where_the_next_heading_starts(tmp_path):
    after = holding(exclusions().read(tmp_path), "clean and dry")
    assert (after.section, after.lead) == ("RETURNING THE KAYAK", None)


def test_an_item_over_two_lines_is_one_block(tmp_path):
    assert "who has let their membership lapse." in holding(exclusions().read(tmp_path), "5.").text


def test_page_footers_are_dropped(tmp_path):
    assert not any("Page" in b.text for b in exclusions().read(tmp_path))


def test_a_smaller_heading_keeps_the_bigger_one_above_it(tmp_path):
    pdf = Pdf().page().write(40, 80, "General exclusions", BOLD, 24)
    pdf.write(40, 120, "High places", BOLD, 11).write(40, 135, "Walking on any roof more than three metres above the ground is one.")
    pdf.write(40, 170, "Deep places", BOLD, 11).write(40, 185, "Swimming in any lake more than three metres below the surface is one.")
    found = pdf.read(tmp_path)
    assert holding(found, "roof").section == "General exclusions > High places"
    assert holding(found, "lake").section == "General exclusions > Deep places"


def test_two_columns_are_read_one_after_the_other(tmp_path):
    pdf = Pdf().page()
    for i in range(12):
        pdf.write(40, 80 + i * 11, f"left line {i} runs nearly the whole way across it")
        pdf.write(311, 80 + i * 11, f"right line {i} runs nearly the whole way across it")
    text = " ".join(b.text for b in pdf.read(tmp_path))
    assert text.index("left line 11") < text.index("right line 0")


def test_table_rows_carry_their_column_names_and_are_not_repeated(tmp_path):
    pdf = Pdf().page().write(50, 80, "Fees", BOLD, 12).write(50, 95, "What each kind of member pays for a year on the water.")
    pdf.grid((50, 200, 300, 400), (110, 130, 150, 170))
    for y, row in ((124, ("Member", "Weekday", "Weekend")), (144, ("Adult", "$40", "$60")), (164, ("Junior", "$15", "$25"))):
        for x, cell in zip((55, 205, 305), row):
            pdf.write(x, y, cell, BOLD if y == 124 else "helv")
    found = pdf.read(tmp_path)
    row = holding(found, "Junior")
    assert (row.text, row.section) == ("Junior: Weekday = $15; Weekend = $25", "Fees")
    assert sum("$60" in b.text for b in found) == 1


def test_a_table_with_no_lines_of_its_own_is_read_by_its_columns(tmp_path):
    pdf = Pdf().page().write(50, 60, "What each kind of member can claim back in a year is set out in the table below.")
    for x, name in ((95, "Kind of loss"), (300, "Bronze"), (390, "Silver"), (480, "Gold")):
        pdf.write(x, 100, name, BOLD, color=(1, 1, 1))
    pdf.write(50, 125, "Broken paddle", BOLD)
    for y, name, cells in ((143, "Adult", ("$20", "$30", "$40")), (161, "Junior", ("$10", "$15", "$20"))):
        pdf.write(62, y, name)
        for x, cell in zip((305, 393, 482), cells):
            pdf.write(x, y + 3, cell)
    assert holding(pdf.read(tmp_path), "Junior").text == "Broken paddle, Junior: Bronze = $10; Silver = $15; Gold = $20"


def test_a_passage_never_cuts_a_sentence_or_a_table_row():
    sentences = [f"Sentence number {i} says something of its own about kayaks and the people in them." for i in range(60)]
    rows = [Block(f"Row {i}: Weekday = ${i}; Weekend = ${i * 2}", section="Fees") for i in range(80)]
    made = passages([Block(" ".join(sentences), section="Rules"), *rows])
    text = "\n".join(p.content for p in made)
    assert all(s in text for s in sentences) and all(r.text in text for r in rows)
    assert all(len(p.content) <= PASSAGE + 20 for p in made)
    assert all(p.content.startswith(("Rules\n", "Fees\n")) for p in made)


def test_text_with_no_place_to_cut_is_still_split():
    assert max(len(p.content) for p in passages([Block("x" * 5000)])) <= PASSAGE


def test_word_tables_headings_and_lists_are_kept(tmp_path):
    doc = Word()
    doc.add_heading("Club rules", 1)
    doc.add_heading("Left out", 2)
    doc.add_paragraph("We do not lend a kayak for:")
    doc.add_paragraph("Juggling", style="List Bullet")
    table = doc.add_table(rows=2, cols=3)
    for row, cells in zip(table.rows, (("Member", "Weekday", "Weekend"), ("Junior", "$15", "$25"))):
        for cell, text in zip(row.cells, cells):
            cell.text = text
    path = tmp_path / "rules.docx"
    doc.save(path)
    found = read_blocks(str(path))
    item = holding(found, "Juggling")
    assert (item.section, item.lead, item.page_start) == ("Club rules > Left out", "We do not lend a kayak for:", None)
    assert holding(found, "Junior").text == "Junior: Weekday = $15; Weekend = $25"


def send(client, headers, name, body):
    r = client.post("/documents/upload", headers=headers, files={"file": (name, body)})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def status(client, headers, doc_id):
    return client.get(f"/documents/{doc_id}/status", headers=headers).json()["status"]


def chunks_of(client, headers, doc_id, query="anything"):
    r = client.post("/documents/chat", headers=headers, json={"query": query, "document_id": doc_id})
    assert r.status_code == 200, r.text
    return r.json()["metadata"]["chunks"]


def test_an_uploaded_pdf_has_pages_and_sections(client, tmp_path):
    exclusions().read(tmp_path)
    headers = register_and_login(client, "a@example.com")
    doc_id = send(client, headers, "kayak.pdf", (tmp_path / "made-up.pdf").read_bytes())
    assert status(client, headers, doc_id) == "completed"
    with SessionLocal() as db:
        kept = db.query(Chunk).filter_by(document_id=doc_id).order_by(Chunk.chunk_index).all()
        (juggling,) = [c for c in kept if "Juggling" in c.content]
        assert (juggling.page_start, juggling.page_end, juggling.section) == (1, 2, "WHAT WE LEAVE OUT")
        assert [c.chunk_index for c in kept] == list(range(len(kept)))
    assert chunks_of(client, headers, doc_id)[0]["page"] == 1


def test_a_short_text_file_is_one_passage_in_its_own_words(client):
    headers = register_and_login(client, "a@example.com")
    doc_id = send(client, headers, "notes.txt", b"The boat house code\nis 4417.\n\nAsk Sam for the key.\n")
    (chunk,) = chunks_of(client, headers, doc_id)
    assert (chunk["content"], chunk["page"], chunk["section"]) == ("The boat house code is 4417.\nAsk Sam for the key.", None, None)


@pytest.mark.parametrize("name", ["scan.pdf", "empty.txt", "broken.pdf", "photo.png"])
def test_a_file_with_no_text_to_read_ends_as_failed(client, name):
    body = b"  \n "
    if name == "scan.pdf":
        doc = fitz.open()
        doc.new_page()
        body = doc.tobytes()
    headers = register_and_login(client, "a@example.com")
    assert status(client, headers, send(client, headers, name, body)) == "failed"


def test_a_document_from_before_pages_were_kept_still_answers(client):
    headers = register_and_login(client, "old@example.com")
    text = "This agreement does not cover juggling. " * 60
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="old@example.com").one()
        doc = Document(filename="old.pdf", user_id=user.id, status="completed")
        doc.chunks = [Chunk(content=text[i:i + 800], chunk_index=n, embedding=FAKE_VECTOR)
                      for n, i in enumerate(range(0, len(text), 700))]
        db.add(doc)
        db.commit()
        doc_id = doc.id
    found = chunks_of(client, headers, doc_id, "juggling?")
    assert found and all((c["page"], c["section"]) == (None, None) and "juggling" in c["content"] for c in found)


def test_passages_are_embedded_in_batches_and_in_order(monkeypatch):
    sent = []

    def embed(texts):
        sent.append(len(texts))
        return [[float(t.split()[-1])] for t in texts]

    monkeypatch.setattr(embedder, "embed", embed)
    assert embedder.get_embeddings([f"passage {i}" for i in range(150)]) == [[float(i)] for i in range(150)]
    assert sent == [64, 64, 22]


def test_bold_lines_with_nothing_under_them_are_kept(tmp_path):
    pdf = Pdf().page().write(50, 80, "Reach us", BOLD, 14)
    pdf.write(50, 110, "Boat house: 5550 1234", BOLD).write(50, 140, "Office: 5550 9876", BOLD)
    text = " ".join(b.text for b in pdf.read(tmp_path))
    assert "5550 1234" in text and "5550 9876" in text


def test_a_row_that_goes_on_over_the_page_stays_with_its_name(tmp_path):
    pdf = Pdf()
    for top, rows in ((700, (("Term", "Meaning"), ("Paddle", "A pole with a flat blade at one end, sold by a shop that"))),
                      (60, (("Term", "Meaning"), ("", "keeps the receipt, and that is long enough to reach the water from the seat, whoever is sitting in it;"),
                            ("Seat", "The part of a kayak that a member sits on.")))):
        pdf.page().grid((40, 130, 580), [top + 20 * i for i in range(len(rows) + 1)])
        for i, row in enumerate(rows):
            for x, cell in zip((45, 135), row):
                pdf.write(x, top + 14 + 20 * i, cell, BOLD if i == 0 or x == 45 else "helv")
    row = holding(pdf.read(tmp_path), "Paddle")
    assert "sold by a shop that keeps the receipt" in row.text and (row.page_start, row.page_end) == (1, 2)
