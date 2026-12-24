import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session, defer
from app import models
from app.openai_client import Unavailable, chat
from app.processing.fulltext import keyword_ids
from app.processing.small_model import in_background, rerank, reword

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
    reword: bool = False  # and the keyword search again with the question in a formal document's words
    rerank: bool = False  # a small model puts the best RERANK_DEPTH in order


STEPS = Steps(fill=True, keyword=True, reword=True, rerank=True)


def nearest_ids(db: Session, query_vector: list, user_id: int, doc_id: int | None, limit: int) -> list[int]:
    """The ids find_relevant_chunks would give, without reading each passage's text and vector."""
    query = db.query(models.Chunk.id).join(models.Document).filter(
        models.Document.user_id == user_id, models.Document.status == "completed")
    if doc_id:
        query = query.filter(models.Chunk.document_id == doc_id)
    return [row.id for row in query.order_by(models.Chunk.embedding.cosine_distance(query_vector)).limit(limit)]


def merge_ranks(rankings: list[list[int]]) -> list[int]:
    """Reciprocal rank fusion. A tie goes to whichever came first on the earliest list."""
    score: dict[int, float] = {}
    for ranking in rankings:
        for place, chunk_id in enumerate(ranking, 1):
            score[chunk_id] = score.get(chunk_id, 0) + 1 / (RANK_K + place)
    return sorted(score, key=score.get, reverse=True)


def ranked_chunks(db: Session, query_vector: list, user_id: int, doc_id: int | None, question: str, steps: Steps,
                  skip: set[int] = frozenset(), wordings=None):
    """The best RERANK_DEPTH passages found, leaving out the ones in skip, best first. The database is read while OpenAI
    works, always from this thread: a session can't be shared."""
    wordings = wordings or start_rewording(question, steps)
    rankings = [nearest_ids(db, query_vector, user_id, doc_id, LIST_DEPTH)]
    texts = [question, *wordings()]
    if steps.keyword:
        rankings += keyword_ids(db, texts, user_id, doc_id, LIST_DEPTH)

    ids = [i for i in merge_ranks(rankings) if i not in skip][:RERANK_DEPTH]
    found = {c.id: c for c in db.query(models.Chunk).options(defer(models.Chunk.embedding)).filter(models.Chunk.id.in_(ids))}
    ranked = [found[i] for i in ids if i in found]  # a document can be deleted in between
    return [ranked[i] for i in rerank(question, [c.content for c in ranked])] if steps.rerank else ranked


def start_rewording(question: str, steps: Steps = None):
    """Has the question reworded while the caller does something else. Give the result to select_context as wordings."""
    return in_background(lambda: reword(question)) if (steps or STEPS).reword else lambda: []


def select_context(db: Session, query_vector: list, user_id: int, doc_id: int = None, question: str = None,
                   steps: Steps = None, wordings=None):
    """Chunks to answer from, in the order they are numbered for citations, each tagged with why
    it was picked. A question about one document gets that document's opening chunks first.
    Without the question's text, only the vector search runs. wordings is what start_rewording gave, if the caller
    started it before embedding the question; otherwise it starts here."""
    steps = STEPS if steps is None else steps
    openers = opening_chunks(db, user_id, doc_id) if doc_id else []
    opener_ids = {c.id for c in openers}
    if question and steps != Steps():
        matched = ranked_chunks(db, query_vector, user_id, doc_id, question, steps,
                                skip=opener_ids if steps.fill else frozenset(), wordings=wordings)[:KEPT_CHUNKS]
    else:
        matched = find_relevant_chunks(db, query_vector, user_id=user_id, doc_id=doc_id, limit=MATCHED_CHUNKS)
    return [(c, "opening") for c in openers] + [(c, "match") for c in matched if c.id not in opener_ids]


ANSWER_MODEL = "gpt-6-luna"
ANSWER_OPTIONS = {"reasoning_effort": "none"}

