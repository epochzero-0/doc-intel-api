"""A file in, blocks out: each paragraph, list item or table row with its page, its headings and the sentence that
introduced its list.

    read_blocks("report.pdf")   # [] when there's no text to read, or the type isn't supported
"""
import logging
import os
import re
from dataclasses import dataclass

import fitz  # PyMuPDF
from docx import Document as DocxReader
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph as DocxParagraph

from app.processing.layout import Line, clean, page_lines, reading_order, repeated_lines
from app.processing.tables import aligned_tables, render_row, row_blocks, ruled_tables

log = logging.getLogger("docintel")

LEAD_MAX = 400  # characters; of a longer lead-in only the last sentence is carried
HEADING_WORDS = 20
ABOVE = " > "  # between a heading and the one under it

BULLET = r"[•●○◦▪■□➢➤❖✓✔·\-–—*o\u00b7\ue000-\uf8ff]"
NUMBERED = r"\(?(?:\d{1,3}|[A-Za-z]|[ivxIVX]{1,5})[.)]|\d{1,2}(?:\.\d{1,2}){1,3}\.?"
MARKER = re.compile(rf"^(?:{BULLET}|{NUMBERED})(?=\s|$)")
SENTENCE_END = re.compile(r"[.;!?][\"'”’)]*(?:\s+(?:and/or|and|or))?$")
DEFINES = re.compile(r"^\W*[^\W\d][^.;:]{0,60}?(?:\s(?:shall mean|means?|refers? to)\b|\s[-–—]\s|:\s)")


@dataclass
class Block:
    text: str
    page_start: int | None = None
    page_end: int | None = None
    section: str | None = None  # the headings above it, outermost first
    lead: str | None = None  # the sentence its list hangs from, or its table's column names
    label: str | None = None  # a table row's name, repeated if the row is too long for one passage


def read_blocks(file_path: str) -> list[Block]:
    ext = os.path.splitext(file_path)[1].lower()
    reader = {".pdf": read_pdf, ".docx": read_docx, ".txt": read_txt}.get(ext)
    if reader is None:
        log.warning("unsupported file type: %s", ext)
        return []
    try:
        blocks = reader(file_path)
    except Exception:
        log.exception("could not parse %s", file_path)
        return []
    for block in blocks:  # a contents page's dotted lines
        block.text = re.sub(r"\s*(?:\.\s?){4,}\s*", " ", block.text).strip()
        block.lead = block.lead and re.sub(r"\s*(?:\.\s?){4,}\s*", " ", block.lead).strip()
    return [b for b in blocks if b.text]


def read_txt(file_path: str) -> list[Block]:
    with open(file_path, encoding="utf-8") as f:
        return [Block(clean(part)) for part in re.split(r"\n\s*\n", f.read())]


