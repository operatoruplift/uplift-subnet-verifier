import json

from uplift_verifier.errors import UnusableOutput
from uplift_verifier.hashing import sha256_hex
from uplift_verifier.images import data_url
from uplift_verifier.parse import message_text


def completion_body(
    *,
    model: str,
    messages: list,
    max_tokens: int,
    json_mode: bool,
) -> dict:
    body: dict = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    return body


def mock_completion(*, model: str, content: str, completion_id: str) -> bytes:
    payload = {
        "id": completion_id,
        "object": "chat.completion",
        "created": 0,
        "model": model,
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def assistant_text(raw: bytes) -> tuple[dict, str]:
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UnusableOutput("response was not json") from exc
    if not isinstance(payload, dict):
        raise UnusableOutput("response json was not an object")
    return payload, message_text(payload)


def bearer(key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def image_message(system: str, user_text: str, image: bytes, mime: str) -> list:
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": data_url(image, mime)}},
            ],
        },
    ]


def text_message(system: str, user_text: str) -> list:
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user_text},
    ]


def short_hash(image: bytes) -> str:
    return sha256_hex(image)[:12]
