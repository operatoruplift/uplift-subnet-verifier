import json
import urllib.error
import urllib.request
from typing import Protocol

from uplift_verifier.errors import SubnetError, SubnetTimeout


class Transport(Protocol):
    def post(
        self, url: str, body: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]: ...

    def get(
        self, url: str, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]: ...


class UrllibTransport:
    def post(
        self, url: str, body: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        return _open(request, timeout)

    def get(
        self, url: str, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(url, headers=headers, method="GET")
        return _open(request, timeout)


def _open(request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read()
        except Exception:
            body = b""
        return exc.code, body
    except TimeoutError as exc:
        raise SubnetTimeout("timed out") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise SubnetTimeout("timed out") from exc
        raise SubnetError(f"network error: {exc.reason}") from exc


def encode_json(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def decode_json(raw: bytes) -> dict:
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SubnetError("response was not json") from exc
    if not isinstance(obj, dict):
        raise SubnetError("response json was not an object")
    return obj


def clip(text: str, limit: int = 180) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."
