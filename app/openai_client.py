"""The one OpenAI client. Every call in the app goes through embed() or chat(), so each one has a timeout
and is recorded with its tokens, cost and time.

    with record_calls() as calls:
        ...                       # anything that calls embed() or chat() in this context
    calls                         # [Call(step="embed", ...), Call(step="answer", ...)]
"""
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# Per attempt. One retry, so a single call ends within about a minute.
TIMEOUT_S = 30
MAX_RETRIES = 1

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=TIMEOUT_S, max_retries=MAX_RETRIES)

# US$ per 1M tokens as (input, cached input, output). Standard tier, short context.
# https://developers.openai.com/api/docs/pricing, read 24 Dec 2026.
PRICES = {
    "text-embedding-3-small": (0.02, 0.02, 0.0),
    "gpt-4o": (2.50, 1.25, 10.00),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6.2-sol": (2.00, 0.10, 10.00),
}


def cost_usd(model: str, tokens_in: int, tokens_cached: int, tokens_out: int) -> float:
    """tokens_in includes the cached ones, as OpenAI reports it. A model with no price raises KeyError:
    a cost logged as 0 would slip past the daily cap."""
    price_in, price_cached, price_out = PRICES[model]
    return ((tokens_in - tokens_cached) * price_in + tokens_cached * price_cached + tokens_out * price_out) / 1e6


@dataclass
class Call:
    step: str
    model: str
    ms: int
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    error: str | None = None  # the exception's class name


_calls: ContextVar[list[Call] | None] = ContextVar("openai_calls", default=None)


@contextmanager
def record_calls():
    """Collects the calls made inside the block. A nested block keeps its own list. Threads started by hand
    don't inherit it; run them with contextvars.copy_context()."""
    calls: list[Call] = []
    token = _calls.set(calls)
    try:
        yield calls
    finally:
        _calls.reset(token)


def _recorded(step: str, model: str, send):
    if model not in PRICES:
        raise ValueError(f"no price for {model}: add it to PRICES")
    call = Call(step=step, model=model, ms=0)
    start = time.perf_counter()
    try:
        response = send()
        usage = response.usage
        call.tokens_in = usage.prompt_tokens
        call.tokens_out = getattr(usage, "completion_tokens", 0) or 0
        call.tokens_cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0) or 0
        call.cost_usd = cost_usd(model, call.tokens_in, call.tokens_cached, call.tokens_out)
        return response
    except Exception as e:
        call.error = type(e).__name__
        raise
    finally:
        call.ms = round((time.perf_counter() - start) * 1000)
        calls = _calls.get()
        if calls is not None:
            calls.append(call)


def embed(texts: list[str], *, step: str = "embed", model: str = "text-embedding-3-small") -> list[list[float]]:
    """One vector per text, in order."""
    response = _recorded(step, model, lambda: client.embeddings.create(input=texts, model=model))
    return [d.embedding for d in response.data]


def chat(messages: list[dict], *, step: str, model: str, **options) -> str:
    """options go straight to chat.completions.create (temperature, response_format, ...)."""
    response = _recorded(
        step, model, lambda: client.chat.completions.create(model=model, messages=messages, **options)
    )
    return response.choices[0].message.content