ANSWER_RULES = """You answer questions about documents, using numbered passages cut from them. You see only these passages, never the whole document.

1. Match meaning, not wording. People use everyday words and documents use formal or broader terms. A word in a passage has its ordinary meaning unless the passages say it is defined. When that meaning includes what the person describes, the rule applies to them, and no definition is needed: apply it, and say which of the document's terms you matched. Check whether a list names what is included or what is left out.
2. Reply to the question first, worked out for the facts given. Then give the rule that decides it, its limit, and the conditions, deductions and exclusions that could change the reply for this person. Leave out the rest: other benefits, general terms, and paperwork they didn't ask about.
3. Before saying yes, look for what could make it no. If the rule rests on another section, or on a term the passages say is defined elsewhere, and they don't show it, say the answer depends on it.
4. Silence is not a no. If the passages don't mention what the person asks about, say that they don't mention it. A list that leaves it out rules on it only if the passage says the list is complete.
5. Report what the document says. Never tell the person that they are covered, entitled or safe: say what the document covers, allows or excludes, and on what conditions.
6. Say nothing about the document that no passage supports, and give the passages behind every sentence.
7. If asked what a document is, what it covers or for a summary, describe it from the passages and say you are working from excerpts.

Fill in the fields in this order:
- checks: the one to four rules in the passages that come closest to what the person describes, in this order: exclusions and requirements that apply to the whole document, those of one section, then benefits. For each: its passage; term, the document's own words for the thing, at most 6 words; includes_it, whether the ordinary meaning of those words includes what the person describes, judged as a sensible reader would, with no definition needed; and effect, what the rule does.
- outcome: how the passages resolve the question. It follows from the checks. Take the first that fits:
  "ruled_out": a check with includes_it true has the effect "excludes", or their facts fail a requirement (a "requires" check with includes_it false), or fail the "unless" of an exclusion.
  "conditional": a check with includes_it true has the effect "excludes_unless", or allows something on conditions, and the person hasn't said whether they meet them. Facts they left out belong here, never under "not_shown". The answer states the rule and each condition, as "excluded unless" or "paid if". Not for a question about what someone has decided or will decide: no document holds that, so it is "not_mentioned".
  "answered": the passages give the thing asked for: the yes, name, amount, time, steps or description. Where to ask for it is not the thing itself.
  "not_mentioned": no passage deals with what they ask about, or only a related rule does.
  "not_shown": the rule that decides it is in a table, section, definition or personal document that the passages point to but don't show. Never use it because a word has no definition, because the person left something out, or because other rules might exist.
- answer: what the person reads, as short plain sentences in order, about 60 words in all. Each has its text, without passage numbers, and passages: the numbers of the passages it comes from, empty only if it says nothing about what the document says. For "ruled_out", state the exclusion or requirement and any "unless" in it. An exclusion that includes their case comes first, and one for the whole document before one for a section. Leave out rules whose includes_it is false, unless nothing else is left to say. Where includes_it is true, don't say that the term is undefined or that it is unsettled whether it applies. For "not_mentioned" and "not_shown", give the related rule and say what the passages don't settle, or only say what is missing if no passage bears on the question.
- nearest: the numbers of the one to three passages closest to the question."""


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sentence(Fields):
    text: str
    passages: list[int]


class Check(Fields):
    passage: int
    term: str
    includes_it: bool
    effect: Literal["excludes", "excludes_unless", "requires", "allows"]


class Reply(Fields):
    """What the model fills in, in this order, so it has matched the rules to the question before it decides `outcome`."""
    checks: list[Check]
    outcome: Literal["ruled_out", "conditional", "answered", "not_mentioned", "not_shown"]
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


# A passage number the model wrote into its text as well: "[3]", "(passage 3)", or "(3, 4)" after the full stop
NUMBERS = r"\d+(?:\s*(?:,|and|[-\u2013])\s*\d+)*"
OWN_CITATION = re.compile(rf"\s*(?:\[{NUMBERS}\]|\(passages? {NUMBERS}\)|(?<=[.!?])\s*\({NUMBERS}\)\.?$)", re.IGNORECASE)


def cited_text(sentences: list[Sentence], chunks: list) -> str:
    """One paragraph, each sentence followed by its citations: "It is excluded [3][4]." """
    out = []
    for sentence in sentences:
        text = OWN_CITATION.sub("", sentence.text.strip()).strip()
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
    settled = fields.outcome in ("ruled_out", "conditional", "answered")
    if not answer and settled:
        raise Unavailable("bad_reply")
    return answer if settled else refusal_text(answer, fields.nearest, relevant_chunks)
