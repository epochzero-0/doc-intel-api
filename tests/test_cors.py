"""Which sites a browser lets read this API, and that an error is readable too."""
import pytest
from fastapi.testclient import TestClient

from app import chat, limits, main
from app.openai_client import Unavailable
from tests.test_demo import QUERY, ask, demo_headers, singtel  # noqa: F401

SITE = "https://doc-intel-api.vercel.app"
REFUSED = "https://example.org"


@pytest.fixture
def browser():
    """Gets the 500 a browser would, where the usual client raises the exception."""
    return TestClient(main.app, raise_server_exceptions=False)


def failing(error):
    def generate_answer(query, chunks):
        raise error
    return generate_answer


@pytest.fixture(params=[200, 404, 422, 429, 500, 503])
def response_with(request, browser, singtel, monkeypatch):  # noqa: F811
    def send(origin):
        if request.param == 429:
            monkeypatch.setattr(limits, "QUESTIONS_PER_DAY", 0)
        if request.param in (500, 503):
            error = RuntimeError("private detail") if request.param == 500 else Unavailable("APITimeoutError")
            monkeypatch.setattr(chat, "generate_answer", failing(error))
        r = ask(browser, document="nope" if request.param == 404 else "singtel",
                query="" if request.param == 422 else QUERY, Origin=origin)
        assert r.status_code == request.param
        assert "private detail" not in r.text
        assert request.param == 200 or r.json()["detail"]
        return r
    return send


def test_an_allowed_site_can_read_every_status(response_with):
    headers = response_with(SITE).headers
    assert headers.get_list("access-control-allow-origin") == [SITE]
    assert "origin" in headers["vary"].lower()


def test_another_site_can_read_none_of_them(response_with):
    assert "access-control-allow-origin" not in response_with(REFUSED).headers


@pytest.mark.parametrize("origin, status", [
    (SITE, 200), ("http://localhost:3000", 200), ("http://localhost:5173", 200),
    (REFUSED, 400), (SITE + ".example.org", 400), ("http://doc-intel-api.vercel.app", 400), ("null", 400)])
def test_the_browsers_check_before_a_question(browser, origin, status):
    r = browser.options("/documents/chat", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type"})
    assert r.status_code == status
    assert r.headers.get("access-control-allow-origin") == (origin if status == 200 else None)


@pytest.mark.parametrize("value", [None, "", " ", " , "])
def test_unset_or_blank_means_the_live_site_and_localhost(value):
    assert main.allowed_origins(value) == [SITE, "http://localhost:3000", "http://localhost:5173"]


def test_a_list_replaces_the_default():
    assert main.allowed_origins(" https://a.example/ ,https://b.example") == ["https://a.example", "https://b.example"]
