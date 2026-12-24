"""Ask a copy of the app every question in a split, and log what it found and answered.

    python eval/run.py --name baseline-dev --split dev --app-dir ../doc-intel-baseline
    python eval/run.py --name trial-now --split dev --ids q001,q005      some questions only: the name starts "trial-"

Writes runs/<name>.jsonl. The first line says what made it; then one row per document loaded and per question asked. A
killed run carries on when the same command is run again, and a finished one is never overwritten. The log holds passage
ids and pages, never passage text. Where an answer copies more than 14 words in a row from a passage, the log says
"[19 words quoted from the document]" instead and the row has "quotes_cut"; the full answer goes to runs/full/, which
isn't tracked.
"""
import argparse
import csv
import hashlib
import importlib.util
import inspect
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import check_questions as cq
import runlog
from code_hash import code_hash
from credit_stop import MESSAGE, CreditStop
from runlog import ROOT, TRIAL, Log

PDFS = cq.PDFS
CORPUS = ROOT / "data" / "corpus.csv"
QUESTIONS = cq.EVAL
TOP = 5
SEARCHING = {"search.py", "fulltext.py", "small_model.py"}  # in app/processing/, but no part of reading a document
SAME = ("commit", "dirty", "split", "code_hash", "questions", "ids")


def git(folder, *args) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, check=True).stdout.strip()


def gold_ranks(gold: list[dict], texts: list[str]) -> list[dict]:
    """For each gold entry, the first passage holding all the terms of the entry or of one of its "or" places."""
    out = []
    for entry in gold:
        places = (entry, *entry.get("or", []))
        rank = next((i for i, passage in enumerate(texts, 1)
                     if any(all(cq.contains(passage, t) for t in place["terms"]) for place in places)), None)
        out.append({"found": rank is not None and rank <= TOP, "rank": rank})
    return out


def import_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


class PdfFolder:
    """Stands in for the app's storage. The app deletes a file it can't read; these stay."""

    @contextmanager
    def local_copy(self, key: str):
        yield str(PDFS / key.rsplit("/", 1)[-1])

    def delete(self, key: str) -> None:
        pass