class Outline:
    """The headings and lists open at this point of the document."""

    def __init__(self):
        self.headings: list[tuple[tuple, str]] = []  # (rank, text): a smaller rank is a bigger heading
        self.lists: list[dict] = []  # innermost last: x of its markers, its lead-in, its open item
        self.blocks: list[Block] = []
        self.before: tuple[float, Block] | None = None  # the paragraph just read, a possible lead-in
        self.glossary: list | None = None  # the headings over a run of definitions
        self.bare: tuple[str, int | None] | None = None  # a heading with nothing under it yet, and its page

    @property
    def section(self) -> str | None:
        return ABOVE.join(text for _, text in self.headings) or None

    def heading(self, rank: tuple, text: str, page: int | None) -> None:
        kept = len(self.headings)
        while kept and not outranks(self.headings[kept - 1][0], rank):
            kept -= 1
        if kept < len(self.headings):
            self.keep_bare(kept)
        self.headings = self.headings[:kept]
        self.bare = (text, page)
        if text.lower() not in (t.lower() for _, t in self.headings):
            self.headings.append((rank, text))
        self.lists, self.before = [], None

    def keep_bare(self, kept: int = 0) -> None:
        """A line that looked like a heading, with nothing under it, is text: a phone number in bold, say."""
        if self.bare:
            text, page = self.bare
            section = ABOVE.join(t for _, t in self.headings[:kept] if t != text) or None
            self.blocks.append(Block(text, page, page, section))
            self.bare = None

    def definition(self) -> None:
        """A term defined in bold at the start of its paragraph. One that is printed as a heading ends at the next."""
        if self.glossary and self.headings[:len(self.glossary)] == self.glossary:
            if len(self.headings) > len(self.glossary):
                self.headings = list(self.glossary)
                self.lists = []
        else:
            self.glossary = list(self.headings)

    def add(self, block: Block) -> Block:
        block.section, self.bare = self.section, None
        self.blocks.append(block)
        return block

    def lead(self) -> str | None:
        return " ".join(filter(None, (level["lead"] for level in self.lists))) or None

    def item(self, x: float, text: str, page: int | None) -> None:
        while self.lists and x < self.lists[-1]["x"] - 4:
            self.lists.pop()
        if not self.lists or x > self.lists[-1]["x"] + 4:
            self.lists.append({"x": x, "lead": self._lead_in(), "item": None})
        self.lists[-1]["item"] = self.add(Block(text, page, page, lead=self.lead()))
        self.before = (x, self.lists[-1]["item"])

    def _lead_in(self) -> str | None:
        """The paragraph or item just before a list, if it reads on into the list."""
        if not self.before:
            return None
        text = self.before[1].text
        if SENTENCE_END.search(text):
            return None
        if len(text) > LEAD_MAX:
            text = re.split(r"(?<=[.;!?])\s+", text)[-1]
        return text if len(text) <= LEAD_MAX else None

    def paragraph(self, x: float, text: str, page: int | None) -> None:
        while self.lists and x <= self.lists[-1]["x"] + 4:
            self.lists.pop()
        if self.lists:  # indented under an open item: more of it
            item = self.lists[-1]["item"]
            item.text, item.page_end = join(item.text, text), page
            self.before = (x, item)
            return
        last = self.before[1] if self.before else None
        if last and last.page_end != page and not SENTENCE_END.search(last.text) and text[:1].islower():
            last.text, last.page_end = join(last.text, text), page  # one paragraph over a page break
            return
        self.before = (x, self.add(Block(text, page, page)))

    def introduces(self, x: float) -> bool:
        """An indented paragraph after a line ending in a colon is a list item, even when its bullet isn't text."""
        if self.lists and self.lists[-1].get("plain") and abs(x - self.lists[-1]["x"]) <= 4:
            return True
        return bool(self.before) and self.before[1].text.endswith(":") and x > self.before[0] + 6


def outranks(upper: tuple, lower: tuple) -> bool:
    """Whether a heading keeps the next one under it. Capitals beat small letters a point larger."""
    if len(upper) > 1 and upper[1] and not lower[1] and lower[0] - upper[0] <= 1:
        return False
    return upper < lower


def join(first: str, second: str) -> str:
    return first + ("" if re.search(r"\w-$", first) and second[:1].islower() else " ") + second


def read_pdf(file_path: str) -> list[Block]:
    pages = []
    with fitz.open(file_path) as doc:
        for page in doc:
            lines = page_lines(page)
            try:
                above = pages[-1][2][-1] if pages and pages[-1][2] else None
                tables = ruled_tables(page, lines, above)
            except Exception:
                log.exception("page %d: tables not read", page.number + 1)
                tables = []
            pages.append((page.rect.height, lines, tables))
            if len(pages) % 20 == 0:  # the library keeps what it decoded, up to 256 MB
                fitz.TOOLS.store_shrink(100)

    furniture = repeated_lines([(height, lines) for height, lines, _ in pages])
    body = body_style([line for _, lines, _ in pages for line in lines])
    outline = Outline()
    for number, (height, lines, tables) in enumerate(pages, 1):
        lines = [line for line in lines if id(line) not in furniture]
        in_table = {id(line) for table in tables for line in table.lines}
        rest = [line for line in lines if id(line) not in in_table]
        tables = tables + aligned_tables(rest)
        in_table |= {id(line) for table in tables for line in table.lines}
        rest = [line for line in rest if id(line) not in in_table]
        for part in reading_order(rest, tables):
            if isinstance(part, list):
                read_text(outline, part, number, height, body)
            else:
                read_table(outline, part, number)
    outline.keep_bare()
    return outline.blocks


