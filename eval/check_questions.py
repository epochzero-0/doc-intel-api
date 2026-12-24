"""Check the question sets against the PDFs, and freeze them.

    python eval/check_questions.py            every row checked; a part-written set passes and lists what's missing
    python eval/check_questions.py --freeze   also needs the full set, every row "checked": true; writes FROZEN.sha256
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
PDFS = ROOT / "data" / "pdfs"
FILES = ("questions.jsonl", "other.jsonl")

POLICIES = {"singtel", "directasia", "etiqa", "fwd", "amex", "hsbc", "sc"}
PER_SPLIT = {"exclusion": 8, "condition": 8, "table": 7, "two-place": 7, "refuse": 10}
OTHER_COUNT = 15
MAX_QUOTE_WORDS = 14
FIELDS = {"id", "split", "doc", "type", "question", "must_state", "must_not_state", "gold", "refuse", "source"}

QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00ad": None, "\u200b": None})


def normalise(text):
    """Case, whitespace, ligatures and curly quotes don't count as differences."""
    return " ".join(unicodedata.normalize("NFKC", text).translate(QUOTES).split()).lower()


def contains(text, term):
    """True if term is in text as whole words: "$500" isn't found in "$5,000" or "$500,000"."""
    pattern = r"(?<![\w])(?<!\d[,.])" + re.escape(normalise(term)) + r"(?!\w)(?![,.]\d)"
    return re.search(pattern, normalise(text)) is not None


@lru_cache(maxsize=None)
def pages(doc):
    with fitz.open(PDFS / f"{doc}.pdf") as pdf:
        return [page.get_text() for page in pdf]


def load(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_row(row, docs, splits, pages_of=pages):
    missing = FIELDS - row.keys()
    if missing:
        return [f"missing {', '.join(sorted(missing))}"]
    errors = []
    if row["doc"] not in docs:
        errors.append(f"unknown doc {row['doc']}")
        return errors
    if row["split"] not in splits:
        errors.append(f"unknown split {row['split']}")
    if row["type"] not in PER_SPLIT:
        errors.append(f"unknown type {row['type']}")
    if row["refuse"] != (row["type"] == "refuse"):
        errors.append("type and refuse disagree")
    if row["refuse"]:
        if row["gold"] or row["must_state"]:
            errors.append("a refuse row has no gold and no must_state")
        return errors
    if not row["gold"] or not row["must_state"]:
        errors.append("an answerable row needs gold and must_state")
    if row["type"] == "two-place" and len(row["gold"]) < 2:
        errors.append("a two-place row needs two gold entries")
    text = pages_of(row["doc"])
    # A gold entry's "or" lists other places that say the same thing: finding any one of them is enough.
    for gold in [g for entry in row["gold"] for g in (entry, *entry.get("or", []))]:
        if not gold["terms"]:
            errors.append(f"p. {gold['page']}: no terms")
        if not 1 <= gold["page"] <= len(text):
            errors.append(f"p. {gold['page']}: the document has {len(text)} pages")
            continue
        for term in gold["terms"]:
            if len(term.split()) > MAX_QUOTE_WORDS:
                errors.append(f"p. {gold['page']}: term over {MAX_QUOTE_WORDS} words: {term!r}")
            if not contains(text[gold["page"] - 1], term):
                errors.append(f"p. {gold['page']}: not on the page: {term!r}")
    return errors


def duplicates(rows):
    errors = []
    for name, key in (("id", lambda r: r.get("id")),
                      ("question", lambda r: re.sub(r"\W+", " ", normalise(r.get("question", ""))).strip())):
        errors += [f"{name} appears {n} times: {value}" for value, n in Counter(map(key, rows)).items() if n > 1]
    return errors


def count_errors(questions, other):
    """(too many, still missing) against the table of types and splits."""
    over, short = [], []
    counts = Counter((r.get("split"), r.get("type")) for r in questions)
    wanted = [(f"{split} {kind}", counts[split, kind], n)
              for split in ("dev", "test") for kind, n in PER_SPLIT.items()]
    for name, have, want in wanted + [("tax guide", len(other), OTHER_COUNT)]:
        if have > want:
            over.append(f"{name}: {have}, wanted {want}")
        elif have < want:
            short.append(f"{name}: {want - have} to write")
    return over, short


def digest(paths):
    """One hash per file, over LF line endings, so a Windows checkout gives the same one."""
    return "".join(f"{hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()}  {p.name}\n" for p in paths)


def main(argv=None, folder=EVAL):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args(argv)

    questions, other = (load(folder / name) for name in FILES)
    errors = duplicates(questions + other)
    for rows, docs, splits in ((questions, POLICIES, {"dev", "test"}), (other, {"p463"}, {"other"})):
        for row in rows:
            errors += [f"{row.get('id')}: {e}" for e in check_row(row, docs, splits)]
    over, short = count_errors(questions, other)
    errors += over

    frozen = folder / "FROZEN.sha256"
    if frozen.exists() and not args.freeze and frozen.read_text(encoding="utf-8") != digest([folder / f for f in FILES]):
        errors.append("the questions changed after they were frozen")

    for split in ("dev", "test"):
        counts = Counter(r.get("type") for r in questions if r.get("split") == split)
        print(f"{split}: " + ", ".join(f"{kind} {counts[kind]}/{n}" for kind, n in PER_SPLIT.items()))
    print(f"tax guide: {len(other)}/{OTHER_COUNT}")
    if short:
        print("still missing: " + "; ".join(short))
    for error in errors:
        print("ERROR " + error)
    if errors:
        return 1

    if args.freeze:
        unchecked = [r["id"] for r in questions + other if r.get("checked") is not True]
        if short or unchecked:
            print(f"not frozen: {len(unchecked)} rows not checked" + (", set incomplete" if short else ""))
            return 1
        frozen.write_bytes(digest([folder / f for f in FILES]).encode())
        print(f"wrote {frozen.name}")
    print(f"ok: {len(questions) + len(other)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
