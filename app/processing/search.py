import re

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session
from pgvector.sqlalchemy import Vector
from app import models
from app.openai_client import Unavailable, chat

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


ANSWER_MODEL = "gpt-6.1-terra"
ANSWER_OPTIONS = {"reasoning_effort": "none"}

ANSWER_RULES = """You answer questions about documents, using numbered passages cut from them. You see only these passages, never the whole document.

1. Match meaning, not wording. People use everyday words and documents use formal or broader terms. When a term or category in a passage includes what the person describes, its rule applies to them: apply it, and say which of the document's terms you matched. Check whether a list names what is included or what is left out.
2. Reply to the question first, worked out for the facts given. Then give every condition, limit, deadline, deduction, exclusion and exception in the passages that could change that reply, not only the first one. Leave out rules that couldn't.
3. Before saying yes, look for what could make it no. If the rule uses a condition, a defined term or another section that the passages don't show, say the answer depends on it.
4. Report what the document says. Never tell the person that they are covered, entitled or safe: say what the document covers, allows or excludes, and on what conditions.
5. Say nothing about the document that no passage supports, and give the passages behind every sentence.
6. If asked what a document is, what it covers or for a summary, describe it from the passages and say you are working from excerpts.

Fill in the fields in this order:
- working: notes, at most 60 words. Each of the person's facts that could matter, with the passage and term that deal with it, or "none". Then the conditions and exclusions that apply.
- settled: true if the passages give what was asked for: the yes or no, amount, time or steps. An exclusion that fits the person's facts settles it, even if another rule would allow the same thing. So does a requirement their facts don't meet. So does a rule with conditions that deals with their facts, when the answer states the conditions. False if the passages hold only a related rule, if no passage deals with one of the facts that could matter, or if the rule turns on a term, table or section they don't show. That an exception might exist somewhere else is no reason for false.
- answer: what the person reads, as short plain sentences in order, about 80 words in all. Each has its text, without passage numbers, and passages: the numbers of the passages it comes from, empty only if it says nothing about what the document says. If settled is false, give the related rule and say what the passages don't settle, or only say what is missing if no passage bears on the question.
- nearest: the numbers of the one to three passages closest to the question."""


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sentence(Fields):
    text: str
    passages: list[int]


class Reply(Fields):
    """What the model fills in, in this order, so it has made its notes before it decides `settled`."""
    working: str
    settled: bool
    answer: list[Sentence]
    nearest: list[int]


ANSWER_FORMAT = {"type": "json_schema",
                 "json_schema": {"name": "answer", "strict": True, "schema": Reply.model_json_schema()}}

# Opens every refusal. Written here, never by the model, so app.chat can tell a refusal by it.
REFUSAL = "I don't have enough information in your documents to settle this."


def place(chunk) -> str | None:
    """"General Exclusions (p. 6)", from the last two headings above the passage."""
    section = " > ".join((chunk.section or "").rstrip(":").split(" > ")[-2:])
    page = f"p. {chunk.page_start}" if chunk.page_start else ""
    return f"{section} ({page})" if section and page else section or page or None


# A passage number the model wrote into its text as well: "[3]" or "(passage 3)"
OWN_CITATION = re.compile(r"\s*(?:\[\d+(?:\s*,\s*\d+)*\]|\(passages? \d+(?:\s*(?:,|and)\s*\d+)*\))", re.IGNORECASE)


def cited_text(sentences: list[Sentence], chunks: list) -> str:
    """One paragraph, each sentence followed by its citations: "It is excluded [3][4]." """
    out = []
    for sentence in sentences:
        text = OWN_CITATION.sub("", sentence.text).strip()
        numbers = "".join(f"[{n}]" for n in dict.fromkeys(sentence.passages) if 1 <= n <= len(chunks))
        if text and numbers:
            end = text[-1] if text[-1] in ".!?:" else "."
            text = f"{text.rstrip('.!?:')} {numbers}{end}"
        out.append(text)
    return " ".join(filter(None, out))


def refusal_text(answer: str, nearest: list[int], chunks: list) -> str:
    """The refusal, what the model said, and, if that cites nothing, the sections closest to the question."""
    places = dict.fromkeys(place(chunks[n - 1]) for n in nearest[:3] if 1 <= n <= len(chunks))
    places = [p for p in places if p]
    parts = [REFUSAL, answer]
    if places and not re.search(r"\[\d", answer):
        parts.append(f"Nearest sections: {'; '.join(places)}.")
    return " ".join(filter(None, parts))


def generate_answer(query: str, relevant_chunks: list) -> str:
    # numbered as they are cited: [n] is relevant_chunks[n-1]
    passages = "\n\n".join(f"--- PASSAGE {i} (File: {chunk.document.filename}) ---\n{chunk.content}"
                           for i, chunk in enumerate(relevant_chunks, 1))
    reply = chat(
        [{"role": "system", "content": ANSWER_RULES},
         {"role": "user", "content": f"{passages}\n\nQuestion: {query}"}],
        step="answer",
        model=ANSWER_MODEL,
        **ANSWER_OPTIONS,
        response_format=ANSWER_FORMAT,
    )
    try:
        fields = Reply.model_validate_json(reply or "")
    except ValidationError:  # cut short, or OpenAI's own safety refusal, which has no content
        raise Unavailable("bad_reply") from None
    answer = cited_text(fields.answer, relevant_chunks)
    if not answer and fields.settled:
        raise Unavailable("bad_reply")
    return answer if fields.settled else refusal_text(answer, fields.nearest, relevant_chunks)