def read_table(outline: Outline, table, page: int) -> None:
    for i, (text, lead, label) in enumerate(row_blocks(table)):
        last = outline.blocks[-1] if outline.blocks else None
        if i == 0 and label == "" and last and last.label and last.page_end == page - 1:
            last.text, last.page_end = join(last.text, text), page  # a row over a page break
            continue
        outline.add(Block(text, page, page, lead=lead, label=label or None))
    outline.lists, outline.before = [], None


def body_style(lines: list[Line]) -> tuple[float, int, bool]:
    """(size, colour, bold) of most of the text."""
    count: dict = {}
    for line in lines:
        key = (line.size, line.color, line.bold)
        count[key] = count.get(key, 0) + len(line.text)
    return max(count, key=count.get, default=(0, 0, False))


def beside_each_other(lines: list[Line]) -> set[int]:
    """Lines with text to their left, or in a row of three: cells of a table drawn as a picture, not headings."""
    out = set()
    for line in lines:
        row = [o for o in lines if o is not line and min(o.y1, line.y1) - max(o.y0, line.y0) > min(o.size, line.size) * 0.5]
        if len(row) >= 2 or any(o.x1 <= line.x0 for o in row):
            out.add(id(line))
    return out


def heading_rank(lines: list[Line], text: str, body: tuple, indent: float = 0) -> tuple | None:
    """Where the heading stands among the document's headings; None if this is ordinary text."""
    size, color, bold = body
    first = lines[0]
    if len(text.split()) > HEADING_WORDS or not re.search(r"[^\W\d_]{2}", text):
        return None
    if re.search(r"[.;,][\"'”’)]*$", text) or re.search(r"\.{4,}", text) or text[:1].islower():
        return None
    stands_out = (first.size >= size + 0.8 or (all(l.bold for l in lines) and not bold)
                  or (all(l.color != color and l.one_color for l in lines) and first.size >= size - 0.2))
    if not stands_out:
        return None
    marker = MARKER.match(text)
    if marker and re.fullmatch(BULLET, marker.group()):
        return None
    dots = marker.group().rstrip(".").count(".") if marker else 0
    if re.fullmatch(r"(table of )?contents", text, re.I):
        return (0, True, True, True, 9, True)  # it heads its own list and nothing after
    return (-first.size, not text.isupper(), not first.bold, bool(marker), dots, text.endswith(":"))


def read_text(outline: Outline, lines: list[Line], page: int, height: float, body: tuple) -> None:
    """One column of lines, top to bottom."""
    side_by_side = beside_each_other(lines)
    contents_page = sum(bool(re.fullmatch(r"\d{1,3}", l.text)) for l in lines) > 4
    for group in paragraphs(lines):
        text = clean(" ".join(l.text for l in group)) if len(group) == 1 else clean(join_all(group))
        if not text or (contents_page and re.fullmatch(r"\d{1,3}", text)):
            continue
        first = group[0]
        at_top = first.y1 < height * 0.12
        if at_top and text.lower() in (t.lower() for _, t in outline.headings):
            continue  # the page repeats the heading it's under
        rank = None if id(first) in side_by_side else heading_rank(group, text, body)
        marker = MARKER.match(text)
        if rank:
            outline.heading(rank, text, page)
        elif marker:
            if len(text) > len(marker.group()):
                outline.item(first.x, text, page)
        elif outline.introduces(first.x):
            outline.item(first.x, text, page)
            outline.lists[-1]["plain"] = True
        else:
            if first.bold_start and DEFINES.match(text):
                outline.definition()
            outline.paragraph(first.x, text, page)


def join_all(group: list[Line]) -> str:
    text = group[0].text
    for line in group[1:]:
        text = join(text.rstrip(), line.text.lstrip())
    return text


