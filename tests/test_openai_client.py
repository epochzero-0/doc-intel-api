from types import SimpleNamespace

import pytest

from app import openai_client
from app.openai_client import chat, cost_usd, embed, record_calls


def fake_client(monkeypatch, chat_reply=None, vectors=None):
    def reply(value):
        def create(**_):
            if isinstance(value, Exception):
                raise value
            return value
        return SimpleNamespace(create=create)

    monkeypatch.setattr(openai_client, "client", SimpleNamespace(
        chat=SimpleNamespace(completions=reply(chat_reply)), embeddings=reply(vectors)))


CHAT = SimpleNamespace(
    choices=[SimpleNamespace(message=SimpleNamespace(content="hello"))],
    usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=100,
                          prompt_tokens_details=SimpleNamespace(cached_tokens=400)))
VECTORS = SimpleNamespace(
    data=[SimpleNamespace(embedding=[1.0]), SimpleNamespace(embedding=[2.0])],
    usage=SimpleNamespace(prompt_tokens=50))


def test_calls_are_recorded_with_tokens_and_cost(monkeypatch):
    fake_client(monkeypatch, CHAT, VECTORS)
    with record_calls() as calls:
        assert embed(["a", "b"]) == [[1.0], [2.0]]
        assert chat([], step="answer", model="gpt-4o") == "hello"

    assert [(c.step, c.tokens_in, c.tokens_cached, c.tokens_out) for c in calls] == [
        ("embed", 50, 0, 0), ("answer", 1000, 400, 100)]
    # 600 at 2.50, 400 at 1.25 and 100 at 10.00 per million
    assert calls[1].cost_usd == pytest.approx(0.003)
    assert all(c.error is None and c.ms >= 0 for c in calls)


def test_a_failed_call_is_recorded_and_still_raises(monkeypatch):
    fake_client(monkeypatch, TimeoutError("slow"))
    with record_calls() as calls, pytest.raises(TimeoutError):
        chat([], step="answer", model="gpt-4o")
    assert [(c.step, c.error, c.cost_usd) for c in calls] == [("answer", "TimeoutError", 0.0)]


def test_calls_outside_a_recording_block_still_work(monkeypatch):
    fake_client(monkeypatch, CHAT)
    assert chat([], step="answer", model="gpt-4o") == "hello"


def test_a_model_without_a_price_is_refused_before_the_call(monkeypatch):
    fake_client(monkeypatch, CHAT)
    with pytest.raises(ValueError, match="no price"):
        chat([], step="answer", model="gpt-unknown")
    with pytest.raises(KeyError):
        cost_usd("gpt-unknown", 1, 0, 1)


def test_the_client_has_a_timeout():
    assert openai_client.client.timeout == openai_client.TIMEOUT_S
