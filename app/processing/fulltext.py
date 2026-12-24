"""Keyword search in Postgres, worked out at query time: no extra column or index."""
import re

from sqlalchemy import text
from sqlalchemy.orm import Session

# BM25 over the passages in reach. A word counts for more the fewer passages hold it, for less each time it repeats,
# and for less in a long passage. Any of the question's words is enough to match. Several questions go in one query,
# because splitting the passages into words is most of the work.
K1, B = 1.2, 0.75

SEARCH = text("""
WITH passages AS MATERIALIZED (
    SELECT c.id, to_tsvector('english', c.content) AS words
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE d.user_id = :user_id AND d.status = 'completed'
      AND (CAST(:doc_id AS integer) IS NULL OR d.id = :doc_id)
),
size AS (SELECT count(*) AS n, greatest(avg(length(words)), 1) AS mean FROM passages),
asked AS (
    SELECT q.number, w.lexeme
    FROM unnest(CAST(:questions AS text[])) WITH ORDINALITY AS q(words, number)
    CROSS JOIN LATERAL unnest(to_tsvector('english', q.words)) AS w
),
hits AS (
    SELECT asked.number, p.id, length(p.words) AS len, w.lexeme, cardinality(w.positions) AS times
    FROM passages p CROSS JOIN LATERAL unnest(p.words) AS w JOIN asked ON asked.lexeme = w.lexeme
),
rarity AS (
    SELECT number, lexeme, ln(1 + (max(size.n) - count(*) + 0.5) / (count(*) + 0.5)) AS weight
    FROM hits CROSS JOIN size GROUP BY number, lexeme
),
ranked AS (
    SELECT number, id, row_number() OVER (PARTITION BY number ORDER BY
        sum(weight * times * (:k1 + 1) / (times + :k1 * (1 - :b + :b * len / size.mean))) DESC, id) AS place
    FROM hits JOIN rarity USING (number, lexeme) CROSS JOIN size
    GROUP BY number, id
)
SELECT number, id FROM ranked WHERE place <= :limit ORDER BY number, place
""")


def keyword_ids(db: Session, questions: list[str], user_id: int, doc_id: int | None = None,
                limit: int = 50) -> list[list[int]]:
    """For each question, the ids of the passages sharing words with it, best first. Only user_id's documents."""
    found = [[] for _ in questions]
    if questions:
        words = [" ".join(re.findall(r"\w+", q)) for q in questions]  # also drops what Postgres can't store, like a NUL
        for row in db.execute(SEARCH, {"user_id": user_id, "doc_id": doc_id or None, "questions": words, "limit": limit,
                                       "k1": K1, "b": B}):
            found[row.number - 1].append(row.id)
    return found
