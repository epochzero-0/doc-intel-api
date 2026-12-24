"""Apart from test_mcp.py, whose server runs for the whole file: here the app stops and starts in one process."""
from fastapi.testclient import TestClient

from app import main


def test_the_app_can_stop_and_start_again_and_still_serve_mcp():
    for _ in range(2):
        with TestClient(main.app, base_url="http://localhost") as client:
            r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                            headers={"Accept": "application/json, text/event-stream"})
            assert {t["name"] for t in r.json()["result"]["tools"]} == {"list_documents", "search_document"}
