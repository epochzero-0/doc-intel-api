"""The lines on a PDF page: read, put in reading order, and rid of repeated page headers and footers."""
import re
from dataclasses import dataclass

import fitz

# No images: a page's background picture can be larger than the rest of the file.
FLAGS = fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP
MARKER_ONLY = re.compile(r"^(?:[^\w\s]|o|[\ue000-\uf8ff]|\(?(?:\d{1,3}|[A-Za-z]|[ivxIVX]{1,5})[.)]|\d{1,2}(?:\.\d{1,2})+\.?)$")
EDGE = 0.12  # the share of the page, top and bottom, where headers and footers sit


@dataclass(eq=False)
class Line:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    bold: bool  # every letter of it
    color: int
    one_color: bool
    bold_start: bool = False  # it opens in bold and goes on without
    x: float = 0.0  # x0 as if its column were the page's first
    ends_early: bool = True  # it stops well short of its column's right edge

    @property
    def mid(self) -> float:
        return (self.y0 + self.y1) / 2


def clean(text: str) -> str:
    return " ".join(text.replace("\u00ad", "").replace("\u200b", "").replace("\x00", "").split())


def page_lines(page) -> list[Line]:
    pieces = []
    for block in page.get_text("dict", flags=FLAGS)["blocks"]:
        for raw in block.get("lines", ()):
            spans = [s for s in raw["spans"] if s["text"].strip()]
            if not spans:
                continue
            text = "".join(s["text"] for s in raw["spans"]).rstrip()
            main = max(spans, key=lambda s: len(s["text"]))
            lettered = [s for s in spans if re.search(r"\w", s["text"])] or spans
            x0, y0, x1, y1 = raw["bbox"]
            pieces.append(Line(
                text.strip(), max(x0, min(s["bbox"][0] for s in spans)), y0, min(x1, max(s["bbox"][2] for s in spans)), y1,
                round(main["size"] * 2) / 2, all(is_bold(s) for s in lettered), tone(main["color"]),
                len({tone(s["color"]) for s in lettered}) == 1,
                is_bold(lettered[0]) and not all(is_bold(s) for s in lettered)))
    return joined(pieces)


def tone(color: int) -> int:
    """Every near-black is black: one document often mixes several."""
    return 0 if max(color >> 16, color >> 8 & 255, color & 255) < 72 else color


def is_bold(span: dict) -> bool:
    return bool(span["flags"] & fitz.TEXT_FONT_BOLD) or bool(re.search(r"bold|black|heavy|semibold", span["font"], re.I))


def joined(pieces: list[Line]) -> list[Line]:
    """Pieces of one line put together: a bullet or number with its text, and text split at a small gap."""
    out: list[Line] = []
    for piece in sorted(pieces, key=lambda p: (round(p.mid / 3), p.x0)):
        for last in reversed(out[-6:]):
            level = abs(piece.mid - last.mid) < max(piece.size, last.size) * 0.35
            gap = piece.x0 - last.x1
            marker = bool(MARKER_ONLY.match(last.text))
            if level and -2 <= gap <= (45 if marker else last.size * 0.9):
                if not marker:
                    last.bold, last.one_color = last.bold and piece.bold, last.one_color and piece.one_color and last.color == piece.color
                else:
                    last.bold, last.color, last.one_color, last.size = piece.bold, piece.color, piece.one_color, piece.size
                last.text += " " + piece.text
                last.x1, last.y0, last.y1 = piece.x1, min(last.y0, piece.y0), max(last.y1, piece.y1)
                break
        else:
            out.append(piece)
    return out


def repeated_lines(pages: list[tuple[float, list[Line]]]) -> set[int]:
    """ids of the lines that are page furniture: at the top or bottom of several pages in the same words, whatever the
    page number in them, or a bare page number."""
    seen: dict = {}
    for number, (height, lines) in enumerate(pages):
        for line in lines:
            if line.y1 < height * EDGE or line.y0 > height * (1 - EDGE):
                key = (re.sub(r"\d+", "#", line.text.lower()), round(line.y0 / 8), line.size)
                seen.setdefault(key, []).append((number, line))
    out = set()
    needed = min(3, max(2, len(pages)))
    for (text, slot, size), found in seen.items():
        near = found + seen.get((text, slot - 1, size), []) + seen.get((text, slot + 1, size), [])
        if len({number for number, _ in near}) >= needed or (text.strip("|- ") == "#" and len(pages) > 1):
            out |= {id(line) for _, line in near}
    return out


