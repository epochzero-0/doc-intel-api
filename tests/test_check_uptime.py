"""scripts/check_uptime.py against a small server on this machine."""
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_uptime", ROOT / "scripts" / "check_uptime.py")
uptime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uptime)


def stats(questions, errors):
    return json.dumps({"days": 1, "last_hour": {"questions": questions, "errors": errors}})


@pytest.fixture
def run(monkeypatch):
    """Runs the script against these replies, a (status, body) list for each path. The last one repeats."""
    monkeypatch.setattr(uptime, "WAIT_S", 0)
    servers = []

    def start(health, stats_replies):
        replies = {"/": list(health), "/stats": list(stats_replies)}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                queue = replies[self.path.partition("?")[0]]
                status, body = queue.pop(0) if len(queue) > 1 else queue[0]
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body.encode())

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setenv("API_URL", f"http://127.0.0.1:{server.server_port}/")
        return uptime.main()

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


UP = [(200, "{}")]


@pytest.mark.parametrize("questions, errors, code", [
    (0, 0, 0), (4, 4, 0),      # too few to judge
    (5, 1, 0), (5, 2, 1),      # exactly 1 in 5 passes
    (10, 2, 0), (10, 3, 1), (100, 20, 0), (100, 21, 1)])
def test_more_than_one_error_in_five_fails(run, questions, errors, code):
    assert run(UP, [(200, stats(questions, errors))]) == code


def test_an_api_without_stats_passes_and_says_so(run, capsys):
    assert run(UP, [(404, "")]) == 0
    assert "not deployed" in capsys.readouterr().out


def test_a_health_check_that_recovers_passes(run):
    assert run([(502, ""), (502, ""), (200, "{}")], [(200, stats(0, 0))]) == 0


def test_a_health_check_that_never_answers_fails(run, capsys):
    assert run([(502, "")], [(200, stats(0, 0))]) == 1
    assert capsys.readouterr().out.count("attempt") == uptime.TRIES


@pytest.mark.parametrize("reply", [(500, ""), (200, "<html>"), (200, "[]"), (200, "{}"), (200, '{"last_hour": null}')])
def test_stats_that_cannot_be_read_fails(run, reply):
    assert run(UP, [reply]) == 1


@pytest.mark.parametrize("url", ["", "not a url", "http://127.0.0.1:1"])
def test_no_api_to_ask_fails(monkeypatch, url):
    monkeypatch.setattr(uptime, "WAIT_S", 0)
    monkeypatch.setattr(uptime, "TRIES", 1)
    monkeypatch.setenv("API_URL", url)
    assert uptime.main() == 1


def test_the_workflow_has_no_secrets_and_can_only_read():
    workflow = (ROOT / ".github" / "workflows" / "uptime.yml").read_text(encoding="utf-8")
    assert "permissions:\n  contents: read\n" in workflow
    assert "secrets." not in workflow and "write" not in workflow
