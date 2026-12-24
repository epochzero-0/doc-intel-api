"""Download the documents in data/corpus.csv into data/pdfs/ and check each one's hash.

The PDFs belong to their publishers, so they are never committed.

    python scripts/fetch_corpus.py           download what's missing, check everything
    python scripts/fetch_corpus.py --check   check only, no download
"""
import argparse
import csv
import hashlib
import sys
import urllib.request
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "data" / "corpus.csv"
PDFS = ROOT / "data" / "pdfs"
# Some of the sites refuse Python's default user agent.
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def problem_with(data: bytes, row: dict) -> str | None:
    if not data.startswith(b"%PDF"):
        return f"not a PDF ({len(data)} bytes): probably an error page, run this again"
    digest = hashlib.sha256(data).hexdigest()
    if digest != row["sha256"]:
        return f"hash is {digest[:16]}, expected {row['sha256'][:16]}: the publisher may have replaced the file"
    with fitz.open(stream=data, filetype="pdf") as doc:
        if len(doc) != int(row["pages"]):
            return f"{len(doc)} pages, expected {row['pages']}"
    return None


def fetch(row: dict, check_only: bool) -> str | None:
    """Returns what went wrong, or None. A file that fails the check is never written."""
    path = PDFS / f"{row['id']}.pdf"
    if path.exists():
        return problem_with(path.read_bytes(), row)
    if check_only:
        return "not downloaded"
    problem = None
    for _ in range(3):  # FWD's site sometimes answers with a short error page instead of the file
        try:
            request = urllib.request.Request(row["url"], headers=HEADERS)
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read()
        except OSError as e:
            problem = f"download failed: {e}"
            continue
        problem = problem_with(data, row)
        if problem is None:
            path.write_bytes(data)
            return None
    return problem


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="check what's there, download nothing")
    args = parser.parse_args()

    PDFS.mkdir(parents=True, exist_ok=True)
    with CORPUS.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    failed = 0
    for row in rows:
        problem = fetch(row, args.check)
        failed += problem is not None
        print(f"{row['id']:<11} {row['pages']:>3} pages  {problem or 'ok'}")
    print(f"{len(rows) - failed} of {len(rows)} ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
