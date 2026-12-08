"""proper scores for a photo-proof verdict.

a miner reports the probability that the proof passes.
when a later confirmation arrives, the Brier score is 1 minus the squared error.
that score is higher for a miner who is right, and it is near zero for a miner
who is confidently wrong. reporting 0.5 every time scores 0.75, so sitting on
the fence beats a confident guess that is wrong half the time, and loses to a
calibrated miner.

the numbers below are this runtime's hyperparameters.
"""

from __future__ import annotations

import json

PROVISIONAL_CAP = 0.15
COLLUSION_AGREEMENT = 0.9
COLLUSION_MIN_TASKS = 4
COLLUSION_BRIER = 0.6
COLLUSION_MULTIPLIER = 0.5
CONFIDENT_WRONG_BRIER = 0.05
IMMUNITY_CONFIRMED = 3
MIN_DEPOSIT = 1.0
SLASH_FRACTION = 0.10
DEPOSIT_FLOOR = 0.5
OWNER_SHARE = 0.18
POOL = 100.0
MINER_FEE_SHARE = 0.80
VALIDATOR_FEE_SHARE = 0.20
TASK_FEE = 1.0


def hyperparameters() -> dict:
    return {
        "provisional_cap": PROVISIONAL_CAP,
        "collusion_agreement": COLLUSION_AGREEMENT,
        "collusion_min_tasks": COLLUSION_MIN_TASKS,
        "collusion_brier": COLLUSION_BRIER,
        "collusion_multiplier": COLLUSION_MULTIPLIER,
        "confident_wrong_brier": CONFIDENT_WRONG_BRIER,
        "immunity_confirmed": IMMUNITY_CONFIRMED,
        "min_deposit": MIN_DEPOSIT,
        "slash_fraction": SLASH_FRACTION,
        "deposit_floor": DEPOSIT_FLOOR,
        "owner_share": OWNER_SHARE,
        "pool": POOL,
        "miner_fee_share": MINER_FEE_SHARE,
        "validator_fee_share": VALIDATOR_FEE_SHARE,
        "task_fee": TASK_FEE,
    }


def brier_score(probability: float, label: int) -> float:
    return 1.0 - (float(probability) - float(label)) ** 2


def normalize_reasoning(text: str) -> str:
    return " ".join(text.lower().split())


def outcome_of(probability: float) -> str:
    return "pass" if probability >= 0.5 else "fail"


def canonical_answer(probability: float, reasoning: str) -> str:
    payload = {
        "outcome": outcome_of(probability),
        "probability": f"{float(probability):.2f}",
        "reasoning": normalize_reasoning(reasoning),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def rubric_coverage(reasoning: str, checks: list[str]) -> float:
    if not checks:
        return 1.0
    haystack = normalize_reasoning(reasoning)
    hits = 0
    for check in checks:
        if normalize_reasoning(check) in haystack:
            hits += 1
    return hits / len(checks)


def confidently_wrong(probability: float, label: int) -> bool:
    return brier_score(probability, label) < CONFIDENT_WRONG_BRIER


def probability_from_verdict(outcome: str, confidence: float) -> float:
    """map a pass/fail verdict onto P(pass).

    confidence is how sure the miner is of the stated outcome.
    a fail at 0.9 is P(pass) = 0.1. a fail at 0 is not a calibrated report:
    it becomes P(pass) = 1, and the Brier score then shows that.
    """
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ValueError("confidence must be a number from 0 to 1")
    if confidence < 0 or confidence > 1:
        raise ValueError("confidence must be a number from 0 to 1")
    if outcome == "pass":
        return float(confidence)
    if outcome == "fail":
        return 1.0 - float(confidence)
    raise ValueError("outcome must be pass or fail")


def score_verdict(
    *,
    outcome: str,
    confidence: float,
    reasoning: str,
    checks: list[str],
    label: int,
) -> dict:
    if label not in (0, 1):
        raise ValueError("label must be 0 or 1")
    if not isinstance(reasoning, str):
        raise ValueError("reasoning must be text")
    probability = probability_from_verdict(outcome, confidence)
    coverage = rubric_coverage(reasoning, checks)
    brier = brier_score(probability, label)
    return {
        "probability_pass": probability,
        "brier": brier,
        "coverage": coverage,
        "quality": brier * coverage,
        "confidently_wrong": brier < CONFIDENT_WRONG_BRIER,
        "deposit_would_be_reduced": brier < CONFIDENT_WRONG_BRIER,
    }


def mark_copies(submissions: list) -> set[str]:
    """miners who repeated an earlier canonical answer on this task.

    the earliest sequence keeps the score. a tie on that sequence zeros
    every copy, including the tied pair. identical answers from independent
    miners are treated as copies. a distinctive method note avoids that.
    reworded answers are not detected here.
    """
    groups: dict[str, list] = {}
    for submission in submissions:
        groups.setdefault(submission.canonical, []).append(submission)
    copied: set[str] = set()
    for group in groups.values():
        if len(group) < 2:
            continue
        earliest = min(item.sequence for item in group)
        winners = [item for item in group if item.sequence == earliest]
        if len(winners) > 1:
            copied.update(item.miner_id for item in group)
            continue
        copied.update(item.miner_id for item in group if item.sequence != earliest)
    return copied
