"""Tables on a PDF page, each row written out with its column names.

ruled_tables() uses the lines drawn round the cells. aligned_tables() is for a table whose lines are part of a picture,
or that has none: three or more columns of short text that line up from row to row.
"""
import re
from itertools import combinations
from dataclasses import dataclass, field

from app.processing.layout import Line, clean


@dataclass
class Cell:
    x0: float
    y0: float
    x1: float
    y1: float
    lines: list[Line] = field(default_factory=list)
    filled: bool = False

    @property
    def text(self) -> str:
        return clean(" ".join(l.text for l in self.lines))

    @property
    def bold(self) -> bool:
        return bool(self.lines) and all(l.bold for l in self.lines)


@dataclass
class Table:
    x0: float
    y0: float
    x1: float
    y1: float
    head: list[str]  # "" for a column with no name
    rows: list[tuple[list[str], list[str]]]  # (the headings above it inside the table, its cells)
    lines: list[Line]
    title: str | None = None
    columns: list[Cell] = field(default_factory=list)  # the cells the names are in


def ruled_tables(page, lines: list[Line], before: Table | None = None) -> list[Table]:
    """before is the last table of the page above: one that goes on here without its names keeps them."""
    box, fills = drawn_grid(page)
    if box is None:
        return []
    out = []
    parts: list[list[Cell]] = []
    for found in sorted(page.find_tables(clip=box).tables, key=lambda t: (t.bbox[1], t.bbox[0])):
        cells = [Cell(*c) for c in dict.fromkeys(c for c in found.cells if c)]
        if cells and parts and (gap := gap_row(parts[-1], cells, lines)):
            parts[-1] += [gap, *cells]
        elif cells:
            parts.append(cells)
    for cells in parts:
        same = (before and not out and min(c.y0 for c in cells) < page.rect.height * 0.25
                and abs(before.x0 - min(c.x0 for c in cells)) < 6 and abs(before.x1 - max(c.x1 for c in cells)) < 6)
        table = read_cells(cells, lines, fills, before.columns if same else [])
        if table:
            out.append(table)
    return out


def gap_row(above: list[Cell], below: list[Cell], lines: list[Line]) -> Cell | None:
    """The full-width row between two parts of one table, which has no lines of its own to be found by."""
    x0, x1, top, bottom = min(c.x0 for c in above), max(c.x1 for c in above), max(c.y1 for c in above), min(c.y0 for c in below)
    if abs(x0 - min(c.x0 for c in below)) > 4 or abs(x1 - max(c.x1 for c in below)) > 4 or not -2 < bottom - top < 24:
        return None
    between = [l for l in lines if top < l.mid < bottom and l.x1 > x0 and l.x0 < x1]
    if len(between) > 1:
        return None
    return Cell(x0, top, x1, max(bottom, top + 0.1))


def drawn_grid(page) -> tuple:
    """(the area holding crossing lines, the filled shapes). find_tables() takes most of a second on a page of text, so
    it only gets pages, and parts of them, that could hold a table."""
    across, down, fills = [], [], []
    for d in page.get_cdrawings():
        fill = d.get("fill")
        for item in d["items"]:
            if item[0] == "l":
                (ax, ay), (bx, by) = item[1], item[2]
                x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
            elif item[0] == "re":
                x0, y0, x1, y1 = item[1]
                x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
            else:
                continue
            wide, tall = x1 - x0, y1 - y0
            if wide > 3 and tall > 3:
                if wide > page.rect.width * 0.95 and tall > page.rect.height * 0.5:
                    continue
                if fill and min(fill) < 0.97 and d.get("fill_opacity", 1):
                    fills.append((x0, y0, x1, y1))
                across += [(x0, x1, y0), (x0, x1, y1)]
                down += [(y0, y1, x0), (y0, y1, x1)]
            elif wide > 10:
                across.append((x0, x1, y0))
            elif tall > 5:
                down.append((y0, y1, x0))
    crossed = [(a, d) for a in across for d in down
               if a[0] - 3 <= d[2] <= a[1] + 3 and d[0] - 3 <= a[2] <= d[1] + 3] if len(across) * len(down) < 4_000_000 else []
    if len({round(d[2] / 4) for _, d in crossed}) < 2 or len({round(a[2] / 4) for a, _ in crossed}) < 3:
        return None, fills
    x0 = min(min(a[0], d[2]) for a, d in crossed)
    x1 = max(max(a[1], d[2]) for a, d in crossed)
    y0 = min(min(d[0], a[2]) for a, d in crossed)
    y1 = max(max(d[1], a[2]) for a, d in crossed)
    return (x0 - 3, y0 - 3, x1 + 3, y1 + 3), fills