class AppCopy:
    """One copy of the app, on the eval database."""

    def __init__(self, app_dir: Path, url: str, stop: CreditStop):
        from dotenv import load_dotenv

        # Set before the app is imported: it reads these at import, and a set variable beats .env.
        os.environ["DATABASE_URL"] = url
        os.environ["S3_BUCKET"] = ""
        os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="docintel-eval-")
        os.environ.setdefault("JWT_SECRET_KEY", "local-scoring-only")
        load_dotenv(ROOT / ".env")
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(app_dir))

        from app import main, models
        from app.processing import embedder, search

        if not Path(main.__file__).resolve().is_relative_to(app_dir):
            raise SystemExit(f"STOPPED: imported the wrong copy of the app: {main.__file__}")
        if main.engine.url.host != "localhost":
            raise SystemExit("REFUSED: the app isn't on a localhost database")
        self.main, self.models, self.search, self.embedder = main, models, search, embedder
        main.storage = PdfFolder()

        if (app_dir / "app" / "openai_client.py").exists():
            from app import openai_client
            from app.chat import answer_question

            openai_client.client = stop.wrap(openai_client.client)
            self.openai, self.answer_question = openai_client, answer_question
        else:
            # The baseline calls the OpenAI client directly, so record its calls from outside, at this copy's prices.
            self.openai, self.answer_question = import_file("scoring_openai_client", ROOT / "app" / "openai_client.py"), None
            embedder.client = search.client = self._recording(stop.wrap(embedder.client))

        main.startup_event()  # the app's own table setup
        # A change to searching alone doesn't change the passages, so the documents aren't read in again.
        reading = [p.read_text(encoding="utf-8") for p in sorted((app_dir / "app" / "processing").glob("*.py"))
                   if p.name not in SEARCHING]
        loader = "\0".join(reading) + inspect.getsource(main.process_document_task)
        self.load_key = hashlib.sha256(loader.encode()).hexdigest()[:12]
        with main.SessionLocal() as db:
            email = "eval@example.invalid"
            user = db.query(models.User).filter_by(email=email).first()
            if user is None:
                user = models.User(email=email, password_hash="-")
                db.add(user)
                db.commit()
            self.user_id = user.id

    def _recording(self, client):
        recorded = self.openai._recorded
        return SimpleNamespace(
            embeddings=SimpleNamespace(
                create=lambda **kw: recorded("embed", kw["model"], lambda: client.embeddings.create(**kw))),
            chat=SimpleNamespace(completions=SimpleNamespace(
                create=lambda **kw: recorded("answer", kw["model"], lambda: client.chat.completions.create(**kw)))),
        )

    def loaded(self, doc: str) -> int | None:
        with self.main.SessionLocal() as db:
            row = db.query(self.models.Document).filter_by(storage_key=f"{self.load_key}/{doc}.pdf").first()
            return row.id if row and row.status == "completed" else None

    def load(self, doc: str) -> int:
        """Reads the PDF in through the upload's own background task. Returns how many passages it made."""
        key = f"{self.load_key}/{doc}.pdf"
        Document, Chunk = self.models.Document, self.models.Chunk
        with self.main.SessionLocal() as db:
            for half_loaded in db.query(Document).filter_by(storage_key=key):
                db.delete(half_loaded)
            db.commit()
            row = Document(filename=f"{doc}.pdf", storage_key=key, user_id=self.user_id)
            db.add(row)
            db.commit()
            doc_id = row.id
        self.main.process_document_task(doc_id, key)
        with self.main.SessionLocal() as db:
            if db.get(Document, doc_id).status != "completed":
                raise RuntimeError(f"the app marked {doc}.pdf as failed")
            return db.query(Chunk).filter_by(document_id=doc_id).count()

    def ask(self, question: str, doc_id: int) -> tuple[str, list[dict], int]:
        """(answer, passages in the order the model saw them, ms)."""
        with self.main.SessionLocal() as db:
            start = time.perf_counter()
            if self.answer_question:
                result = self.answer_question(db, question, user_id=self.user_id, doc_id=doc_id)
                ms = round((time.perf_counter() - start) * 1000)
                chunks = result["metadata"]["chunks"]
                rows = {c.id: c for c in db.query(self.models.Chunk).filter(self.models.Chunk.id.in_([c["id"] for c in chunks]))}
                return result["answer"], [
                    {"id": c["id"], "index": c["chunk_index"], "reason": c["reason"], "text": c["content"],
                     "pages": pages_of(rows[c["id"]])} for c in chunks], ms

            vector = self.embedder.get_embedding(question)
            picked = self.search.select_context(db, vector, user_id=self.user_id, doc_id=doc_id)
            chunks = [c for c, _ in picked]
            answer = (self.search.generate_answer(question, chunks) if chunks
                      else "I couldn't find any relevant information in your documents.")
            ms = round((time.perf_counter() - start) * 1000)
            return answer, [{"id": c.id, "index": c.chunk_index, "reason": reason, "text": c.content, "pages": None}
                            for c, reason in picked], ms


def pages_of(chunk) -> list[int] | None:
    start = getattr(chunk, "page_start", None)
    return None if start is None else [start, chunk.page_end or start]


def usage(calls) -> dict:
    return {**{k: sum(getattr(c, k) for c in calls) for k in ("tokens_in", "tokens_cached", "tokens_out")},
            "cost_usd": round(sum(c.cost_usd for c in calls), 8)}


def pick_questions(split: str, ids: list[str] | None) -> list[dict]:
    rows = cq.load(QUESTIONS / ("other.jsonl" if split == "other" else "questions.jsonl"))
    rows = [r for r in rows if r["split"] == split]
    if ids:
        outside = set(ids) - {r["id"] for r in rows}
        if outside:
            raise SystemExit(f"REFUSED: not in the {split} split: {', '.join(sorted(outside))}")
        rows = [r for r in rows if r["id"] in ids]
    return rows


