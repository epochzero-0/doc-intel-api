"""Compare ways of splitting the documents by where the right passage ranks. Dev questions only, and no answers.

    python eval/reading.py --name reading-dev

Costs about a cent in embeddings. Each row of runs/<name>.jsonl is one question under one variant, with the rank of the
best passage for each place in its gold, by vector and by keyword, and whether the app would have been given it.
"""
import argparse
import sys
from functools import partial

import check_questions as cq
import runlog
import score
from run import PDFS, code_hash, git, gold_ranks
from runlog import ROOT, Log

NEAREST, OPENING = 3, 2  # what the app gives the model
BATCH = 100
VARIANTS = {  # name: (characters in a passage, whether the document's title is left off every passage)
    "400 characters": (400, True),
    "800 characters": (800, True),
    "1,100 characters": (1100, True),
    "1,600 characters": (1600, True),
    "1,100, title on every passage": (1100, False),
}
KEYWORD = """
    WITH q AS (SELECT to_tsquery('english', nullif(replace(plainto_tsquery('english', :question)::text, '&', '|'), '')) AS q)
    SELECT n - 1 FROM unnest(CAST(:texts AS text[])) WITH ORDINALITY AS p(body, n), q
    WHERE to_tsvector('english', body) @@ q ORDER BY ts_rank_cd(to_tsvector('english', body), q) DESC, n"""


def order_by_vector(question: list[float], passages: list[list[float]]) -> list[int]:
    near = [sum(a * b for a, b in zip(question, p)) for p in passages]
    return sorted(range(len(near)), key=lambda i: -near[i])


def ranks(gold: list[dict], texts: list[str], order: list[int]) -> list[int | None]:
    return [g["rank"] for g in gold_ranks(gold, [texts[i] for i in order])]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    if git(ROOT, "status", "--porcelain", "--", "app"):
        raise SystemExit("REFUSED: commit the changes in app/ first, so the log can name them")

    from dotenv import load_dotenv
    from sqlalchemy import create_engine, text

    load_dotenv(ROOT / ".env")
    sys.path.insert(0, str(ROOT))
    from app.openai_client import embed, record_calls
    from app.processing import embedder
    from app.processing.parser import read_blocks

    log = Log.start(runlog.RUNS / f"{args.name}.jsonl", {
        "kind": "reading", "name": args.name, "split": "dev", "commit": git(ROOT, "rev-parse", "HEAD"),
        "code_hash": code_hash(ROOT)}, ("commit", "code_hash"))
    questions = [q for q in cq.load(cq.EVAL / "questions.jsonl") if q["split"] == "dev" and not q["refuse"]]
    blocks = {doc: read_blocks(str(PDFS / f"{doc}.pdf")) for doc in sorted({q["doc"] for q in questions})}
    title_blocks, vectors = embedder.TITLE_BLOCKS, {}

    def embed_all(texts: list[str]) -> None:
        new = [t for t in dict.fromkeys(texts) if t not in vectors]
        for i in range(0, len(new), BATCH):
            vectors.update(zip(new[i:i + BATCH], embed([t.replace("\n", " ") for t in new[i:i + BATCH]])))

    engine = create_engine(runlog.database_url())
    with engine.connect() as conn:
        for variant, (size, drop_title) in VARIANTS.items():
            if variant in {r["variant"] for r in log.of("spent")}:
                continue
            embedder.TITLE_BLOCKS = title_blocks if drop_title else 10 ** 9
            split = partial(embedder.make_passages, size=size)
            texts = {doc: [p.content for p in split(b)] for doc, b in blocks.items()}
            with record_calls() as calls:
                embed_all([t for doc in texts.values() for t in doc] + [q["question"] for q in questions])
            log.rows = [r for r in log.rows if r["variant"] != variant]
            for q in questions:
                mine = texts[q["doc"]]
                near = order_by_vector(vectors[q["question"]], [vectors[t] for t in mine])
                words = list(conn.execute(text(KEYWORD), {"question": q["question"], "texts": mine}).scalars())
                given = list(dict.fromkeys([*range(min(OPENING, len(mine))), *near[:NEAREST]]))
                log.rows.append({"kind": "ranks", "variant": variant, "id": q["id"], "doc": q["doc"], "passages": len(mine),
                                 "vector": ranks(q["gold"], mine, near), "keyword": ranks(q["gold"], mine, words),
                                 "found": all(ranks(q["gold"], mine, given))})
            log.add({"kind": "spent", "variant": variant, "cost_usd": round(sum(c.cost_usd for c in calls), 8)})
            print(variant, "recall@5", score.of(found(log, variant)))
    engine.dispose()
    log.finish()
    return 0


def found(log: Log, variant: str) -> tuple[int, int]:
    rows = [r for r in log.of("ranks") if r["variant"] == variant]
    return sum(r["found"] for r in rows), len(rows)


if __name__ == "__main__":
    sys.exit(main())
