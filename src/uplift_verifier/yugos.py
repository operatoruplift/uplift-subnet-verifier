"""subnet 34, yugos. text in, a photo rubric out.

the public api is openai-compatible chat completions at api.yugos.ai.
this client asks only for a rubric. it does not send the photo.
"""

import json

from uplift_verifier.chat import (
    assistant_text,
    bearer,
    completion_body,
    mock_completion,
    text_message,
)
from uplift_verifier.config import YUGOS_NETUID
from uplift_verifier.errors import ConfigError, SubnetHTTPError, UnusableOutput
from uplift_verifier.http_client import Transport, UrllibTransport, encode_json
from uplift_verifier.parse import parse_rubric_object
from uplift_verifier.prompts import RUBRIC_SYSTEM, rubric_user_text

NETUID = YUGOS_NETUID
SUBNET = "yugos"


class YugosClient:
    def __init__(self, settings, transport: Transport | None = None):
        self.settings = settings
        self.transport = transport or UrllibTransport()
        self.live = settings.yugos_is_live()

    def complete(self, goal: str, rules: list[str]) -> tuple[bytes, dict, str]:
        """return raw body, rubric dict, and path (live or mock)."""
        if not self.live:
            raw = mock_rubric_body(self.settings.yugos_model, goal, rules)
            return raw, rubric_from_body(raw), "mock"
        if not self.settings.yugos_api_key:
            raise ConfigError("YUGOS_API_KEY is required when UPLIFT_MODE=live")
        body = completion_body(
            model=self.settings.yugos_model,
            messages=text_message(RUBRIC_SYSTEM, rubric_user_text(goal, rules)),
            max_tokens=500,
            json_mode=False,
        )
        encoded = encode_json(body)
        status, raw = self.transport.post(
            f"{self.settings.yugos_base_url}/chat/completions",
            encoded,
            bearer(self.settings.yugos_api_key),
            self.settings.yugos_timeout,
        )
        if status != 200:
            raise SubnetHTTPError(status, raw)
        try:
            rubric = rubric_from_body(raw)
        except UnusableOutput as exc:
            raise UnusableOutput(str(exc), raw) from exc
        return raw, rubric, "live"


def rubric_from_body(raw: bytes) -> dict:
    from uplift_verifier.parse import extract_json_object

    _payload, text = assistant_text(raw)
    return parse_rubric_object(extract_json_object(text))


def mock_rubric_body(model: str, goal: str, rules: list[str]) -> bytes:
    rubric = {
        "checks": list(rules),
        "disqualifiers": [
            "the frame is blank",
            "the photo shows a screen instead of the scene",
        ],
        "strictness": "normal",
        "notes": (
            f"mock subnet 34 client. no router read these rules. goal was {goal}."
        ),
    }
    return mock_completion(
        model=model,
        content=json.dumps(rubric, ensure_ascii=False),
        completion_id="chatcmpl-mock-rubric",
    )


def request_has_image(body: dict) -> bool:
    blob = json.dumps(body)
    return "image_url" in blob or "data:image" in blob
