"""What select_context picks: with every step off, and with each one on. OpenAI is never called."""
import pytest

from app.database import SessionLocal
from app.models import Chunk, Document, User
from app.processing import search
from app.processing.fulltext import keyword_ids
from app.processing.search import Steps, find_relevant_chunks, merge_ranks, nearest_ids, opening_chunks, select_context

QUESTION = [1.0] + [0.0] * 1535
KEYWORD = Steps(keyword=True)


def vector(distance: float) -> list[float]:
    """Farther from QUESTION the larger distance is."""
    return [1.0, distance] + [0.0] * 1534


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def add_user(db, email="a@example.com") -> int:
    user = User(email=email, password_hash="-")
    db.add(user)
    db.commit()
    return user.id


def add_document(db, user_id, texts, distances=None, status="completed", **chunk) -> int:
    """Without distances, each passage is farther from QUESTION than the one before."""
    doc = Document(filename="rules.pdf", user_id=user_id, status=status)
    db.add(doc)
    db.flush()
    for i, text in enumerate(texts):
        db.add(Chunk(document_id=doc.id, content=text, chunk_index=i,
                     embedding=vector(distances[i] if distances else i + 1), **chunk))
    db.commit()
    return doc.id


def picked(result) -> list[tuple[int, str]]:
    return [(c.chunk_index, reason) for c, reason in result]


def first_version(db, user_id, doc_id=None):
    """select_context as it was before the steps."""
    matched = find_relevant_chunks(db, QUESTION, user_id=user_id, doc_id=doc_id, limit=3)
    openers = opening_chunks(db, user_id, doc_id) if doc_id else []
    ids = {c.id for c in openers}
    return [(c, "opening") for c in openers] + [(c, "match") for c in matched if c.id not in ids]


FILLER = [f"clause {i} about nothing much" for i in range(8)]


@pytest.mark.parametrize("distances", [[1, 2, 3, 4, 5, 6, 7, 8], [8, 7, 6, 5, 4, 3, 2, 1], [3, 8, 1, 2, 5, 4, 7, 6]])
def test_every_step_off_is_the_first_version(db, distances):
    user = add_user(db)
    doc = add_document(db, user, FILLER, distances)
    for doc_id in (doc, None):
        for extra in ({}, {"question": "clause 7"}, {"question": "clause 7", "steps": Steps()}):
            assert select_context(db, QUESTION, user, doc_id, **extra) == first_version(db, user, doc_id)


def test_without_the_question_text_only_the_vector_search_runs(db):
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    assert select_context(db, QUESTION, user, doc, steps=KEYWORD) == first_version(db, user, doc)


def test_fill_gives_an_openers_place_to_the_next_match(db):
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    assert picked(select_context(db, QUESTION, user, doc, "clause")) == [(0, "opening"), (1, "opening"), (2, "match")]
    assert picked(select_context(db, QUESTION, user, doc, "clause", Steps(fill=True))) == [
        (0, "opening"), (1, "opening"), (2, "match"), (3, "match"), (4, "match"), (5, "match"), (6, "match")]


def test_keyword_search_finds_what_the_vector_ranks_last(db):
    user = add_user(db)
    doc = add_document(db, user, FILLER + ["Umbrellas are not allowed."])
    question = "can I bring an umbrella?"
    assert 8 not in dict(picked(select_context(db, QUESTION, user, doc, question)))
    assert 8 in dict(picked(select_context(db, QUESTION, user, doc, question, KEYWORD)))


def test_a_rare_word_outranks_a_common_one_and_any_word_is_enough(db):
    user = add_user(db)
    add_document(db, user, ["trip trip trip"] + ["the trip ends"] * 5 + ["umbrella stand", "nothing shared"])
    (ids,) = keyword_ids(db, ["umbrella on a trip"], user)
    contents = [db.get(Chunk, i).content for i in ids]
    assert contents[0] == "umbrella stand"
    assert len(ids) == 7


@pytest.mark.parametrize("question", ["", "???", "the of and", "a\x00b & | ! :* ' \\ \ud83d", "'; DROP TABLE chunks; --"],
                         ids=["empty", "marks", "stop words", "unstorable", "sql"])
def test_a_question_of_no_use_to_keyword_search_still_gets_the_vector_results(db, question):
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    assert keyword_ids(db, [question], user, doc) == [[]]
    assert picked(select_context(db, QUESTION, user, doc, question, KEYWORD))[:3] == picked(first_version(db, user, doc))


def test_keyword_search_stays_with_the_users_finished_documents(db):
    mine, other = add_user(db), add_user(db, "b@example.com")
    first = add_document(db, mine, ["umbrella one"])
    second = add_document(db, mine, ["umbrella two"])
    add_document(db, mine, ["umbrella three"], status="processing")
    theirs = add_document(db, other, ["umbrella four"])

    def found(doc_id=None):
        return {db.get(Chunk, i).content for i in keyword_ids(db, ["umbrella"], mine, doc_id)[0]}

    assert found() == {"umbrella one", "umbrella two"}
    assert found(second) == {"umbrella two"}
    assert found(theirs) == set()
    for doc_id in (None, first, theirs):
        got = select_context(db, QUESTION, mine, doc_id, "umbrella", KEYWORD)
        assert theirs not in {c.document_id for c, _ in got}
    assert len(select_context(db, QUESTION, mine, None, "umbrella", KEYWORD)) == 2


def test_several_questions_get_the_lists_they_would_get_alone(db):
    user = add_user(db)
    add_document(db, user, ["umbrella stand", "the trip ends", "umbrella trip umbrella", "a trip and a stand", "nothing"])
    questions = ["umbrella trip", "", "stand", "umbrella umbrella"]
    together = keyword_ids(db, questions, user, limit=3)
    assert together == [keyword_ids(db, [q], user, limit=3)[0] for q in questions]
    assert [len(ids) for ids in together] == [3, 0, 2, 2] and keyword_ids(db, [], user) == []


def test_merge_ranks():
    assert merge_ranks([[1, 2, 3]]) == [1, 2, 3]
    assert merge_ranks([[1, 2, 3], [3, 4]]) == [3, 1, 2, 4]  # on both lists beats first on one
    assert merge_ranks([[1, 2], [2, 1]]) == [1, 2]
    assert merge_ranks([[], []]) == []


def test_the_steps_in_use_are_the_ones_in_the_constant(db, monkeypatch):
    user = add_user(db)
    doc = add_document(db, user, FILLER)
    monkeypatch.setattr(search, "STEPS", Steps(fill=True))
    assert len(select_context(db, QUESTION, user, doc, "clause")) == 7


def test_nearest_ids_are_the_ones_find_relevant_chunks_gives(db):
    mine, other = add_user(db), add_user(db, "b@example.com")
    doc = add_document(db, mine, FILLER, [3, 8, 1, 2, 5, 4, 7, 6])
    add_document(db, mine, ["another"], [2.5])
    add_document(db, mine, ["not read yet"], [0.1], status="processing")
    theirs = add_document(db, other, ["theirs"], [0.1])
    for doc_id in (doc, None, theirs):
        ids = nearest_ids(db, QUESTION, mine, doc_id, 6)
        assert ids == [c.id for c in find_relevant_chunks(db, QUESTION, mine, doc_id, 6)]
        assert len(ids) == (0 if doc_id == theirs else 6)
