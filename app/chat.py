"""Question in, answer and passages out. The signed-in chat and the public demo both answer through here."""
from sqlalchemy.orm import Session

from app.processing.embedder import get_embedding
from app.processing.search import generate_answer, select_context

NOTHING_FOUND = "I couldn't find any relevant information in your documents."


def is_refusal(answer: str) -> bool:
    """True when the answer says the document doesn't hold it, in the words the prompt asks for."""
    return "i don't have enough information in your documents" in " ".join(answer.replace("\u2019", "'").split()).lower()


def answer_question(db: Session, query: str, user_id: int, doc_id: int | None = None) -> dict:
    """Reaches only documents owned by user_id. Raises whatever OpenAI raises."""
    picked = select_context(db, get_embedding(query), user_id=user_id, doc_id=doc_id, question=query)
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