def reading_order(lines: list[Line], tables: list):
    """Lists of lines, a column at a time, with each table where it stands."""
    if not lines and not tables:
        return
    gutter = find_gutter(lines)
    bands: list = []  # full-width runs, two-column runs and tables, top to bottom
    things = sorted([*lines, *tables], key=lambda t: t.y0)
    for thing in things:
        crosses = gutter is None or not (thing.x1 <= gutter or thing.x0 >= gutter)
        if not isinstance(thing, Line) and crosses:
            bands.append(("table", [thing]))
            continue
        kind = "wide" if crosses or wraps(thing, bands, things) else "columns"
        if not bands or bands[-1][0] != kind:
            bands.append((kind, []))
        bands[-1][1].append(thing)

    edges = {}
    if gutter is not None:
        left = [l.x0 for l in lines if l.x1 <= gutter]
        right = [l.x0 for l in lines if l.x0 >= gutter]
        edges = {"shift": min(right) - min(left)}
    for kind, members in bands:
        if kind == "table":
            yield members[0]
        elif kind == "wide":
            yield column(members, 0)
        else:
            for side, shift in (([t for t in members if t.x1 <= gutter], 0), ([t for t in members if t.x0 >= gutter], edges["shift"])):
                run = []
                for thing in side:
                    if isinstance(thing, Line):
                        run.append(thing)
                        continue
                    if run:
                        yield column(run, shift)
                    yield thing
                    run = []
                if run:
                    yield column(run, shift)


def wraps(thing, bands: list, things: list) -> bool:
    """Whether this short line is the end of the full-width paragraph just above it."""
    if not bands or bands[-1][0] != "wide" or not isinstance(thing, Line):
        return False
    last = bands[-1][1][-1]
    return (abs(thing.x0 - last.x0) < 3 and thing.y0 - last.y1 < thing.size * 0.3
            and (thing.size, thing.bold, thing.color) == (last.size, last.bold, last.color)
            and not any(t is not thing and abs(t.y0 - thing.y0) < thing.size * 0.5 for t in things))


def find_gutter(lines: list[Line]) -> float | None:
    """The x of the white space between two columns of text, or None. A few lines may cross it: titles do."""
    if len(lines) < 8:
        return None
    x0, x1 = min(l.x0 for l in lines), max(l.x1 for l in lines)
    best = None
    for step in range(35, 66):
        x = x0 + (x1 - x0) * step / 100
        left = [l for l in lines if l.x1 <= x - 3]
        right = [l for l in lines if l.x0 >= x + 3]
        crossing = len(lines) - len(left) - len(right)
        if min(len(left), len(right)) < 4 or crossing > len(lines) * 0.35:
            continue
        starts = [l.x0 for l in right]
        aligned = max(sum(abs(a - b) < 3 for b in starts) for a in starts)
        if aligned < min(len(right) * 0.4, 8):
            continue
        # text on both sides at once, as wide as a column
        level = sum(any(abs(l.mid - r.mid) < 40 for r in right) for l in left)
        if level < 3 or max(l.x1 - l.x0 for l in left) < (x - x0) * 0.6:
            continue
        clear = min(min(l.x0 for l in right) - x, x - max(l.x1 for l in left))
        if best is None or (-crossing, clear) > best[0]:
            best = ((-crossing, clear), x)
    return best[1] if best else None


def column(lines: list[Line], shift: float) -> list[Line]:
    """Top to bottom, a name printed beside its text first and whole."""
    right_edge = max(l.x1 for l in lines)
    runs: list[list[Line]] = []
    for line in sorted(lines, key=lambda l: (l.y0, l.x0)):
        line.x = line.x0 - shift
        line.ends_early = line.x1 < right_edge - max(40.0, (right_edge - line.x0) * 0.15)
        for run in runs:
            last = run[-1]
            if abs(last.x0 - line.x0) < 60 and 0 <= line.y0 - last.y0 < line.size * 2.2 and overlaps(last, line):
                run.append(line)
                break
        else:
            runs.append([line])
    runs.sort(key=lambda run: (round(run[0].y0 / 4), run[0].x0))
    return [line for run in runs for line in run]


def overlaps(a: Line, b: Line) -> bool:
    return min(a.x1, b.x1) - max(a.x0, b.x0) > 0
