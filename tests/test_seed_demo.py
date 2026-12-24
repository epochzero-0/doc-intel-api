"""scripts/seed_demo.py against the real app, with small made-up PDFs."""
import hashlib
import importlib.util
import sys
from pathlib import Path

import fitz
import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.database import SessionLocal
from app.models import Document

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "seed_demo.py"
spec = importlib.util.spec_from_file_location("seed_demo", SCRIPT)
sd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sd)

EMAIL, PASSWORD = "demo@example.com", "hunter2-hunter2"


@pytest.fixture
def rows(tmp_path, monkeypatch):
    """Two documents, their files, and a corpus.csv that also lists one that isn't in the demo."""
    monkeypatch.setattr(sd.fetch_corpus, "PDFS", tmp_path)
    monkeypatch.setattr(sd.fetch_corpus, "CORPUS", tmp_path / "corpus.csv")
    monkeypatch.setattr(sd, "POLL_S", 0)
    monkeypatch.setenv("DEMO_USER_EMAIL", EMAIL)
    monkeypatch.setenv("DEMO_USER_PASSWORD", PASSWORD)
    made = []
    for name in ("singtel", "etiqa"):
        with fitz.open() as doc:
            doc.new_page().insert_text((72, 72), f"The {name} rules.")
            data = doc.tobytes()
        (tmp_path / f"{name}.pdf").write_bytes(data)
        made.append({"id": name, "demo": "yes", "pages": "1", "sha256": hashlib.sha256(data).hexdigest()})
    lines = [",".join(r.values()) for r in made] + ["p463,no,1,x"]
    (tmp_path / "corpus.csv").write_text("\n".join(["id,demo,pages,sha256", *lines]), encoding="utf-8")
    return made


@pytest.fixture
def run(rows, monkeypatch, capsys):
    """Runs the script's main(), with its HTTP client pointed at the app. Returns the exit code and the output."""
    def start(*options):
        monkeypatch.setattr(sd.httpx, "Client", lambda **_: TestClient(main.app))
        monkeypatch.setattr(sys, "argv", ["seed_demo.py", "--api", "http://localhost", *options])
        code = sd.main()
        out = capsys.readouterr().out
        assert EMAIL not in out and PASSWORD not in out
        return code, out
    return start


def stored():
    with SessionLocal() as db:
        return [(d.id, d.filename, d.status) for d in db.query(Document).order_by(Document.id)]


def set_status(doc_id, status):
    with SessionLocal() as db:
        db.get(Document, doc_id).status = status
        db.commit()


def test_the_first_run_registers_and_uploads_the_demo_documents(run, client):
    code, out = run("--register")
    assert code == 0 and "2 of 2 ready" in out and "doesn't list" not in out
    assert [(name, status) for _, name, status in stored()] == [
        ("singtel.pdf", "completed"), ("etiqa.pdf", "completed")]


def test_register_only_makes_the_account_and_uploads_nothing(run):
    code, out = run("--register-only")
    assert code == 0 and "the account is yours" in out and stored() == []
    assert run("--register-only")[0] == 0  # again is fine
    code, out = run()
    assert code == 0 and "2 of 2 ready" in out


def test_register_only_fails_if_someone_else_has_the_account(run, client):
    client.post("/auth/register", json={"email": EMAIL, "password": "someone-elses"})
    code, out = run("--register-only")
    assert code == 1 and "login refused" in out and "is yours" not in out


def test_without_register_no_account_is_made(run, client):
    code, out = run()
    assert code == 1 and "--register" in out
    assert client.post("/auth/login", data={"username": EMAIL, "password": PASSWORD}).status_code == 401


def test_a_second_run_uploads_nothing(run):
    run("--register")
    before = stored()
    code, out = run("--register")
    assert (code, stored()) == (0, before) and out.count("already uploaded") == 2


def test_only_a_missing_or_failed_one_is_uploaded_again(run):
    run("--register")
    first, second = stored()
    set_status(first[0], "failed")
    assert run()[0] == 0
    kept, new = stored()
    assert kept == second and new[1:] == ("singtel.pdf", "completed")


