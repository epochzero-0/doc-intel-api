"""Keyword search in Postgres, worked out at query time: no extra column or index."""
import re

from sqlalchemy import text
from sqlalchemy.orm import Session

# BM25 over the passages in reach. A word counts for more the fewer passages hold it, for less each time it repeats,
# and for less in a long passage. Any of the question's words is enough to match.
K1, B = 1.2, 0.75

SEARCH = text("""
WITH passages AS MATERIALIZED (
    SELECT c.id, to_tsvector('english', c.content) AS words
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE d.user_id = :user_id AND d.status = 'completed'
      AND (CAST(:doc_id AS integer) IS NULL OR d.id = :doc_id)
),
size AS (SELECT count(*) AS n, greatest(avg(length(words)), 1) AS mean FROM passages),
asked AS (SELECT lexeme FROM unnest(to_tsvector('english', :words))),
hits AS (
    SELECT p.id, length(p.words) AS len, w.lexeme, cardinality(w.positions) AS times
    FROM passages p CROSS JOIN LATERAL unnest(p.words) AS w JOIN asked ON asked.lexeme = w.lexeme
),
rarity AS (
    SELECT lexeme, ln(1 + (max(size.n) - count(*) + 0.5) / (count(*) + 0.5)) AS weight
    FROM hits CROSS JOIN size GROUP BY lexeme
)
SELECT hits.id
FROM hits JOIN rarity USING (lexeme) CROSS JOIN size
GROUP BY hits.id
ORDER BY sum(weight * times * (:k1 + 1) / (times + :k1 * (1 - :b + :b * len / size.mean))) DESC, hits.id
LIMIT :limit
""")


def keyword_ids(db: Session, question: str, user_id: int, doc_id: int | None = None, limit: int = 50) -> list[int]:
    """Ids of the passages sharing words with the question, best first. Only user_id's documents."""
    words = " ".join(re.findall(r"\w+", question))  # also drops what Postgres can't store, like a NUL
    rows = db.execute(SEARCH, {"user_id": user_id, "doc_id": doc_id or None, "words": words, "limit": limit,
                               "k1": K1, "b": B})
    return [row.id for row in rows]
