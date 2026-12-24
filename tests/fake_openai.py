"""A local stand-in for OpenAI's API, for tests that run the scoring scripts as their own process."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OUT_OF_CREDITS = {"error": {"message": "no credits", "type": "insufficient_quota", "code": "credit_balance_exhausted"}}


class FakeOpenAI:
    """Each request is kept in .requests as (path, body). While .fail is set, it's sent as (status, body) to every
    request whose path ends with .fail_path."""

    def __init__(self):
        self.requests, self.fail, self.fail_path = [], None, ""
        self.answer, self.verdict = "Motorcycling is excluded [1].", "{}"
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, body))
                failing = outer.fail and self.path.endswith(outer.fail_path)
                status, reply = outer.fail if failing else (200, outer.reply(self.path, body))
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def count(self, path):
        return sum(p.endswith(path) for p, _ in self.requests)

    def reply(self, path, body):
        if path.endswith("/embeddings"):
            return {"object": "list", "model": body["model"], "usage": {"prompt_tokens": 10, "total_tokens": 10},
                    "data": [{"object": "embedding", "index": i, "embedding": [0.1] * 1536}
                             for i, _ in enumerate(body["input"])]}
        if path.endswith("/chat/completions"):
            content = self.answer
            if "response_format" in body:  # the baseline asks for plain text
                content = json.dumps({"checks": [], "outcome": "answered", "nearest": [1],
                                      "answer": [{"text": self.answer, "passages": [1]}]})
            return {"id": "c", "object": "chat.completion", "created": 0, "model": body["model"],
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100}}
        verdict = self.verdict(body) if callable(self.verdict) else self.verdict
        return {"id": "r", "object": "response", "created_at": 0, "model": body["model"], "status": "completed",
                "output": [{"type": "message", "id": "m", "role": "assistant", "status": "completed",
                            "content": [{"type": "output_text", "text": verdict, "annotations": []}]}],
                "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
                "usage": {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100,
                          "input_tokens_details": {"cached_tokens": 200, "cache_write_tokens": 400},
                          "output_tokens_details": {"reasoning_tokens": 0}}}
