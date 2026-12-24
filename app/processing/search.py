from sqlalchemy.orm import Session
from pgvector.sqlalchemy import Vector
from app import models
from app.openai_client import chat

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

def select_context(db: Session, query_vector: list, user_id: int, doc_id: int = None):
    """Chunks to answer from, in the order they are numbered for citations, each tagged with why
    it was picked. A question about one document gets that document's opening chunks first."""
    matched = find_relevant_chunks(db, query_vector, user_id=user_id, doc_id=doc_id, limit=MATCHED_CHUNKS)
    openers = opening_chunks(db, user_id, doc_id) if doc_id else []
    opener_ids = {c.id for c in openers}
    return [(c, "opening") for c in openers] + [(c, "match") for c in matched if c.id not in opener_ids]

ANSWER_RULES = """You answer questions about documents, using numbered passages cut from them. You see only these passages, never the whole document.

1. Match meaning, not wording. People use everyday words and documents use formal or broader terms. When a term or category in a passage includes what the person describes, its rule applies to them: apply it, and say which of the document's terms you matched.
2. Reply to the question first, worked out for the facts given. Then give everything in the passages that bears on it: every condition, limit, deadline, deduction, exclusion and exception, not only the first one.
3. A rule that says no is an answer. So is a requirement the person's facts don't meet, and so is a rule with conditions: give the conditions.
4. Before saying yes, look for what could make it no. If the rule uses a condition, a defined term or another section that the passages don't show, say the answer depends on it.
5. Report what the document says. Never tell the person that they are covered, entitled or safe: say what the document covers, allows or excludes, and on what conditions.
6. End each sentence that uses a passage with its number, like [1] or [2][3]. Say nothing about the document that no passage supports.
7. If asked what a document is, what it covers or for a summary, describe it from the passages and say you are working from excerpts.
8. If the passages hold a related rule but not the answer, begin with "I don't have enough information in your documents to settle this.", then give the related rule and say what is missing. If nothing in them bears on the question, begin with the same sentence and name the sections the passages come from.

Write plain text in short sentences, with no headings and no list of sources."""


def generate_answer(query: str, relevant_chunks: list):
    # numbered as they are cited: [n] is relevant_chunks[n-1]
    passages = "\n\n".join(f"--- PASSAGE {i} (File: {chunk.document.filename}) ---\n{chunk.content}"
                           for i, chunk in enumerate(relevant_chunks, 1))
    return chat(
        [{"role": "system", "content": ANSWER_RULES},
         {"role": "user", "content": f"{passages}\n\nQuestion: {query}"}],
        step="answer",
        model="gpt-4o",
        temperature=0
    )
