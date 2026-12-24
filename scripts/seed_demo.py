"""Upload the demo's documents (data/corpus.csv, demo = yes) to an API as the demo account.

    python scripts/fetch_corpus.py                                     download the PDFs first
    python scripts/seed_demo.py --api http://localhost:8002 --register   the first time
    python scripts/seed_demo.py --api http://localhost:8002 --register-only   the account and no documents
    python scripts/seed_demo.py --api http://localhost:8002              again: uploads only what's missing
    python scripts/seed_demo.py --api http://localhost:8002 --replace    a new copy of each, then the old one goes

DEMO_USER_EMAIL and DEMO_USER_PASSWORD come from the environment. The server needs the same DEMO_USER_EMAIL.
Exits 1 if any document isn't ready at the end.
"""
import argparse
import csv
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_corpus

POLL_S = 3
WAIT_S = 900  # for one document


class Stop(Exception):
    """Nothing more can be done; the message is for the person running this."""


class Api:
    """The demo account's view of the API. Messages name a status, never a reply's text: a 422 quotes the
    password back."""

    def __init__(self, client: httpx.Client, email: str, password: str):
        self.client, self.email, self.password = client, email, password

    def register(self) -> None:
        r = self.client.post("/auth/register", json={"email": self.email, "password": self.password})
        if r.status_code == 400:
            print("the demo account already exists")
        elif r.status_code != 200:
            raise Stop(f"the account was not registered: status {r.status_code}")

    def login(self) -> None:
        r = self.client.post("/auth/login", data={"username": self.email, "password": self.password})
        if r.status_code == 401:
            raise Stop("login refused: wrong password, or no such account yet (--register makes it)")
        if r.status_code != 200:
            raise Stop(f"login failed: status {r.status_code}")
        self.client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    def send(self, method: str, path: str, **kwargs) -> httpx.Response:
        r = self.client.request(method, path, **kwargs)
        if r.status_code == 401:  # a login lasts 30 minutes
            self.login()
            r = self.client.request(method, path, **kwargs)
        r.raise_for_status()
        return r

    def documents(self, filename: str) -> list[dict]:
        """Oldest first."""
        found = [d for d in self.send("GET", "/documents").json() if d["filename"] == filename]
        return sorted(found, key=lambda d: d["id"])

    def upload(self, filename: str, data: bytes) -> int:
        files = {"file": (filename, data, "application/pdf")}
        return self.send("POST", "/documents/upload", files=files).json()["id"]

    def wait(self, doc_id: int) -> str:
        """Its status once it's completed or failed, or "processing" if WAIT_S runs out."""
        end = time.monotonic() + WAIT_S
        while True:
            try:
                status = self.send("GET", f"/documents/{doc_id}/status").json()["status"]
            except httpx.TransportError:
                status = "processing"  # a dropped connection says nothing about the document
            if status != "processing" or time.monotonic() >= end:
                return status
            time.sleep(POLL_S)


def seed_one(api: Api, filename: str, data: bytes, replace: bool) -> tuple[bool, str]:
    """Is it ready, and what was done. Nothing is deleted until a newer copy is ready."""
    existing = api.documents(filename)
    if not replace:
        if any(d["status"] == "completed" for d in existing):
            return True, "already uploaded"
        for doc in existing:
            if doc["status"] == "processing" and api.wait(doc["id"]) == "completed":
                return True, "already uploading, now ready"

    status = api.wait(api.upload(filename, data))
    if status != "completed":
        kept = "; the old copy is still in use" if any(d["status"] == "completed" for d in existing) else ""
        return False, ("failed" if status == "failed" else f"still {status} after {WAIT_S} s") + kept
    for doc in existing:
        try:
            api.send("DELETE", f"/documents/{doc['id']}")
        except httpx.HTTPError as e:
            return False, f"new copy ready, but an old one was not deleted ({type(e).__name__}): run --replace again"
    return True, "replaced" if existing else "uploaded"


def seed(api: Api, rows: list[dict], replace: bool) -> int:
    results = []
    for row in rows:
        print(f"{row['id']} ...", flush=True)
        problem = fetch_corpus.fetch(row, check_only=True)
        if problem:
            results.append((row["id"], False, f"{problem}; run scripts/fetch_corpus.py"))
            continue
        filename = f"{row['id']}.pdf"
        try:
            ok, what = seed_one(api, filename, (fetch_corpus.PDFS / filename).read_bytes(), replace)
        except httpx.HTTPStatusError as e:
            ok, what = False, f"status {e.response.status_code}"
        except httpx.HTTPError as e:
            ok, what = False, f"no answer from the API ({type(e).__name__})"
        results.append((row["id"], ok, what))

    print()
    for name, ok, what in results:
        print(f"{name:<11} {'ready' if ok else 'NOT READY':<10} {what}")
    ready = sum(ok for _, ok, _ in results)
    print(f"{ready} of {len(results)} ready")
    warn_if_not_listed(api, [name for name, ok, _ in results if ok])
    return 0 if ready == len(results) else 1


def warn_if_not_listed(api: Api, ready: list[str]) -> None:
    try:
        r = api.client.get("/demo/documents")
        missing = set(ready) - {d["id"] for d in r.json()} if r.status_code == 200 else set(ready)
    except httpx.HTTPError:
        missing = set(ready)
    if missing:
        print(f"but /demo/documents doesn't list {', '.join(sorted(missing))}: is DEMO_USER_EMAIL set on the server?")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="the API's address")
    parser.add_argument("--register", action="store_true", help="make the demo account first")
    parser.add_argument("--register-only", action="store_true", help="make the account, check that its password works, stop")
    parser.add_argument("--replace", action="store_true", help="upload a new copy of what's already there")
    args = parser.parse_args()

    url = urlsplit(args.api)
    if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1"):
        parser.error("--api must be https:// unless it's this machine: the password goes over it")
    email, password = os.getenv("DEMO_USER_EMAIL"), os.getenv("DEMO_USER_PASSWORD")
    if not email or not password:
        parser.error("set DEMO_USER_EMAIL and DEMO_USER_PASSWORD")

    with open(fetch_corpus.CORPUS, encoding="utf-8", newline="") as f:
        rows = [row for row in csv.DictReader(f) if row["demo"] == "yes"]
    try:
        with httpx.Client(base_url=args.api.rstrip("/"), timeout=60) as client:
            api = Api(client, email, password)
            if args.register or args.register_only:
                api.register()
            api.login()
            if args.register_only:
                print("the account is yours: its password works")
                return 0
            return seed(api, rows, args.replace)
    except Stop as e:
        print(f"stopped: {e}")
    except httpx.HTTPError as e:
        print(f"stopped: no answer from the API ({type(e).__name__})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
