"""pluggable centralized reviewer.

this path is not a subnet. it runs only when subnet 64 times out or returns
a body that is not a verdict.
"""

import json
from typing import Protocol

from uplift_verifier.chat import bearer, completion_body, image_message
from uplift_verifier.chat import assistant_text
from uplift_verifier.errors import SubnetHTTPError
from uplift_verifier.hashing import sha256_hex
from uplift_verifier.http_client import Transport, UrllibTransport, encode_json
from uplift_verifier.parse import parse_verdict_text
from uplift_verifier.prompts import VISION_SYSTEM, vision_user_text


class CentralReviewer(Protocol):
    name: str

    def review(
        self, *, goal: str, rules: list[str], rubric: dict, image: bytes, mime: str
    ) -> tuple[bytes, dict]: ...


class FailClosedReviewer:
    """used when no central endpoint is configured. it always fails."""

    name = "fail-closed"

    def review(
        self, *, goal: str, rules: list[str], rubric: dict, image: bytes, mime: str
    ) -> tuple[bytes, dict]:
        del goal, rules, rubric, image, mime
        verdict = {
            "outcome": "fail",
            "confidence": 0.0,
            "reasoning": (
                "the vision subnet did not return a usable verdict, and no "
                "centralized reviewer is configured."
            ),
        }
        raw = json.dumps(verdict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return raw, verdict


class OpenAICompatibleReviewer:
    """any chat endpoint that accepts the same image message shape as chutes."""

    def __init__(self, settings, transport: Transport | None = None):
        self.settings = settings
        self.transport = transport or UrllibTransport()
        self.name = "openai-compatible"

    def review(
        self, *, goal: str, rules: list[str], rubric: dict, image: bytes, mime: str
    ) -> tuple[bytes, dict]:
        body = completion_body(
            model=self.settings.central_model,
            messages=image_message(
                VISION_SYSTEM,
                vision_user_text(goal, rules, rubric, sha256_hex(image)),
                image,
                mime,
            ),
            max_tokens=700,
            json_mode=False,
        )
        status, raw = self.transport.post(
            f"{self.settings.central_base_url}/chat/completions",
            encode_json(body),
            bearer(self.settings.central_api_key),
            self.settings.central_timeout,
        )
        if status != 200:
            raise SubnetHTTPError(status, raw)
        _payload, text = assistant_text(raw)
        return raw, parse_verdict_text(text)


def reviewer_from_settings(settings, transport: Transport | None = None) -> CentralReviewer:
    if settings.central_is_configured():
        return OpenAICompatibleReviewer(settings, transport)
    return FailClosedReviewer()