def read_cells(cells: list[Cell], lines: list[Line], fills: list[tuple], names: list[Cell]) -> Table | None:
    used = []
    for line in lines:
        x, y = (line.x0 + min(line.x1, line.x0 + 20)) / 2, line.mid
        inside = [c for c in cells if c.x0 <= x <= c.x1 and c.y0 <= y <= c.y1]
        cell = min(inside, key=lambda c: (c.x1 - c.x0) * (c.y1 - c.y0), default=None)
        if cell:
            cell.lines.append(line)
            used.append(line)
    cells = [c for c in cells if c.lines or c.x1 - c.x0 > 12]
    for c in cells:
        x, y = (c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2
        c.filled = any(f[0] <= x <= f[2] and f[1] <= y <= f[3] for f in fills)

    left, right = min((c.x0 for c in cells), default=0), max((c.x1 for c in cells), default=0)
    bands = []  # one per row: the cells that cover it, left to right
    for y in sorted({round(c.y0) for c in cells}):
        starting = [c for c in cells if abs(c.y0 - y) <= 1 and c.lines]
        if starting:
            middle = min(c.y0 + min(c.y1 - c.y0, 8) / 2 for c in starting)
            bands.append(sorted((c for c in cells if c.y0 <= middle <= c.y1), key=lambda c: c.x0))
    if len(bands) < 2 or max(sum(bool(c.lines) for c in b) for b in bands) < 2:
        return None

    table = Table(left, min(c.y0 for c in cells), right, max(c.y1 for c in cells), [], [], used)
    title = band = part = None
    columns: list[Cell] = names if names and not is_head(bands[0], bands[1], []) else []
    carried = None
    seen: list[Cell] = []
    for i, row in enumerate(bands):
        new = [c for c in row if c.lines and c not in seen]
        seen += new
        if not columns and len(new) == 1 and row[0] is not new[0] and (new[0].bold or new[0].filled) and not table.rows:
            columns = row  # only the second column has a name
            continue
        if columns and new and new[-1] is row[-1] and row[-1].x0 < name_edge(columns) and covers(row[-1], columns) > 1 and row[-1].x1 - row[-1].x0 <= (right - left) * 0.9:
            part, carried = new[-1].text, row[0]  # a name printed across the columns heads the rows below
            continue
        if len(new) == 1:
            cell = new[0]
            if cell.x1 - cell.x0 > (right - left) * 0.9:
                if not columns and not table.rows:
                    title = cell.text if title is None else f"{title} {cell.text}"
                else:
                    band, part = cell.text, None
                continue
            alone = sum(bool(c.lines) for c in row) == 1
            if (alone or cell is not row[-1]) and (cell is row[0] or cell.bold or cell.filled):
                keep_unused(table, part, columns)  # a name with nothing beside it heads the rows below
                part, carried = cell.text, row[0]
                continue
        if part and row[0] is not carried and row[0] in new:
            part = None
        after = bands[i + 1] if i + 1 < len(bands) else None
        if columns and not table.rows and len(new) > 1 and all(c.bold for c in new) and is_head(row, after, []):
            columns = row  # a second line of names, under one that spanned them
            continue
        if is_head(row, after, columns):
            if columns and row[0].text and row[0].text != columns[0].text:
                band, part = row[0].text, None
            columns = row
            continue
        above = [t for t in (band, part) if t]
        for texts in split_row(row):
            table.rows.append((above + texts[0], under(columns, row, texts[1])))
    keep_unused(table, part, columns)
    table.head, table.title = [c.text for c in columns], title
    table.columns = columns
    return table if table.rows else None


def keep_unused(table: Table, part: str | None, columns: list[Cell]) -> None:
    """A name that turned out to have no rows under it is a row of its own."""
    if part and not any(part in above for above, _ in table.rows):
        table.rows.append(([], [part] + [""] * (max(len(columns), 2) - 1)))


def covers(cell: Cell, columns: list[Cell]) -> int:
    return sum(cell.x0 < (c.x0 + c.x1) / 2 < cell.x1 for c in columns)


def name_edge(columns: list[Cell]) -> float:
    """Where the first column that holds values starts."""
    return next((c.x0 for c in columns[1:] if c.lines), columns[-1].x0)


def is_head(row: list[Cell], after: list[Cell] | None, columns: list[Cell]) -> bool:
    named = [c for c in row if c.lines]
    if len(named) < max(2, len(row) - 1) or after is None:
        return False
    if columns:  # the same names again further down
        return [c.text for c in named[1:]] == [c.text for c in columns if c.lines][-len(named) + 1:]
    if any(len(c.text) > 90 for c in named):
        return False
    below = [c for c in after if c.lines]
    if all(c.bold for c in named):
        return not all(c.bold for c in below) or len(below) < 2 or all(c.filled for c in named)
    return all(c.filled for c in named) and not all(c.filled for c in below)


def under(columns: list[Cell], row: list[Cell], texts: list[str]) -> list[str]:
    """texts put under the column names, one for each."""
    if not columns:
        return texts
    out = [""] * len(columns)
    for cell, text in zip(row, texts):
        middle = (cell.x0 + cell.x1) / 2
        i = next((i for i, c in enumerate(columns) if c.x0 - 1 <= middle <= c.x1 + 1), None)
        if i is None:
            i = min(range(len(columns)), key=lambda i: abs((columns[i].x0 + columns[i].x1) / 2 - middle))
        out[i] = f"{out[i]} {text}".strip()
    return out


def split_row(row: list[Cell]):
    """(headings, cells) for each row really in this one: some tables put several in a cell, one per line."""
    whole = [([], [c.text for c in row])]
    filled = [c for c in row if c.lines]
    if len(filled) < 2:
        return whole
    values = []  # the last cells of the row, while every line in them is a figure
    for cell in reversed(filled[1:]):
        if len(cell.lines) < 2 or not all(re.search(r"\d", l.text) for l in cell.lines):
            break
        values.insert(0, cell)
    if not values or len(values) == len(filled):
        return whole
    names = filled[len(filled) - len(values) - 1]
    # a line that starts in small letters goes on from the one above: one name over several lines
    if len(names.lines) < 2 or any(re.match(r"[a-z][a-z ]", n.text) for n in names.lines):
        return whole
    at = {}  # each value line must sit level with a line of the names
    for cell in values:
        for line in cell.lines:
            name = next((n for n in names.lines if abs(n.mid - line.mid) < 3), None)
            if name is None:
                return whole
            at.setdefault(id(name), {})[id(cell)] = line.text
    out, heading = [], None
    for name in names.lines:
        got = at.get(id(name))
        if got:
            out.append(([heading] if heading else [],
                        [clean(name.text) if c is names else got.get(id(c), "") if c in values else c.text for c in row]))
        if heading is None:
            heading = clean(name.text)
    return out if len(out) > 1 else whole


def aligned_tables(lines: list[Line]) -> list[Table]:
    """Each starts at its column names: three or more side by side, in bold or a colour of their own."""
    count: dict = {}
    for line in lines:
        count[(line.bold, line.color)] = count.get((line.bold, line.color), 0) + len(line.text)
    usual = max(count, key=count.get, default=None)
    out, used = [], set()
    for style in count:
        if style == usual:
            continue
        bands: list[list[Line]] = []
        for line in sorted((l for l in lines if (l.bold, l.color) == style and len(l.text) <= 60), key=lambda l: l.y0):
            if bands and line.y0 - max(l.y1 for l in bands[-1]) < line.size * 0.6:
                bands[-1].append(line)
            else:
                bands.append([line])
        for band in bands:
            table = read_aligned(band, [l for l in lines if id(l) not in used])
            if table:
                out.append(table)
                used |= {id(l) for l in table.lines}
    return out


def head_columns(band: list[Line]) -> tuple[list[list[Line]], list[Line]]:
    """(the lines of each column's name, left to right; the names that span several columns)."""
    columns: list[list[Line]] = []
    lines, over = [], []
    for line in band:
        below = [middle(o) for o in band if o.y0 >= line.y1 - 1]
        wraps = any(0 <= o.y0 - line.y1 + 1 < line.size * 0.5 and o.x0 < line.x1 and o.x1 > line.x0 for o in band)
        spans = not wraps and any(x < line.x0 for x in below) and any(x > line.x1 for x in below)
        (over if spans else lines).append(line)
    for line in sorted(lines, key=lambda l: l.x0):
        if columns and line.x0 < max(l.x1 for l in columns[-1]):
            columns[-1].append(line)
        else:
            columns.append([line])
    return columns, over


def read_aligned(band: list[Line], lines: list[Line]) -> Table | None:
    columns, over = head_columns(band)
    if len(columns) < 3:
        return None
    x0 = [min(l.x0 for l in c) for c in columns]
    x1 = [max(l.x1 for l in c) for c in columns]
    edges = [(a + b) / 2 for a, b in zip(x1, x0[1:])]
    if any(b - a < 3 for a, b in zip(x1, x0[1:])):
        return None
    left, right = x0[0], x1[-1]
    under_head = [l for l in lines if l.mid > max(o.y1 for o in band)]
    for line in sorted(under_head, key=lambda l: l.y0):  # the outer columns are as wide as what's in them
        if line.x0 < left < line.x1 < edges[0]:
            left = line.x0
        if line.x1 > right > line.x0 > edges[-1]:
            right = line.x1
    middles = [(a + b) / 2 for a, b in zip(x0, x1)]

    bottom = max(l.y1 for l in band)
    cells: list[list[list[Line]]] = [[] for _ in columns]  # for each column, its cells, each a run of lines
    for line in sorted((l for l in under_head if l.x1 > left and l.x0 < right), key=lambda l: l.y0):
        spans = sum(line.x0 < m < line.x1 for m in middles)
        if spans > 1 or line.y0 - bottom > 45:
            break
        bottom = max(bottom, line.y1)
        i = sum(e < (line.x0 + line.x1) / 2 for e in edges)
        if cells[i] and line.y0 - cells[i][-1][-1].y1 < line.size * 0.5:
            cells[i][-1].append(line)
        else:
            cells[i].append([line])

    table = Table(0, min(l.y0 for l in band), 0, 0, [joined_text(sorted(c, key=lambda l: l.y0)) for c in columns], [], list(band))
    most = max(map(len, cells[1:]))
    values = [(center(c), i, c) for i, column in enumerate(cells) if i for c in column if not (len(column) == 1 and most > 2)]
    merged = [(i, column[0]) for i, column in enumerate(cells) if i and len(column) == 1 and most > 2]
    rows: list[list] = []
    for y, i, cell in sorted(values, key=lambda v: v[0]):
        if rows and y - rows[-1][0][0] < 6 and i not in [r[1] for r in rows[-1]]:
            rows[-1].append((y, i, cell))
        else:
            rows.append([(y, i, cell)])
    widest = max(map(len, rows), default=0)
    if not widest and not merged:
        return name_only(table, cells[0], over)
    if widest < 2 and not (merged and len(rows) > 1):
        return None

    names, group, bold = one_each(cells[0], [row[0][0] for row in rows]), None, None
    for row in rows:
        y = row[0][0]
        name = [n for n in names if n[0].y0 - 3 <= y <= n[-1].y1 + 3][:1]
        if not name:  # one value beside two names
            name = [n for n in names if abs(center(n) - y) < n[0].size * 2.2][:2]
        for before in [n for n in names if name and n[0].y0 < name[0][0].y0]:
            group = (before[0].x0, joined_text(before))
            names.remove(before)
            table.lines += before
            bold = None
        for n in name:
            names.remove(n)
            table.lines += n
        if group and name and name[0][0].x0 <= group[0] + 3:
            group = None
        above = [group[1]] if group else []
        if name and name[0][0].bold:
            bold = name[0]
        elif bold and name and abs(name[0][0].x0 - bold[0].x0) < 3:
            above.append(joined_text(bold))  # a plain name under a bold one is a part of it
        texts = [" and ".join(map(joined_text, name))] + [""] * (len(columns) - 1)
        for _, i, cell in row:
            texts[i] = joined_text(cell)
            table.lines += cell
        table.rows.append((above, texts))
    for i, cell in merged:  # beside several rows, and which ones can't be told from the text
        table.rows.append(([], ["" if j != i else joined_text(cell) for j in range(len(columns))]))
        table.lines += cell
    return framed(table, over)


def one_each(names: list[list[Line]], values: list[float]) -> list[list[Line]]:
    """A run of name lines beside several values, cut so that each value has its own."""
    out = []
    for name in names:
        beside = sorted(y for y in values if name[0].y0 - 3 <= y <= name[-1].y1 + 3)
        if len(beside) < 2 or len(beside) > len(name) or len(name) > 12:
            out.append(name)
            continue
        cuts = [[name[i:j] for i, j in zip((0, *cut), (*cut, len(name)))]
                for cut in combinations(range(1, len(name)), len(beside) - 1)]
        out += min(cuts, key=lambda parts: sum(abs(center(part) - y) for part, y in zip(parts, beside)))
    return out


def name_only(table: Table, names: list[list[Line]], over: list[Line]) -> Table | None:
    """A table whose other columns hold pictures, such as ticks. Their names are kept, and so is the fact that what's
    under them can't be read."""
    names = [n for n in names if n[0].bold == names[0][0].bold and n[0].size == names[0][0].size]
    if len(names) < 2:
        return None
    for name in names:
        table.rows.append(([], [joined_text(name)] + [""] * (len(table.head) - 1)))
        table.lines += name
    over_text = joined_text(over)
    table.title = f"{over_text + ': ' if over else ''}{table.head[0]} (marks not readable under: {', '.join(table.head[1:])})"
    return framed(table, [])


def framed(table: Table, over: list[Line]) -> Table:
    if over:
        table.title = joined_text(over)
    table.x0, table.x1 = min(l.x0 for l in table.lines), max(l.x1 for l in table.lines)
    table.y1 = max(l.y1 for l in table.lines)
    return table


def middle(line: Line) -> float:
    return (line.x0 + line.x1) / 2


def center(cell: list[Line]) -> float:
    return (cell[0].y0 + cell[-1].y1) / 2


def joined_text(part: list[Line]) -> str:
    return clean(" ".join(l.text for l in part))


def row_blocks(table: Table):
    if len(table.rows) == 1 and len(table.head) > 2 and len(table.rows[0][1][0]) > 60:
        # one row of long cells: a list under each name, with nothing naming the row
        for name, text in zip(table.head, table.rows[0][1]):
            if text:
                yield f"{name}: {text}", table.title, name
        return
    for above, cells in table.rows:
        text, names, label = render_row(table.head, cells, above)
        yield text, ": ".join(filter(None, [table.title, names])) or None, label


def render_row(head: list[str], cells: list[str], above: list[str]) -> tuple[str, str | None, str]:
    """(text, lead, label). Three columns or more: "Dental, Adult: Basic = $500; Plus = $900". Two columns: the names go
    in the lead, because "Adult $500" under "Age | Limit" says it in fewer words."""
    filled = [(h, c) for h, c in zip(head or [""] * len(cells), cells) if c]
    if not filled:
        return "", None, ""
    if len(cells) > 2 and head:
        label = cells[0]
        values = [(h, c) for h, c in filled if c is not cells[0]]
        # a column with no name is more of the row's name, and so is the one after a number with none
        while len(values) > 1 and (not values[0][0] or (not head[0] and len(label) < 7)):
            label = f"{label} {values.pop(0)[1]}".strip()
        title = ", ".join(filter(None, [*above, label]))
        said = "; ".join(f"{h} = {c}" if h else c for h, c in values)
        # the first name says what the other names are: "Months left | 11 | 10 | 9"
        return ": ".join(filter(None, [title, said])), " | ".join(filter(None, head)) if head[0] else None, title
    title = ", ".join([*above, cells[0]]) if cells[0] else ""
    rest = " | ".join(c for c in cells[1:] if c)
    return " ".join(filter(None, [title, rest])), " | ".join(filter(None, head)) or None, title
