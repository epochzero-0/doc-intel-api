"""What generate_answer makes of the model's reply: citations, refusals, and a reply it can't use."""
import json
from types import SimpleNamespace

import pytest

from app import chat
from app.openai_client import Unavailable
from app.processing import search
from tests.conftest import register_and_login, upload

REAL = search.generate_answer


def chunk(section=None, page=None):
    return SimpleNamespace(content="text", section=section, page_start=page, document=SimpleNamespace(filename="a.pdf"))


CHECK = {"passage": 1, "term": "secret notes", "includes_it": True, "effect": "excludes"}
CHUNKS = [chunk("Rules > Limits:", 2), chunk("Exclusions", 6), chunk()]


def reply(monkeypatch, *sentences, outcome="answered", nearest=()):
    body = {"checks": [CHECK], "outcome": outcome, "nearest": list(nearest),
            "answer": [{"text": t, "passages": p} for t, p in sentences]}
    monkeypatch.setattr(search, "chat", lambda messages, **options: json.dumps(body))
    return REAL("q", CHUNKS)


def test_code_writes_the_citations(monkeypatch):
    answer = reply(monkeypatch, ("It is excluded.", [2, 1, 2]), ("Ask first", [3]), ("These are excerpts.", []))
    assert answer == "It is excluded [2][1]. Ask first [3]. These are excerpts."
    assert not chat.is_refusal(answer)


def test_a_number_with_no_passage_is_dropped_and_the_models_own_are_not_repeated(monkeypatch):
    assert reply(monkeypatch, ("Up to $50 [2].", [0, 2, 9])) == "Up to $50 [2]."
    assert reply(monkeypatch, ("Up to thirty (30) days (passage 1).", [1])) == "Up to thirty (30) days [1]."
    assert reply(monkeypatch, ("The limit is thirty (30). (1, 2)", [1, 2])) == "The limit is thirty (30) [1][2]."


def test_a_refusal_that_gives_a_related_rule(monkeypatch):
    answer = reply(monkeypatch, ("Buses count.", [2]), ("Taxis aren't mentioned.", []), outcome="not_mentioned", nearest=[1])
    assert answer == f"{search.REFUSAL} Buses count [2]. Taxis aren't mentioned."
    assert chat.is_refusal(answer)


def test_a_refusal_with_nothing_to_cite_names_the_nearest_sections(monkeypatch):
    answer = reply(monkeypatch, ("No price is given.", []), outcome="not_mentioned", nearest=[2, 1, 3, 9])
    assert answer == f"{search.REFUSAL} No price is given. Nearest sections: Exclusions (p. 6); Rules > Limits (p. 2)."
    assert reply(monkeypatch, outcome="not_mentioned") == search.REFUSAL


@pytest.mark.parametrize("outcome, refused", [
    ("ruled_out", False), ("conditional", False), ("answered", False), ("not_mentioned", True), ("not_shown", True)])
def test_the_outcome_decides_whether_it_is_a_refusal(monkeypatch, outcome, refused):
    answer = reply(monkeypatch, ("It is excluded.", [2]), outcome=outcome)
    assert chat.is_refusal(answer) is refused and "secret notes" not in answer


def test_an_answer_that_mentions_missing_information_is_not_a_refusal():
    assert not chat.is_refusal("No, it is excluded [1]. I don't have enough information in your documents on refunds.")


BAD = [None, "", "Sorry, I can't help.", '{"checks": [], "outcome": "answered", "answer": [{"text": "Yes', "{}",
       '{"checks": [], "outcome": "answered", "answer": [], "nearest": []}']


@pytest.mark.parametrize("content", BAD)
def test_a_reply_it_cannot_use_is_a_503(client, monkeypatch, content):
    monkeypatch.setattr(search, "chat", lambda messages, **options: content)
    with pytest.raises(Unavailable):
        REAL("q", CHUNKS)
    monkeypatch.setattr(chat, "generate_answer", REAL)
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    r = client.post("/documents/chat", headers=headers, json={"query": "anything", "document_id": doc_id})
    assert (r.status_code, r.json()["code"]) == (503, "answer_unavailable")


def test_the_schema_is_strict_and_the_checks_come_before_the_decision():
    schema = search.ANSWER_FORMAT["json_schema"]["schema"]
    assert list(schema["properties"]) == ["checks", "outcome", "answer", "nearest"] == schema["required"]
    assert schema["additionalProperties"] is schema["$defs"]["Check"]["additionalProperties"] is False
