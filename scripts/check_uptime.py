"""Is the API up, and is it answering? .github/workflows/uptime.yml runs this every hour; it needs only Python.

    API_URL=https://... python scripts/check_uptime.py

Exits 1 if the health check or /stats fails every try, or if more than 1 in 5 of the last hour's questions errored.
"""
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request

TRIES = 5
WAIT_S = 10
MIN_QUESTIONS = 5  # with fewer, one error would be over the limit
HEADERS = {"User-Agent": "docintel-uptime"}


def get(url: str) -> tuple[int, str]:
    """The status and the body. Status 0 means no answer."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=20) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (OSError, ValueError, http.client.HTTPException) as e:  # ValueError: not a web address
        return 0, f"no answer, {e!r}"


def get_until(url: str, accepted: set[int]) -> tuple[int, str]:
    for attempt in range(1, TRIES + 1):
        status, body = get(url)
        print(f"{url} attempt {attempt}: {status or body}")
        if status in accepted or attempt == TRIES:
            return status, body
        time.sleep(WAIT_S)


def judge(status: int, body: str) -> tuple[bool, str]:
    """What /stats says about the last hour: is it fine, and why."""
    if status == 404:
        return True, "/stats is not deployed on this API yet, so only the health check counts"
    if status != 200:
        return False, "/stats doesn't answer"
    try:
        last_hour = json.loads(body)["last_hour"]
        questions, errors = int(last_hour["questions"]), int(last_hour["errors"])
    except (ValueError, KeyError, TypeError):
        return False, "/stats answered with something other than the expected JSON"
    said = f"{errors} of the last hour's {questions} questions errored"
    if questions < MIN_QUESTIONS:
        return True, f"{said}; too few to judge"
    return errors * 5 <= questions, said


def main() -> int:
    api = os.environ.get("API_URL", "").strip().rstrip("/")
    if not api:
        print("FAILED: API_URL is not set")
        return 1
    status, _ = get_until(f"{api}/", {200})
    if status != 200:
        print("FAILED: the health check doesn't answer")
        return 1
    ok, why = judge(*get_until(f"{api}/stats?days=1", {200, 404}))
    print(f"{'ok' if ok else 'FAILED'}: {why}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
