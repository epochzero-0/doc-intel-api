from app import chat
from tests.conftest import register_and_login, upload


def test_chat_keeps_its_fields_and_adds_page_section_and_refused(client):
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    r = client.post("/documents/chat", headers=headers, json={"query": "launch code", "document_id": doc_id}).json()

    assert r["refused"] is False
    assert r["metadata"]["sources"] == [{"document_id": doc_id, "filename": "notes.txt"}]
    (used,) = r["metadata"]["chunks"]
    assert {k: used[k] for k in ("document_id", "chunk_index", "reason", "page", "section")} == {
        "document_id": doc_id, "chunk_index": 0, "reason": "opening", "page": None, "section": None}


def test_the_fixed_refusal_sentence_is_recognised(client, monkeypatch):
    monkeypatch.setattr(chat, "generate_answer", lambda q, c: "I don\u2019t have enough\ninformation in your documents.")
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    r = client.post("/documents/chat", headers=headers, json={"query": "premium?", "document_id": doc_id}).json()
    assert r["refused"] is True


def test_no_documents_is_a_refusal(client):
    headers = register_and_login(client, "a@example.com")
    r = client.post("/documents/chat", headers=headers, json={"query": "anything"}).json()
    assert (r["answer"], r["refused"]) == (chat.NOTHING_FOUND, True)
