"""Question in, answer and passages out. The signed-in chat and the public demo both answer through here."""
from sqlalchemy.orm import Session

from app.processing.embedder import get_embedding
from app.processing.search import REFUSAL, generate_answer, select_context, start_rewording

NOTHING_FOUND = "I couldn't find any relevant information in your documents."


def is_refusal(answer: str) -> bool:
    """True when the document doesn't settle the question. generate_answer opens those answers with REFUSAL, and only those."""
    opening = REFUSAL.removesuffix(" to settle this.").lower()
    return " ".join(answer.replace("\u2019", "'").split()).lower().startswith(opening)


def answer_question(db: Session, query: str, user_id: int, doc_id: int | None = None) -> dict:
    """Reaches only documents owned by user_id. Raises whatever OpenAI raises."""
    wordings = start_rewording(query)  # runs while the question is embedded
    picked = select_context(db, get_embedding(query), user_id=user_id, doc_id=doc_id, question=query, wordings=wordings)
    chunks = [c for c, _ in picked]
    if not chunks:
        return {
            "answer": NOTHING_FOUND,
            "refused": True,
            "metadata": {"total_chunks_found": 0, "sources": [], "chunks": []},
        }

    answer = generate_answer(query, chunks)
    filenames = {c.document_id: c.document.filename for c in chunks}
    return {
        "answer": answer,
        "refused": is_refusal(answer),
        "metadata": {
            "total_chunks_found": len(chunks),
            "sources": [{"document_id": doc_id, "filename": name} for doc_id, name in filenames.items()],
            # exactly what the model saw; citation [n] is chunks[n-1]
            "chunks": [
                {
                    "document_id": c.document_id,
                    "chunk_index": c.chunk_index,
                    "content": c.content,
                    "reason": reason,
                    "id": c.id,
                    "page": c.page_start,
                    "section": c.section,
                }
                for c, reason in picked
            ],
        },
    }
