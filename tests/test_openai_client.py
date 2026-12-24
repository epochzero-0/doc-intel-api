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


@pytest.mark.parametrize("model, cost", [
    # 600 at the input price, 400 cached, 100 out, and 500 of the 600 written to the cache at a quarter more
    ("gpt-6-luna", (600 * 0.10 + 400 * 0.01 + 100 * 0.50 + 500 * 0.025) / 1e6),
    ("gpt-6.1-terra", (600 * 1.00 + 400 * 0.05 + 100 * 5.00 + 500 * 0.25) / 1e6),
    ("gpt-6.2-sol", (600 * 2.00 + 400 * 0.10 + 100 * 10.00 + 500 * 0.50) / 1e6),
    ("gpt-4o", (600 * 2.50 + 400 * 1.25 + 100 * 10.00) / 1e6)])  # doesn't charge for writing
def test_writing_to_the_cache_is_charged_where_openai_charges_it(monkeypatch, model, cost):
    details = SimpleNamespace(cached_tokens=400, cache_write_tokens=500)
    fake_client(monkeypatch, SimpleNamespace(choices=CHAT.choices, usage=SimpleNamespace(
        prompt_tokens=1000, completion_tokens=100, prompt_tokens_details=details)))
    with record_calls() as calls:
        chat([], step="answer", model=model)
    assert calls[0].tokens_written == 500 and calls[0].cost_usd == pytest.approx(cost)


def test_without_tokens_written_the_cost_is_what_it_was():
    """eval/judge.py calls it this way and adds the charge itself."""
    assert cost_usd("gpt-6.2-sol", 1000, 200, 100) == pytest.approx((800 * 2 + 200 * 0.1 + 100 * 10) / 1e6)


def test_every_model_with_a_price_says_whether_writing_costs_more():
    assert set(openai_client.PRICES) - set(openai_client.CACHE_WRITE) == {"text-embedding-3-small", "gpt-4o"}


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
