"""small local page: upload a photo, read the verdict."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from uplift_verifier.images import sample_png
from uplift_verifier.service import ReviewService

MAX_BODY = 8_000_000

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>uplift subnet verifier</title>
<style>
  :root { color-scheme: light; }
  body { margin: 0; background: #f3f0e8; color: #1c1915; font-family: Georgia, "Iowan Old Style", serif; }
  main { max-width: 760px; margin: 0 auto; padding: 28px 18px 72px; }
  h1 { font-weight: 500; font-size: 1.9rem; margin-bottom: 0.3rem; }
  p, li, label, button, .out { font-family: "Segoe UI", sans-serif; }
  .lede { font-size: 1.02rem; line-height: 1.45; }
  form, .card { background: #fffdf8; border: 1px solid #e3dccf; border-radius: 14px; padding: 16px; margin-top: 16px; }
  label { display: block; margin-top: 12px; font-size: 0.92rem; }
  input[type=text], textarea, input[type=file] { width: 100%; box-sizing: border-box; margin-top: 4px; }
  input[type=text], textarea { padding: 8px; border: 1px solid #d7d0c3; border-radius: 8px; font: 1rem sans-serif; }
  textarea { min-height: 88px; }
  .row { display: flex; gap: 16px; flex-wrap: wrap; margin-top: 12px; }
  button { margin-top: 16px; background: #1c1915; color: #fff; border: 0; border-radius: 999px; padding: 10px 16px; font-size: 0.95rem; cursor: pointer; }
  button.secondary { background: transparent; color: #1c1915; border: 1px solid #1c1915; }
  .banner { background: #fff4cc; border: 1px solid #e6d48a; border-radius: 8px; padding: 8px 10px; }
  .pass { color: #0d6b3d; font-weight: 650; }
  .fail { color: #8c2f2f; font-weight: 650; }
  .mono { font-family: ui-monospace, monospace; font-size: 0.82rem; word-break: break-all; }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  td { border-top: 1px solid #eee6d8; padding: 6px 4px; vertical-align: top; }
  .error { color: #8c2f2f; }
</style>
</head>
<body>
<main>
  <h1>uplift subnet verifier</h1>
  <p class="lede">send a goal photo and its rules. subnet 34 writes a rubric. subnet 64 looks at the photo. if that call times out or the answer cannot be read, a centralized reviewer takes over.</p>
  <form id="form">
    <label>photo
      <input id="photo" type="file" accept="image/jpeg,image/png,image/gif,image/webp">
    </label>
    <button class="secondary" id="sample" type="button">use the sample image</button>
    <label>goal
      <input id="goal" type="text" value="morning run" maxlength="200">
    </label>
    <label>rules, one per line
      <textarea id="rules">the person is outside
shoes are visible</textarea>
    </label>
    <div class="row">
      <label><input id="timeout" type="checkbox"> simulate a subnet timeout</label>
      <label><input id="fixture" type="checkbox"> use the sample subnet answer</label>
    </div>
    <button type="submit">review</button>
    <p id="status"></p>
  </form>
  <section id="result" class="card" hidden>
    <div id="banner" class="banner" hidden></div>
    <h2 id="outcome"></h2>
    <p id="reasoning"></p>
    <p>confidence <span id="confidence" class="mono"></span></p>
    <p>path <span id="path" class="mono"></span></p>
    <p>answered by <span id="who" class="mono"></span></p>
    <p>response sha256</p>
    <p id="response-hash" class="mono"></p>
    <p>verdict sha256</p>
    <p id="verdict-hash" class="mono"></p>
    <h3>rubric</h3>
    <ul id="checks"></ul>
    <h3>attempts</h3>
    <table id="attempts"></table>
  </section>
</main>
<script>
const form = document.querySelector("#form");
const status = document.querySelector("#status");
document.querySelector("#sample").addEventListener("click", async () => {
  status.textContent = "loading sample image";
  const res = await fetch("/sample-proof.png");
  const blob = await res.blob();
  const file = new File([blob], "sample-proof.png", {type: "image/png"});
  const transfer = new DataTransfer();
  transfer.items.add(file);
  document.querySelector("#photo").files = transfer.files;
  status.textContent = "sample image ready. it is a generated picture, not a real proof photo.";
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  status.className = "";
  const file = document.querySelector("#photo").files[0];
  if (!file) {
    status.textContent = "choose a photo first";
    status.className = "error";
    return;
  }
  const rules = document.querySelector("#rules").value.split(/\\n/).map((line) => line.trim()).filter(Boolean);
  status.textContent = "reviewing";
  const image_base64 = await blobToBase64(file);
  const payload = {
    goal: document.querySelector("#goal").value,
    rules,
    image_base64,
    force_timeout: document.querySelector("#timeout").checked,
    use_fixture: document.querySelector("#fixture").checked
  };
  const res = await fetch("/api/review", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)
  });
  const body = await res.json();
  if (!res.ok) {
    status.textContent = body.error || "review failed";
    status.className = "error";
    return;
  }
  status.textContent = "done";
  show(body);
});
function blobToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
function show(body) {
  const result = document.querySelector("#result");
  result.hidden = false;
  const outcome = document.querySelector("#outcome");
  outcome.textContent = body.outcome;
  outcome.className = body.outcome === "pass" ? "pass" : "fail";
  document.querySelector("#reasoning").textContent = body.reasoning;
  document.querySelector("#confidence").textContent = String(body.confidence);
  document.querySelector("#path").textContent = body.path;
  const who = body.answered_by;
  const net = who.netuid === null || who.netuid === undefined ? "none" : String(who.netuid);
  document.querySelector("#who").textContent = who.subnet + " netuid " + net + " model " + (who.model || "none");
  document.querySelector("#response-hash").textContent = who.response_sha256 || "none";
  document.querySelector("#verdict-hash").textContent = body.verdict_sha256;
  const banner = document.querySelector("#banner");
  const notes = {
    mock: "this answer came from the mock client. no subnet saw the photo. add the api keys to call the live subnets.",
    fixture: "this is the sample payload shipped with the demo. it is not a judgment of this photo.",
    fallback: "subnet 64 did not produce a usable verdict (" + (body.fallback_reason || "unknown") + "). the centralized reviewer answered instead.",
    local: "the rubric came from the local copy of your rules."
  };
  if (notes[body.path]) {
    banner.hidden = false;
    banner.textContent = notes[body.path];
  } else if (body.rubric.source === "local") {
    banner.hidden = false;
    banner.textContent = notes.local;
  } else {
    banner.hidden = true;
    banner.textContent = "";
  }
  const checks = document.querySelector("#checks");
  checks.replaceChildren();
  for (const check of body.rubric.checks) {
    const item = document.createElement("li");
    item.textContent = check;
    checks.appendChild(item);
  }
  const table = document.querySelector("#attempts");
  table.replaceChildren();
  for (const attempt of body.attempts) {
    const row = document.createElement("tr");
    const left = document.createElement("td");
    const right = document.createElement("td");
    left.textContent = attempt.role + " " + attempt.subnet + " " + attempt.path + (attempt.ok ? "" : " failed");
    right.textContent = attempt.response_sha256 || attempt.error || "";
    right.className = "mono";
    row.append(left, right);
    table.appendChild(row);
  }
}
</script>
</body>
</html>
"""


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
    page = PAGE.encode("utf-8")
    sample = sample_png()
    server = ThreadingHTTPServer((host, port), make_handler(service, page, sample))
    return server
