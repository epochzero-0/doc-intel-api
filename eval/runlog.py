"""What run.py, judge.py, sample.py, score.py and report.py share: the log files, the eval database, citations."""
import difflib
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import make_url

from check_questions import normalise

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
EVAL_DATABASE_URL = "postgresql://eval:eval@localhost:55433/eval"
TRIAL = "trial-"  # logs with this prefix never reach a results table; their cost still counts
MAX_QUOTE_WORDS = 14


def database_url() -> str:
    """The local eval database. EVAL_DATABASE_URL can name another one on localhost; the tests use it."""
    url = os.environ.get("EVAL_DATABASE_URL", EVAL_DATABASE_URL)
    parsed = make_url(url)
    if parsed.host != "localhost" or parsed.query:  # ?host= in the query would override the host
        raise SystemExit("REFUSED: scoring only runs against a database on localhost")
    return url


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:12]


def file_sha(path: Path) -> str:
    return sha(path.read_text(encoding="utf-8"))  # text mode, so CRLF and LF give the same one


class Log:
    """A header, then one row per line. The whole file is replaced on every change, so a kill can't leave half a row."""

    def __init__(self, path: Path, header: dict, rows: list[dict] = ()):
        self.path, self.header, self.rows = path, header, list(rows)

    @classmethod
    def read(cls, path: Path) -> "Log":
        header, *rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        return cls(path, header, rows)

    @classmethod
    def start(cls, path: Path, header: dict, same: tuple[str, ...]) -> "Log":
        """A new log, or the unfinished one at path if every field named in `same` still matches."""
        if not path.exists():
            return cls(path, {**header, "started": now(), "finished": None})
        old = cls.read(path)
        if old.header["finished"]:
            raise SystemExit(f"REFUSED: {path.name} is a finished run. Pick another name.")
        changed = [k for k in same if old.header.get(k) != header.get(k)]
        if changed:
            raise SystemExit(f"REFUSED: {path.name} was started with a different {', '.join(changed)}. Pick another name.")
        return old

    def of(self, kind: str) -> list[dict]:
        return [r for r in self.rows if r["kind"] == kind]

    def done(self, kind: str) -> set[str]:
        return {r["id"] for r in self.of(kind)}

    def add(self, row: dict) -> None:
        self.rows.append(row)
        self.save()

    def finish(self) -> None:
        self.header["finished"] = now()
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(exist_ok=True)
        part = self.path.with_suffix(".part")
        lines = (json.dumps(r, ensure_ascii=False) + "\n" for r in (self.header, *self.rows))
        part.write_text("".join(lines), encoding="utf-8", newline="\n")
        os.replace(part, self.path)

    def cost(self) -> float:
        return sum(r.get("cost_usd", 0) for r in self.rows)


def cited(answer: str) -> list[int]:
    """The passage numbers an answer cites, in order: [1], [1, 2], [1][3] and [2-4]."""
    found = []
    for group in re.findall(r"\[(\d+(?:\s*[,;–-]\s*\d+)*)\]", answer):
        for part in re.split(r"[,;]", group):
            ends = [int(n) for n in re.split(r"[–-]", part)]
            found += range(ends[0], ends[-1] + 1) if ends[-1] - ends[0] < 20 else ends
    return list(dict.fromkeys(found))


def copied_words(written: str, passages: list[str]) -> int:
    """The longest run of words `written` has in common with a passage."""
    words = normalise(written).split()
    longest = 0
    for passage in passages:
        other = normalise(passage).split()
        match = difflib.SequenceMatcher(None, words, other, autojunk=False).find_longest_match()
        longest = max(longest, match.size)
    return longest


def cited_passages(row: dict, engine=None) -> list[tuple[int, str]]:
    """(number, text) for each passage the answer cites, from the eval database. A number with no passage is left out."""
    wanted = [(n, row["passages"][n - 1]) for n in cited(row["answer"]) if 1 <= n <= len(row["passages"])]
    if not wanted:
        return []
    own = engine is None
    engine = engine or create_engine(database_url())
    query = text("SELECT id, content FROM chunks WHERE id IN :ids").bindparams(bindparam("ids", expanding=True))
    try:
        with engine.connect() as conn:
            texts = dict(conn.execute(query, {"ids": [p["id"] for _, p in wanted]}).all())
    finally:
        if own:
            engine.dispose()
    for _, p in wanted:
        if p["id"] not in texts or sha(texts[p["id"]]) != p["sha"]:
            raise SystemExit(f"STOPPED: passage {p['id']} in the eval database isn't the one {row['id']} was answered from")
    return [(n, texts[p["id"]]) for n, p in wanted]
