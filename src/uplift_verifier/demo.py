"""local console: a photo review, then the validator epoch."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from uplift_verifier.images import sample_png
from uplift_verifier.incentive.market import run_scripted_market
from uplift_verifier.incentive.scoring import score_verdict
from uplift_verifier.service import ReviewService

MAX_BODY = 8_000_000
PAGE_PATH = Path(__file__).with_name("page.html")


def health(service: ReviewService) -> dict:
    settings = service.settings
    return {
        "service": "uplift-subnet-verifier",
        "mode": settings.mode,
        "chutes": {
            "netuid": 64,
            "live": service.chutes.live,
            "model": settings.chutes_model,
        },
        "yugos": {
            "netuid": 34,
            "live": service.yugos.live,
            "model": settings.yugos_model,
        },
        "central_configured": settings.central_is_configured(),
        "testnet_netuid": None,
    }


def make_handler(service: ReviewService, page: bytes, sample: bytes):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:
            return

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                self._send(200, "text/html; charset=utf-8", page)
            elif path == "/favicon.ico":
                self._send(204, "image/x-icon", b"")
            elif path == "/api/health":
                self._send(200, "application/json", json.dumps(health(service)).encode())
            elif path == "/api/epoch":
                self._send(200, "application/json", json.dumps(run_scripted_market()).encode())
            elif path == "/sample-proof.png":
                self._send(200, "image/png", sample)
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found")

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/epoch":
                self._send(200, "application/json", json.dumps(run_scripted_market()).encode())
                return
            if path not in {"/api/review", "/api/score"}:
                self._send(404, "application/json", b'{"error":"not found"}')
                return
            data = self._read_json()
            if data is None:
                return
            try:
                if path == "/api/score":
                    result = _score(data)
                else:
                    result = _review(service, data)
            except ValueError as exc:
                self._send(400, "application/json", json.dumps({"error": str(exc)}).encode())
                return
            self._send(200, "application/json", json.dumps(result).encode())

        def _read_json(self) -> dict | None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length < 0 or length > MAX_BODY:
                self._send(413, "application/json", b'{"error":"upload is too large"}')
                return None
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, "application/json", b'{"error":"body must be json"}')
                return None
            if not isinstance(data, dict):
                self._send(400, "application/json", b'{"error":"body must be an object"}')
                return None
            return data

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def _review(service: ReviewService, data: dict) -> dict:
    image = _decode_image(data.get("image_base64", ""))
    rules = data.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")
    return service.review(
        image=image,
        goal=str(data.get("goal", "")),
        rules=[str(rule) for rule in rules],
        force_timeout=_flag(data.get("force_timeout")),
        use_fixture=_flag(data.get("use_fixture")),
    )


def _score(data: dict) -> dict:
    checks = data.get("checks", [])
    if not isinstance(checks, list) or len(checks) > 20:
        raise ValueError("checks must be a short list")
    clean: list[str] = []
    for item in checks:
        if not isinstance(item, str) or not item.strip() or len(item) > 300:
            raise ValueError("check is not usable")
        clean.append(item.strip())
    reasoning = data.get("reasoning", "")
    if not isinstance(reasoning, str) or len(reasoning) > 2000:
        raise ValueError("reasoning is not usable")
    return score_verdict(
        outcome=str(data.get("outcome", "")),
        confidence=data.get("confidence"),
        reasoning=reasoning,
        checks=clean,
        label=data.get("label"),
    )


def _flag(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


def _decode_image(value: object) -> bytes:
    import base64

    if not isinstance(value, str) or not value.strip():
        raise ValueError("photo is required")
    payload = value
    if payload.startswith("data:") and "," in payload:
        payload = payload.split(",", 1)[1]
    try:
        return base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise ValueError("photo is not valid base64") from exc


def serve(service: ReviewService, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    page = PAGE_PATH.read_bytes()
    sample = sample_png()
    return ThreadingHTTPServer((host, port), make_handler(service, page, sample))
