"""Vercel serverless endpoint for the live demo.

Reuses the exact same checker as the CLI — one source of truth, no
duplicated logic in JavaScript. POST {"reference": ..., "answer": ...}
and get the report JSON back.
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from grounded.checker import check  # noqa: E402

MAX_CHARS = 20_000
MAX_BODY_BYTES = 64 * 1024


def evaluate(payload: object) -> tuple[int, dict]:
    """Validate the request payload and run the checker."""
    if not isinstance(payload, dict):
        return 400, {"error": "Request body must be a JSON object."}
    reference = payload.get("reference")
    answer = payload.get("answer")
    if not isinstance(reference, str) or not isinstance(answer, str):
        return 400, {"error": "Both 'reference' and 'answer' must be strings."}
    if len(reference) > MAX_CHARS or len(answer) > MAX_CHARS:
        return 400, {"error": f"Keep each text under {MAX_CHARS} characters."}
    if not answer.strip():
        return 400, {"error": "The answer is empty — nothing to check."}
    report = check(reference, answer)
    body = report.to_dict()
    body["summary_line"] = report.summary_line()
    return 200, body


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY_BYTES:
            self._send_json(400, {"error": "Request body missing or too large."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return
        status, body = evaluate(payload)
        self._send_json(status, body)

    def do_GET(self) -> None:
        self._send_json(
            405,
            {"error": "POST {\"reference\": ..., \"answer\": ...} to this endpoint."},
        )
