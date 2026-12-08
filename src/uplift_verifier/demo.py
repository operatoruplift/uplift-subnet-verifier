"""local page: upload a photo, read the scored round."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from uplift_verifier.images import sample_png
from uplift_verifier.service import ReviewService

MAX_BODY = 8_000_000
PAGE_PATH = Path(__file__).with_name("page.html")


def health(service: ReviewService) -> dict:
    settings = service.settings
    return {
        "service": "uplift-subnet-verifier",
        "mode": settings.mode,
        "mechanism": "uplift-proof-v1",
        "weights_on_chain": False,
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
            elif path == "/sample-proof.png":
                self._send(200, "image/png", sample)
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found")

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path != "/api/review":
                self._send(404, "application/json", b'{"error":"not found"}')
                return
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length < 0 or length > MAX_BODY:
                self._send(413, "application/json", b'{"error":"upload is too large"}')
                return
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, "application/json", b'{"error":"body must be json"}')
                return
            if not isinstance(data, dict):
                self._send(400, "application/json", b'{"error":"body must be an object"}')
                return
            try:
                image = _decode_image(data.get("image_base64", ""))
                rules = data.get("rules", [])
                if not isinstance(rules, list):
                    raise ValueError("rules must be a list")
                result = service.review(
                    image=image,
                    goal=str(data.get("goal", "")),
                    rules=[str(rule) for rule in rules],
                    force_timeout=bool(data.get("force_timeout")),
                    use_fixture=bool(data.get("use_fixture")),
                )
            except ValueError as exc:
                payload = json.dumps({"error": str(exc)}).encode()
                self._send(400, "application/json", payload)
                return
            self._send(200, "application/json", json.dumps(result).encode())

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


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
    server = ThreadingHTTPServer((host, port), make_handler(service, page, sample))
    return server
