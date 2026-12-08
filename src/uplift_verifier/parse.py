import json
import re

from uplift_verifier.errors import UnusableOutput

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def strip_fences(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def extract_json_object(text: str) -> dict:
    stripped = strip_fences(text)
    start = stripped.find("{")
    if start < 0:
        raise UnusableOutput("no json object")
    try:
        obj, _ = json.JSONDecoder().raw_decode(stripped[start:])
    except json.JSONDecodeError as exc:
        raise UnusableOutput("invalid json") from exc
    if not isinstance(obj, dict):
        raise UnusableOutput("json was not an object")
    return obj


def message_text(payload: dict) -> str:
    try:
        message = payload["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise UnusableOutput("missing choices") from exc
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str) and content.strip():
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                text = part.get("text") or part.get("content") or ""
                if isinstance(text, str):
                    parts.append(text)
        joined = "".join(parts).strip()
        if joined:
            return joined
    raise UnusableOutput("empty message content")


def parse_verdict_object(obj: dict) -> dict:
    outcome = str(obj.get("outcome", "")).strip().lower()
    if outcome not in {"pass", "fail"}:
        raise UnusableOutput("outcome must be pass or fail")
    confidence = obj.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise UnusableOutput("confidence must be a number from 0 to 1")
    if confidence < 0 or confidence > 1:
        raise UnusableOutput("confidence must be a number from 0 to 1")
    reasoning = obj.get("reasoning")
    if not isinstance(reasoning, str) or not reasoning.strip():
        raise UnusableOutput("reasoning is empty")
    image_sha = _optional_image_sha(obj.get("image_sha256", None))
    return {
        "outcome": outcome,
        "confidence": float(confidence),
        "reasoning": reasoning.strip(),
        "image_sha256": image_sha,
    }


def _optional_image_sha(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not _HEX64.fullmatch(value.strip().lower()):
        raise UnusableOutput("image_sha256 must be 64 hex characters")
    return value.strip().lower()


def parse_verdict_text(text: str) -> dict:
    return parse_verdict_object(extract_json_object(text))


def parse_rubric_object(obj: dict) -> dict:
    checks = obj.get("checks")
    if not isinstance(checks, list) or not checks:
        raise UnusableOutput("rubric checks are missing")
    clean_checks: list[str] = []
    for item in checks:
        if not isinstance(item, str) or not item.strip():
            raise UnusableOutput("rubric check is empty")
        clean_checks.append(item.strip())
    disqualifiers = obj.get("disqualifiers", [])
    if not isinstance(disqualifiers, list):
        raise UnusableOutput("rubric disqualifiers are not a list")
    clean_disq: list[str] = []
    for item in disqualifiers:
        if not isinstance(item, str) or not item.strip():
            raise UnusableOutput("rubric disqualifier is empty")
        clean_disq.append(item.strip())
    strictness = str(obj.get("strictness", "normal")).strip().lower() or "normal"
    if strictness not in {"lenient", "normal", "strict"}:
        raise UnusableOutput("strictness must be lenient, normal, or strict")
    notes = obj.get("notes", "")
    if not isinstance(notes, str):
        raise UnusableOutput("rubric notes are not text")
    return {
        "checks": clean_checks,
        "disqualifiers": clean_disq,
        "strictness": strictness,
        "notes": notes.strip(),
    }