def check_pdfs(docs: list[str]) -> None:
    with CORPUS.open(encoding="utf-8", newline="") as f:
        wanted = {r["id"]: r["sha256"] for r in csv.DictReader(f)}
    for doc in docs:
        path = PDFS / f"{doc}.pdf"
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != wanted[doc]:
            raise SystemExit(f"STOPPED: data/pdfs/{doc}.pdf is missing or changed. Run scripts/fetch_corpus.py.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    parser.add_argument("--split", required=True, choices=("dev", "test", "other"))
    parser.add_argument("--app-dir", type=Path, default=ROOT)
    parser.add_argument("--ids", help="comma-separated question ids")
    args = parser.parse_args(argv)

    url = runlog.database_url()
    ids = sorted(args.ids.split(",")) if args.ids else None
    trial = args.name.startswith(TRIAL)
    if not re.fullmatch(r"[a-z0-9.-]+", args.name) or args.name.startswith("judge-"):
        raise SystemExit("REFUSED: a name is lower-case letters, digits, dots and dashes, and doesn't start with judge-")
    if ids and not trial:
        raise SystemExit(f"REFUSED: a run of some questions is a trial. Start its name with {TRIAL}")

    app_dir = args.app_dir.resolve()
    questions = pick_questions(args.split, ids)
    header = {"kind": "run", "name": args.name, "commit": git(app_dir, "rev-parse", "HEAD"),
              "dirty": bool(git(app_dir, "status", "--porcelain", "--", "app")), "split": args.split, "ids": ids,
              "models": [], "code_hash": code_hash(app_dir),
              "questions": runlog.sha(cq.digest([QUESTIONS / f for f in cq.FILES]))}
    if not trial:
        frozen = QUESTIONS / "FROZEN.sha256"
        if not frozen.exists() or frozen.read_text(encoding="utf-8") != cq.digest([QUESTIONS / f for f in cq.FILES]):
            raise SystemExit("REFUSED: the questions aren't frozen, or changed since")
        if header["dirty"]:
            raise SystemExit("REFUSED: app/ has uncommitted changes, so the commit wouldn't say what was scored")
    log = Log.start(runlog.RUNS / f"{args.name}.jsonl", header, SAME)
    docs = list(dict.fromkeys(q["doc"] for q in questions))
    check_pdfs(docs)

    stop = CreditStop()
    copy = AppCopy(app_dir, url, stop)

    def recorded(what: dict, work) -> tuple:
        """work()'s result and calls. If it fails, logs only what was spent, then stops the run."""
        with copy.openai.record_calls() as calls:
            try:
                result, error = work(), None
            except Exception as e:
                result, error = None, e
        log.header["models"] = sorted({*log.header["models"], *(c.model for c in calls if not c.error)})
        if error:
            spent = usage(calls)
            if spent["cost_usd"]:
                log.add({"kind": "failed", **what, "error": type(error).__name__, **spent})
            raise SystemExit(MESSAGE if stop.out else
                             f"STOPPED at {what}: {type(error).__name__}: {error}\nRun the same command again to carry on.")
        return result, calls

    for doc in docs:
        if copy.loaded(doc) is None:
            start = time.perf_counter()
            count, calls = recorded({"doc": doc}, lambda: copy.load(doc))
            log.add({"kind": "load", "doc": doc, "passages": count, "ms": round((time.perf_counter() - start) * 1000),
                     **usage(calls)})
            print(f"loaded {doc}: {count} passages")

    done = log.done("question")
    for q in questions:
        if q["id"] in done:
            continue
        (answer, passages, ms), calls = recorded({"id": q["id"]}, lambda: copy.ask(q["question"], copy.loaded(q["doc"])))
        texts = [p.pop("text") for p in passages]
        for p, passage in zip(passages, texts):
            p["sha"] = runlog.sha(passage)
        gold = gold_ranks(q["gold"], texts)
        log.add({"kind": "question", "id": q["id"], "doc": q["doc"], "type": q["type"], "refuse": q["refuse"],
                 "passages": passages, "gold": gold, **runlog.public_answer(args.name, q["id"], answer, texts), "ms": ms,
                 "steps": [{"step": c.step, "model": c.model, "ms": c.ms} for c in calls], **usage(calls)})
        print(f"{q['id']}: gold {sum(g['found'] for g in gold)}/{len(gold)}, {ms} ms")
    log.finish()
    print(f"finished {log.path.name}: {len(questions)} questions, US${log.cost():.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
