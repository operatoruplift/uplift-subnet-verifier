"""subnet 64, chutes. photo plus rubric in, a verdict out.

the public catalog is GET https://llm.chutes.ai/v1/models with no key.
chat completions need Authorization: Bearer and a key chutes documents as cpk_.
"""

import json

from uplift_verifier.chat import (
    assistant_text,
    bearer,
    completion_body,
    image_message,
    mock_completion,
)
from uplift_verifier.config import CHUTES_NETUID, DEFAULT_CHUTES_MODEL
from uplift_verifier.errors import ConfigError, SubnetError, SubnetHTTPError, UnusableOutput
from uplift_verifier.hashing import sha256_hex
from uplift_verifier.http_client import Transport, UrllibTransport, decode_json, encode_json
from uplift_verifier.parse import parse_verdict_text
from uplift_verifier.prompts import VISION_SYSTEM, vision_user_text

NETUID = CHUTES_NETUID
SUBNET = "chutes"


FIXTURE_VERDICT = {
    "outcome": "pass",
    "confidence": 0.5,
    "reasoning": (
        "sample payload shipped with this demo. it shows the verdict shape. "
        "it is not a judgment of the uploaded photo."
    ),
}


class ChutesClient:
    def __init__(self, settings, transport: Transport | None = None):
        self.settings = settings
        self.transport = transport or UrllibTransport()
        self.live = settings.chutes_is_live()
        self._catalog_checked = False

    def complete(self, goal: str, rules: list[str], rubric: dict, image: bytes, mime: str) -> tuple[bytes, dict, str]:
        if not self.live:
            raw = mock_verdict_body(self.settings.chutes_model, goal, image, rules)
            return raw, verdict_from_body(raw), "mock"
        if not self.settings.chutes_api_key:
            raise ConfigError("CHUTES_API_KEY is required when UPLIFT_MODE=live")
        self._ensure_model_lists_image()
        body = self.build_body(goal, rules, rubric, image, mime)
        status, raw = self.transport.post(
            f"{self.settings.chutes_base_url}/chat/completions",
            encode_json(body),
            bearer(self.settings.chutes_api_key),
            self.settings.chutes_timeout,
        )
        if status != 200:
            raise SubnetHTTPError(status, raw)
        try:
            verdict = verdict_from_body(raw)
        except UnusableOutput as exc:
            raise UnusableOutput(str(exc), raw) from exc
        return raw, verdict, "live"

    def build_body(self, goal: str, rules: list[str], rubric: dict, image: bytes, mime: str) -> dict:
        return completion_body(
            model=self.settings.chutes_model,
            messages=image_message(
                VISION_SYSTEM,
                vision_user_text(goal, rules, rubric, sha256_hex(image)),
                image,
                mime,
            ),
            max_tokens=700,
            json_mode=self.settings.chutes_json_mode,
        )

    def _ensure_model_lists_image(self) -> None:
        if self._catalog_checked:
            return
        try:
            status, raw = self.transport.get(
                f"{self.settings.chutes_base_url}/models",
                {},
                min(self.settings.chutes_timeout, 15),
            )
        except SubnetError:
            return
        if status != 200:
            return
        try:
            payload = decode_json(raw)
        except SubnetError:
            return
        models = payload.get("data")
        if not isinstance(models, list):
            return
        self._catalog_checked = True
        wanted = self.settings.chutes_model
        for model in models:
            if not isinstance(model, dict) or model.get("id") != wanted:
                continue
            modalities = model.get("input_modalities") or []
            if "image" not in modalities:
                raise ConfigError(
                    f"{wanted} is listed without image input. set CHUTES_VISION_MODEL to a vision model."
                )
            return
        raise ConfigError(
            f"{wanted} is not in the chutes model list. set CHUTES_VISION_MODEL."
        )


def verdict_from_body(raw: bytes) -> dict:
    _payload, text = assistant_text(raw)
    return parse_verdict_text(text)


def mock_verdict_body(
    model: str, goal: str, image: bytes, rules: list[str] | None = None
) -> bytes:
    digest = sha256_hex(image)
    named = "; ".join(rules) if rules else "none given"
    verdict = {
        "outcome": "fail",
        "confidence": 0.42,
        "reasoning": (
            "mock subnet 64 client. no miner saw this photo. "
            f"goal was {goal}. checks named: {named}. "
            f"image hash starts with {digest[:8]}."
        ),
        "image_sha256": digest,
    }
    return mock_completion(
        model=model,
        content=json.dumps(verdict, ensure_ascii=False),
        completion_id="chatcmpl-mock-vision",
    )


def fixture_body() -> bytes:
    return mock_completion(
        model=DEFAULT_CHUTES_MODEL,
        content=json.dumps(FIXTURE_VERDICT, ensure_ascii=False),
        completion_id="chatcmpl-fixture-vision",
    )


def summarize_catalog(payload: dict, model_id: str) -> dict:
    models = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return {"model_count": 0, "image_input_count": 0, "default_model_ready": False}
    image_ids = []
    ready = False
    for model in models:
        if not isinstance(model, dict):
            continue
        modalities = model.get("input_modalities") or []
        if "image" in modalities:
            image_ids.append(model.get("id"))
        if model.get("id") == model_id and "image" in modalities:
            ready = True
    return {
        "model_count": len(models),
        "image_input_count": len(image_ids),
        "default_model_ready": ready,
    }
