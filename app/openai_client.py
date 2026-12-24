"""The one OpenAI client. Every call in the app goes through embed() or chat(), so each one has a timeout
and is recorded with its tokens, cost and time.

A route that answers a question depends on question_clock(): all its calls together then get QUESTION_S. When
OpenAI is slow, down or refusing the account, a call raises Unavailable, which main.py turns into a 503.

    with record_calls() as calls:
        ...                       # anything that calls embed() or chat() in this context
    calls                         # [Call(step="embed", ...), Call(step="answer", ...)]
"""
import logging
import os
import queue
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass

import openai
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

log = logging.getLogger("docintel")

QUESTION_S = 40  # every call of one question together; the other 5 of the 45 are for the database and the network
TIMEOUT_S = 30  # one attempt
MAX_RETRIES = 1
RETRY_WAIT_S = 0.5  # when OpenAI doesn't say how long to wait

# max_retries=0: the library's own retry knows nothing of the time left, and retries an account without credits
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=TIMEOUT_S, max_retries=0)
# The library imports these two on first use. A question uses them from two threads at once, and Python can stop one of
# two threads importing the same package as deadlocked.
client.chat.completions, client.embeddings

NO_CREDITS = {"credit_balance_exhausted", "insufficient_quota"}


class Unavailable(Exception):
    """OpenAI didn't answer, and it isn't a bug here. cause is what went wrong, for the log."""

    def __init__(self, cause: str):
        super().__init__(cause)
        self.cause = cause


_deadline: ContextVar[float | None] = ContextVar("openai_deadline", default=None)


async def question_clock():
    """A route dependency. Declared on the route, it runs before the others, so waiting for a thread or a database
    connection counts too. It has to be async: a value set in a worker thread doesn't reach the route."""
    _deadline.set(time.monotonic() + QUESTION_S)


@contextmanager
def time_limit(seconds: float | None):
    """The same limit for a block. None lifts it: a background task started by a question inherits its clock."""
    token = _deadline.set(None if seconds is None else time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


# US$ per 1M tokens as (input, cached input, output). Standard tier, short context.
# https://developers.openai.com/api/docs/pricing, read 24 Dec 2026.
PRICES = {
    "text-embedding-3-small": (0.02, 0.02, 0.0),
    "gpt-4o": (2.50, 1.25, 10.00),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6.2-sol": (2.00, 0.10, 10.00),
}
# A token written to the cache costs this many times the input price, at the default 30 minutes of retention. Models
# before gpt-5.6 don't charge for it. https://developers.openai.com/api/docs/guides/prompt-caching, read 24 Dec 2026.
CACHE_WRITE = {"gpt-6-luna": 1.25, "gpt-6.1-terra": 1.25, "gpt-6.2-sol": 1.25}


def cost_usd(model: str, tokens_in: int, tokens_cached: int, tokens_out: int, *, tokens_written: int = 0) -> float:
    """tokens_in includes the cached and the written ones, as OpenAI reports it. Without tokens_written the charge for
    writing isn't in the result: eval/judge.py adds it itself. A model with no price raises KeyError: a cost logged
    as 0 would slip past the daily cap."""
    price_in, price_cached, price_out = PRICES[model]
    extra = tokens_written * price_in * (CACHE_WRITE.get(model, 1) - 1)
    return ((tokens_in - tokens_cached) * price_in + tokens_cached * price_cached + tokens_out * price_out + extra) / 1e6


@dataclass
class Call:
    step: str
    model: str
    ms: int
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_written: int = 0  # to the cache
    tokens_out: int = 0
    cost_usd: float = 0.0
    error: str | None = None  # the exception's class name, or Unavailable's cause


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


def _time_left() -> float:
    deadline = _deadline.get()
    return float("inf") if deadline is None else deadline - time.monotonic()


def _within(seconds: float, send):
    """send(seconds) in a thread, waited for at most that long. The library's timeout is per read, so a server that
    sends a byte now and then would never reach it."""
    done = queue.SimpleQueue()

    def run():
        try:
            done.put((send(seconds), None))
        except BaseException as e:
            done.put((None, e))

    threading.Thread(target=copy_context().run, args=(run,), daemon=True).start()
    try:
        response, error = done.get(timeout=seconds)
    except queue.Empty:
        raise Unavailable("APITimeoutError") from None
    if error:
        raise error
    return response


def _outage(e: Exception) -> str | None:
    """What to call e in the log if it's OpenAI's trouble or the account's. None for anything else: a request
    OpenAI rejects (400, 404, 422) is a bug here."""
    if isinstance(e, Unavailable):
        return e.cause
    if isinstance(e, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return e.code or type(e).__name__  # e.g. invalid_api_key
    if isinstance(e, openai.RateLimitError):
        return next((name for name in (e.code, e.type) if name in NO_CREDITS), type(e).__name__)
    if isinstance(e, openai.APIConnectionError):  # a timeout is one of these
        return type(e).__name__
    if isinstance(e, openai.APIStatusError) and (e.status_code >= 500 or e.status_code in (408, 409)):
        return type(e).__name__
    return None


def _retry_wait(e: Exception) -> float:
    try:
        return max(0.0, float(e.response.headers["retry-after"]))
    except (AttributeError, KeyError, ValueError):
        return RETRY_WAIT_S


def _with_retries(step: str, send):
    for attempt in range(MAX_RETRIES + 1):
        left = _time_left()
        if left <= 0:
            log.error("openai %s: not sent, the question's time is used up", step)
            raise Unavailable("no_time_left")
        try:
            return _within(min(TIMEOUT_S, left), send)
        except Exception as e:
            cause = _outage(e)
            if cause is None:
                raise
            # never the exception's own text: for a rejected key it quotes part of the key
            log.error("openai %s: %s (status %s, attempt %d)", step, cause, getattr(e, "status_code", None), attempt + 1)
            refused = cause in NO_CREDITS or isinstance(e, (openai.AuthenticationError, openai.PermissionDeniedError))
            wait = _retry_wait(e)
            if refused or attempt == MAX_RETRIES or wait > TIMEOUT_S or wait >= _time_left():
                raise Unavailable(cause) from e
            time.sleep(wait)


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
        details = getattr(usage, "prompt_tokens_details", None)
        call.tokens_cached = getattr(details, "cached_tokens", 0) or 0
        call.tokens_written = getattr(details, "cache_write_tokens", 0) or 0
        call.cost_usd = cost_usd(model, call.tokens_in, call.tokens_cached, call.tokens_out,
                                 tokens_written=call.tokens_written)
        return response
    except Exception as e:
        call.error = e.cause if isinstance(e, Unavailable) else type(e).__name__
        raise
    finally:
        call.ms = round((time.perf_counter() - start) * 1000)
        calls = _calls.get()
        if calls is not None:
            calls.append(call)


def embed(texts: list[str], *, step: str = "embed", model: str = "text-embedding-3-small") -> list[list[float]]:
    """One vector per text, in order."""
    response = _recorded(step, model, lambda: _with_retries(
        step, lambda seconds: client.embeddings.create(input=texts, model=model, timeout=seconds)))
    return [d.embedding for d in response.data]


def chat(messages: list[dict], *, step: str, model: str, **options) -> str:
    """options go straight to chat.completions.create (temperature, response_format, ...)."""
    response = _recorded(step, model, lambda: _with_retries(
        step, lambda seconds: client.chat.completions.create(
            model=model, messages=messages, timeout=seconds, **options)))
    return response.choices[0].message.content