def paragraphs(lines: list[Line]):
    """Groups of lines. A new one starts at a marker, a wider gap, a change to or from heading type, or an indent."""
    group: list[Line] = []
    text_x = 0.0
    for line in lines:
        if group and not starts_new(group, line, text_x):
            group.append(line)
            if len(group) == 2:
                text_x = line.x
            continue
        if group:
            yield group
        group, text_x = [line], line.x
    if group:
        yield group


def starts_new(group: list[Line], line: Line, text_x: float) -> bool:
    last, first = group[-1], group[0]
    gap = line.y0 - last.y1
    if gap > line.size * 0.45 or gap < -line.size * 3:
        return True
    whole = last.ends_early or bool(SENTENCE_END.search(last.text.strip())) or last.text.rstrip().endswith(":")
    if MARKER.match(line.text):
        # "...separated by twelve / (12) months": a number that wrapped onto a new line. A list starts at its first.
        inside = (not MARKER.match(first.text) and not re.match(r"\W*(1|a|i)\b|\W+\s|o\s", line.text, re.I)
                  and not SENTENCE_END.search(last.text.strip()) and not last.text.rstrip().endswith(":"))
        if not inside:
            return True
    if (line.bold != last.bold or line.color != last.color or abs(line.size - last.size) > 0.6) and (
            whole or abs(line.size - last.size) > 0.6):
        return True
    if gap > line.size * 0.2 and whole:
        return True
    if MARKER.match(first.text):
        return line.x < first.x - 2 or (len(group) > 1 and line.x > text_x + 8 and whole)
    if len(group) == 1:
        return line.x > first.x + 4 or (line.x < first.x - 4 and whole)
    return abs(line.x - text_x) > 4


def read_docx(file_path: str) -> list[Block]:
    doc = DocxReader(file_path)
    outline = Outline()
    for part in doc.iter_inner_content():
        if isinstance(part, DocxTable):
            rows = []
            for row in part.rows:
                cells, seen = [], set()
                for cell in row.cells:  # a merged cell comes back once per column it covers
                    if id(cell._tc) not in seen:
                        seen.add(id(cell._tc))
                        cells.append(clean(cell.text))
                rows.append(cells)
            for text, lead, label in docx_rows(rows):
                outline.add(Block(text, lead=lead, label=label))
            outline.lists, outline.before = [], None
        elif isinstance(part, DocxParagraph) and clean(part.text):
            read_docx_paragraph(outline, part)
    outline.keep_bare()
    return outline.blocks


def read_docx_paragraph(outline: Outline, part: DocxParagraph) -> None:
    text, style = clean(part.text), part.style.name if part.style else ""
    level = re.match(r"Heading (\d)", style)
    runs = [r for r in part.runs if r.text.strip()]
    if level or style == "Title":
        outline.heading((int(level.group(1)) if level else 0,), text, None)
        return
    if (runs and all(r.bold for r in runs) and len(text.split()) <= HEADING_WORDS and not SENTENCE_END.search(text)):
        outline.heading((10, text.endswith(":")), text, None)
        return
    numbering = part._p.pPr.numPr if part._p.pPr is not None else None
    if numbering is not None or style.startswith("List") or MARKER.match(text):
        nested = re.search(r"(\d)$", style)
        depth = numbering.ilvl.val if numbering is not None and numbering.ilvl is not None else int(nested.group(1)) - 1 if nested else 0
        outline.item(20.0 * (depth + 1), text, None)
    else:
        outline.paragraph(0.0, text, None)


def docx_rows(rows: list[list[str]]):
    """The first row holds the column names, as Word's own table styles draw it."""
    if len(rows) < 2 or max(map(len, rows)) < 2:
        yield from ((" | ".join(filter(None, row)), None, None) for row in rows)
        return
    head, group, used = rows[0], None, True
    for row in rows[1:]:
        if sum(map(bool, row)) == 1:  # a name over the rows below it
            if not used:
                yield group, None, None
            group, used = " ".join(filter(None, row)), False
            continue
        yield render_row(head, row, [group] if group else [])
        used = True
    if not used:
        yield group, None, None
