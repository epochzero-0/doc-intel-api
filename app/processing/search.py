from dataclasses import dataclass

from sqlalchemy.orm import Session
from app import models
from app.openai_client import chat
from app.processing.fulltext import keyword_ids
from app.processing.small_model import embed_wordings, rerank, reword

def find_relevant_chunks(db: Session, query_vector: list, user_id: int, doc_id: int = None, limit: int = 3):
    query = db.query(models.Chunk).join(models.Document).filter(
        models.Document.user_id == user_id,
        models.Document.status == "completed" # only search completed documents
    )
    
    # if the user provided a specific doc_id, filter by it
    if doc_id:
        query = query.filter(models.Chunk.document_id == doc_id)
        
    results = query.order_by(
        models.Chunk.embedding.cosine_distance(query_vector)
    ).limit(limit).all()
    
    return results

# The opening chunks of a document usually hold its title and purpose, which similarity search
# rarely surfaces for questions about the document as a whole ("what is this about?").
OPENING_CHUNKS = 2
MATCHED_CHUNKS = 3

def opening_chunks(db: Session, user_id: int, doc_id: int, n: int = OPENING_CHUNKS):
    return db.query(models.Chunk).join(models.Document).filter(
        models.Document.user_id == user_id,
        models.Document.status == "completed",
        models.Chunk.document_id == doc_id,
        models.Chunk.chunk_index < n,
    ).order_by(models.Chunk.chunk_index).all()

# Each list is cut at LIST_DEPTH, then a passage scores 1 / (RANK_K + its place) on every list it is on. RANK_K is usually
# 60. At 10, a passage that one wording ranks first isn't lost among those that every wording ranks middling.
LIST_DEPTH = 50
RANK_K = 10
RERANK_DEPTH = 30  # how many of the merged list the small model reads
KEPT_CHUNKS = 5  # matches given to the model with the steps on, besides the opening chunks


@dataclass(frozen=True)
class Steps:
    """What select_context does beyond taking the nearest passages by vector. All off is the first version's search.
    eval/searching.py scores them one at a time."""
    fill: bool = False  # an opening passage doesn't use up a match's place
    keyword: bool = False  # Postgres full-text search as well
    reword: bool = False  # search again with the question in a formal document's words
    rerank: bool = False  # a small model puts the best RERANK_DEPTH in order


STEPS = Steps(fill=True, keyword=True, reword=True, rerank=True)


def merge_ranks(rankings: list[list[int]]) -> list[int]:
    """Reciprocal rank fusion. A tie goes to whichever came first on the earliest list."""
    score: dict[int, float] = {}
    for ranking in rankings:
        for place, chunk_id in enumerate(ranking, 1):
            score[chunk_id] = score.get(chunk_id, 0) + 1 / (RANK_K + place)
    return sorted(score, key=score.get, reverse=True)


def ranked_chunks(db: Session, query_vector: list, user_id: int, doc_id: int | None, question: str, steps: Steps,
                  skip: set[int] = frozenset()):
    """Every passage found but the ones in skip, best first."""
    wordings = reword(question) if steps.reword else []
    found, rankings = {}, []
    for vector in [query_vector, *embed_wordings(wordings)]:
        chunks = find_relevant_chunks(db, vector, user_id=user_id, doc_id=doc_id, limit=LIST_DEPTH)
        found.update((c.id, c) for c in chunks)
        rankings.append([c.id for c in chunks])
    if steps.keyword:
        rankings += [keyword_ids(db, words, user_id=user_id, doc_id=doc_id, limit=LIST_DEPTH)
                     for words in [question, *wordings]]
    missing = {i for ranking in rankings for i in ranking} - found.keys()
    found.update((c.id, c) for c in db.query(models.Chunk).filter(models.Chunk.id.in_(missing)))
    ranked = [found[i] for i in merge_ranks(rankings) if i not in skip]
    if steps.rerank:
        top = ranked[:RERANK_DEPTH]
        ranked = [top[i] for i in rerank(question, [c.content for c in top])] + ranked[RERANK_DEPTH:]
    return ranked


def select_context(db: Session, query_vector: list, user_id: int, doc_id: int = None, question: str = None,
                   steps: Steps = None):
    """Chunks to answer from, in the order they are numbered for citations, each tagged with why
    it was picked. A question about one document gets that document's opening chunks first.
    Without the question's text, only the vector search runs."""
    steps = STEPS if steps is None else steps
    openers = opening_chunks(db, user_id, doc_id) if doc_id else []
    opener_ids = {c.id for c in openers}
    if question and steps != Steps():
        matched = ranked_chunks(db, query_vector, user_id, doc_id, question, steps,
                                skip=opener_ids if steps.fill else frozenset())[:KEPT_CHUNKS]
    else:
        matched = find_relevant_chunks(db, query_vector, user_id=user_id, doc_id=doc_id, limit=MATCHED_CHUNKS)
    return [(c, "opening") for c in openers] + [(c, "match") for c in matched if c.id not in opener_ids]

def generate_answer(query: str, relevant_chunks: list):
    # create a numbered list of context pieces with their source filenames
    context_parts = []
    for i, chunk in enumerate(relevant_chunks):
        #  access chunk.document.filename because of the relationship we built
        source_name = chunk.document.filename
        context_parts.append(f"--- SOURCE {i+1} (File: {source_name}) ---\n{chunk.content}")
    
    context_text = "\n\n".join(context_parts)
    
    prompt = f"""
    You are a precise Document Assistant. Answer the question using ONLY the provided context.
    
    STRICT RULES:
    1. At the end of sentences that use information from a source, cite it like [1] or [2].
    2. If the question asks what a document is, what it covers, or for a summary, describe it from
       the context and say you are working from excerpts. Cite the sources you used.
    3. For any other question, if the answer isn't in the context, say "I don't have enough
       information in your documents."
    4. List the source filenames at the very bottom under a "Sources:" heading.

    Context:
    {context_text}
    
    Question: {query}
    Answer:"""

    return chat(
        [{"role": "user", "content": prompt}],
        step="answer",
        model="gpt-4o",
        temperature=0
    )
