"""local validator score for one proof round.

this is not yuma consensus. it does not set weights on chain.
hard gates zero a miner. the points that remain are coverage of the
rubric, how specific the reason is, and whether the confidence sits
in a sane band.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

THRESHOLD = 0.45
U16_TOTAL = 65535

GENERIC = (
    "looks good",
    "looks great",
    "approved",
    "the photo passes",
    "nice photo",
    "all good",
)

FLAG_PRIORITY = (
    "no_answer",
    "failed_control",
    "no_control",
    "missing_commitment",
    "unbound_image",
    "empty_reasoning",
    "bad_outcome",
    "rubber_stamp",
    "copied_reasoning",
    "duplicate_body",
)

FLAG_REASONS = {
    "no_answer": "subnet 64 did not answer",
    "failed_control": "the miner did not fail the blank control",
    "no_control": "the miner was not checked against the blank control",
    "missing_commitment": "the miner did not commit to the image hash",
    "unbound_image": "the miner committed to a different image",
    "empty_reasoning": "the reasoning was empty",
    "bad_outcome": "the outcome was not pass or fail",
    "rubber_stamp": "the answer was a rubber stamp",
    "copied_reasoning": "the reasoning was copied from another miner",
    "duplicate_body": "the response body duplicated another miner",
}


@dataclass
class MinerAnswer:
    miner_id: str
    source: str
    label: str
    ok: bool
    subnet: str | None = None
    netuid: int | None = None
    outcome: str | None = None
    confidence: float | None = None
    reasoning: str = ""
    claimed_image_sha256: str | None = None
    response_sha256: str | None = None
    control_ok: bool | None = None
    saw_image: bool = False
    error: str | None = None
    path: str = ""


def normalize_reasoning(text: str) -> str:
    return " ".join(text.casefold().split())


def _covers(reasoning: str, check: str) -> bool:
    text = reasoning.casefold()
    tokens = [tok for tok in re.findall(r"\w+", check.casefold()) if len(tok) > 3]
    if not tokens:
        phrase = check.casefold().strip()
        return bool(phrase) and phrase in text
    hits = sum(1 for tok in tokens if tok in text)
    return hits / len(tokens) >= 0.5


def coverage_score(reasoning: str, checks: list[str]) -> float:
    if not checks:
        return 0.0
    hits = sum(1 for check in checks if _covers(reasoning, check))
    return hits / len(checks)


def specificity_score(reasoning: str) -> float:
    text = reasoning.strip()
    lowered = text.casefold()
    if any(phrase in lowered for phrase in GENERIC) and len(lowered) < 80:
        return 0.0
    count = len(text)
    if count < 40:
        return 0.25
    if count > 800:
        return 0.7
    return 0.85


def calibration_score(confidence: float | None, coverage: float) -> float:
    if confidence is None:
        return 0.0
    if 0.25 <= confidence <= 0.9:
        base = 1.0
    elif confidence < 0.25:
        base = 0.55
    else:
        base = 0.45
    if confidence >= 0.95 and coverage < 0.5:
        base = 0.15
    return base


def is_rubber_stamp(
    outcome: str | None,
    confidence: float | None,
    reasoning: str,
    coverage: float,
) -> bool:
    if outcome != "pass":
        return False
    lowered = reasoning.casefold()
    short_generic = any(phrase in lowered for phrase in GENERIC) and len(lowered) < 80
    overconfident = confidence is not None and confidence >= 0.9 and coverage < 0.34
    return short_generic or overconfident


def _grouped_indexes(answers: list[MinerAnswer], key_of) -> set[int]:
    groups: dict[str, list[int]] = {}
    for index, answer in enumerate(answers):
        key = key_of(answer)
        if not key:
            continue
        groups.setdefault(key, []).append(index)
    marked: set[int] = set()
    for indexes in groups.values():
        if len(indexes) < 2:
            continue
        subnet_indexes = [i for i in indexes if answers[i].source == "subnet"]
        if len(subnet_indexes) >= 2:
            marked.update(indexes)
        elif len(subnet_indexes) == 1:
            origin = subnet_indexes[0]
            marked.update(i for i in indexes if i != origin)
        else:
            marked.update(indexes[1:])
    return marked


def _copy_indexes(answers: list[MinerAnswer]) -> set[int]:
    def key_of(answer: MinerAnswer) -> str:
        if not answer.ok:
            return ""
        return normalize_reasoning(answer.reasoning)

    return _grouped_indexes(answers, key_of)


def _duplicate_indexes(answers: list[MinerAnswer]) -> set[int]:
    def key_of(answer: MinerAnswer) -> str:
        return answer.response_sha256 or ""

    return _grouped_indexes(answers, key_of)


def _ordered(flags: list[str]) -> list[str]:
    rank = {name: index for index, name in enumerate(FLAG_PRIORITY)}
    return sorted(set(flags), key=lambda name: rank.get(name, 99))


def _hard_flags(
    answer: MinerAnswer,
    *,
    image_sha256: str,
    checks: list[str],
    copied: bool,
    duplicate: bool,
) -> tuple[list[str], dict[str, float]]:
    if not answer.ok:
        return ["no_answer"], {"coverage": 0.0, "specificity": 0.0, "calibration": 0.0}

    flags: list[str] = []
    if answer.control_ok is False:
        flags.append("failed_control")
    elif answer.control_ok is None:
        flags.append("no_control")

    claimed = answer.claimed_image_sha256
    if not claimed:
        flags.append("missing_commitment")
    elif claimed != image_sha256:
        flags.append("unbound_image")

    reasoning = answer.reasoning.strip()
    if not reasoning:
        flags.append("empty_reasoning")
    if answer.outcome not in {"pass", "fail"}:
        flags.append("bad_outcome")

    coverage = coverage_score(reasoning, checks) if reasoning else 0.0
    if is_rubber_stamp(answer.outcome, answer.confidence, reasoning, coverage):
        flags.append("rubber_stamp")
    if copied:
        flags.append("copied_reasoning")
    if duplicate:
        flags.append("duplicate_body")

    components = {
        "coverage": round(coverage, 4),
        "specificity": round(specificity_score(reasoning), 4),
        "calibration": round(calibration_score(answer.confidence, coverage), 4),
    }
    return _ordered(flags), components


def _score_from(flags: list[str], components: dict[str, float]) -> float:
    if flags:
        return 0.0
    raw = (
        0.55 * components["coverage"]
        + 0.25 * components["specificity"]
        + 0.20 * components["calibration"]
    )
    return round(raw, 4)


def to_u16(weights: list[float]) -> list[int]:
    """largest-remainder quantizer. chain weights are u16 values that sum to 65535."""
    if not weights or sum(weights) <= 0:
        return [0 for _ in weights]
    total = float(sum(weights))
    scaled = [max(0.0, weight) / total * U16_TOTAL for weight in weights]
    floors = [int(value) for value in scaled]
    leftover = U16_TOTAL - sum(floors)
    if leftover > 0:
        order = sorted(
            range(len(scaled)),
            key=lambda index: (-(scaled[index] - floors[index]), index),
        )
        for step in range(leftover):
            floors[order[step % len(floors)]] += 1
    elif leftover < 0:
        order = sorted(range(len(floors)), key=lambda index: (-floors[index], index))
        step = 0
        while leftover < 0 and step < U16_TOTAL:
            index = order[step % len(order)]
            if floors[index] > 0:
                floors[index] -= 1
                leftover += 1
            step += 1
    return floors


def score_round(
    answers: list[MinerAnswer],
    *,
    image_sha256: str,
    checks: list[str],
) -> dict:
    copied = _copy_indexes(answers)
    duplicate = _duplicate_indexes(answers)
    raw_scores: list[float] = []
    packed: list[tuple[MinerAnswer, list[str], dict[str, float], float]] = []
    for index, answer in enumerate(answers):
        flags, components = _hard_flags(
            answer,
            image_sha256=image_sha256,
            checks=checks,
            copied=index in copied,
            duplicate=index in duplicate,
        )
        score = _score_from(flags, components)
        raw_scores.append(score)
        packed.append((answer, flags, components, score))

    positive = sum(raw_scores)
    if positive <= 0:
        weights = [0.0 for _ in raw_scores]
    else:
        weights = [score / positive for score in raw_scores]
    u16s = to_u16(weights)

    miners = []
    selected = None
    selected_score = -1.0
    for index, (answer, flags, components, score) in enumerate(packed):
        eligible = answer.source == "subnet" and score >= THRESHOLD
        if eligible and score > selected_score:
            selected = answer.miner_id
            selected_score = score
        miners.append(
            {
                "miner_id": answer.miner_id,
                "label": answer.label,
                "source": answer.source,
                "subnet": answer.subnet,
                "netuid": answer.netuid,
                "path": answer.path,
                "ok": answer.ok,
                "outcome": answer.outcome,
                "confidence": answer.confidence,
                "reasoning": answer.reasoning,
                "score": score,
                "weight": round(weights[index], 4),
                "weight_u16": u16s[index],
                "eligible": eligible,
                "flags": flags,
                "components": components,
                "control_ok": answer.control_ok,
                "saw_image": answer.saw_image,
                "error": answer.error,
            }
        )

    return {
        "mechanism": "uplift-proof-v1",
        "on_chain_weights": False,
        "threshold": THRESHOLD,
        "image_sha256": image_sha256,
        "selected_miner": selected,
        "reject_reason": None if selected else _reject_reason(miners),
        "miners": miners,
        "weight_u16_sum": sum(item["weight_u16"] for item in miners),
        "notes": (
            "these weights are the validator's local scores. "
            "they are not set on chain, so no miner gets rewarded from this round."
        ),
    }


def _reject_reason(miners: list[dict]) -> str:
    subnet = next((miner for miner in miners if miner["source"] == "subnet"), None)
    if subnet is None:
        return "no subnet miner was in the round"
    for flag in FLAG_PRIORITY:
        if flag in subnet["flags"]:
            return FLAG_REASONS[flag]
    return f"the score did not clear {THRESHOLD:.2f}"
