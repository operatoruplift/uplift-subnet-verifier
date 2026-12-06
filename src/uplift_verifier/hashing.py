import hashlib
import json


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verdict_preimage(
    *,
    outcome: str,
    confidence: float,
    reasoning: str,
    subnet: str,
    netuid: int | None,
    model: str | None,
    image_sha256: str,
    rubric_response_sha256: str | None,
) -> bytes:
    """stable bytes that the verdict hash covers.

    confidence is a 4 decimal string so two equal scores hash the same way.
    """
    payload = {
        "confidence": f"{confidence:.4f}",
        "image_sha256": image_sha256,
        "model": model or "",
        "netuid": netuid,
        "outcome": outcome,
        "reasoning": reasoning,
        "rubric_response_sha256": rubric_response_sha256 or "",
        "subnet": subnet,
    }
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def verdict_sha256(**kwargs: object) -> str:
    return sha256_hex(verdict_preimage(**kwargs))  # type: ignore[arg-type]