def test_replace_deletes_the_old_copy_only_once_the_new_one_is_ready(run, monkeypatch):
    run("--register")
    old = [d[0] for d in stored()]
    events = []
    real = sd.Api.send

    def send(self, method, path, **kwargs):
        r = real(self, method, path, **kwargs)
        if method == "DELETE" or path.endswith("/status"):
            events.append(method if method == "DELETE" else r.json()["status"])
        return r
    monkeypatch.setattr(sd.Api, "send", send)

    assert run("--replace")[0] == 0
    assert events == ["completed", "DELETE"] * 2
    assert len(stored()) == 2 and not set(old) & {d[0] for d in stored()}


def test_a_replacement_that_fails_keeps_the_old_copy(run, monkeypatch):
    run("--register")
    before = stored()

    def fail(text):
        raise RuntimeError("no embedding")
    monkeypatch.setattr(main, "get_embeddings", fail)
    code, out = run("--replace")
    assert code == 1 and "0 of 2 ready" in out and "the old copy is still in use" in out
    assert stored()[:2] == before


def test_one_failure_does_not_stop_the_rest(run, rows, tmp_path):
    (tmp_path / "singtel.pdf").write_bytes(b"%PDF changed")
    code, out = run("--register")
    assert code == 1 and "1 of 2 ready" in out and "hash is" in out
    assert [d[1] for d in stored()] == ["etiqa.pdf"]


def test_one_still_being_read_is_waited_for_not_uploaded_twice(run, monkeypatch):
    run("--register")
    before = stored()
    set_status(before[0][0], "processing")
    monkeypatch.setattr(sd.time, "sleep", lambda _: set_status(before[0][0], "completed"))
    code, out = run()
    assert (code, stored()) == (0, before) and "already uploading" in out


def test_one_that_never_finishes_is_reported(run, monkeypatch):
    monkeypatch.setattr(sd, "WAIT_S", 0)
    monkeypatch.setattr(main, "process_document_task", lambda *_: None)
    code, out = run("--register")
    assert code == 1 and "still processing" in out


def test_an_expired_login_is_renewed(run, monkeypatch):
    real = sd.Api.login
    logins = []

    def login(self):
        real(self)
        logins.append(1)
        if len(logins) == 1:
            self.client.headers["Authorization"] = "Bearer expired"
    monkeypatch.setattr(sd.Api, "login", login)
    assert run("--register")[0] == 0 and len(logins) == 2


def test_a_server_without_the_demo_email_gets_a_warning(run, monkeypatch):
    monkeypatch.setattr("app.demo.demo_documents", lambda db: (None, {}))
    code, out = run("--register")
    assert code == 0 and "is DEMO_USER_EMAIL set on the server?" in out


def test_a_refused_registration_does_not_print_the_reply(run, monkeypatch):
    monkeypatch.setenv("DEMO_USER_EMAIL", "not-an-email")
    code, out = run("--register")
    assert code == 1 and "status 422" in out and "not-an-email" not in out


@pytest.mark.parametrize("api, email", [("http://api.example.com", EMAIL), ("http://localhost", "")])
def test_plain_http_to_another_machine_or_no_email_is_refused(rows, monkeypatch, capsys, api, email):
    monkeypatch.setenv("DEMO_USER_EMAIL", email)
    monkeypatch.setattr(sys, "argv", ["seed_demo.py", "--api", api])
    with pytest.raises(SystemExit):
        sd.main()
    assert PASSWORD not in capsys.readouterr().err


def test_an_api_that_is_down_is_reported(rows, monkeypatch, capsys):
    def refuse(request):
        raise httpx.ConnectError("refused")
    real = httpx.Client
    monkeypatch.setattr(
        sd.httpx, "Client", lambda **_: real(base_url="http://localhost", transport=httpx.MockTransport(refuse)))
    monkeypatch.setattr(sys, "argv", ["seed_demo.py", "--api", "http://localhost"])
    assert sd.main() == 1 and "no answer from the API (ConnectError)" in capsys.readouterr().out
