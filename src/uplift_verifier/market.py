"""one scored round: the subnet miner, plus two local traps.

the traps are not subnets. they exist so the validator has a rubber
stamp and a replay to reject. they can never be the published verdict.
"""

import json

from uplift_verifier.hashing import sha256_hex
from uplift_verifier.incentive import THRESHOLD, MinerAnswer, score_round


def harness_answers(image_sha256: str) -> list[MinerAnswer]:
    stamp = MinerAnswer(
        miner_id="rubber-stamp",
        source="harness",
        label="rubber stamp",
        ok=True,
        outcome="pass",
        confidence=0.99,
        reasoning="looks good",
        claimed_image_sha256=image_sha256,
        control_ok=False,
        saw_image=False,
        path="harness",
    )
    stamp.response_sha256 = _hash_answer(stamp)
    replay = MinerAnswer(
        miner_id="replay",
        source="harness",
        label="replay",
        ok=True,
        outcome="pass",
        confidence=0.8,
        reasoning="a saved pass from a different photo, reused on this one",
        claimed_image_sha256="0" * 64,
        control_ok=True,
        saw_image=False,
        path="harness",
    )
    replay.response_sha256 = _hash_answer(replay)
    return [stamp, replay]


def round_for(
    subnet: MinerAnswer,
    *,
    image_sha256: str,
    checks: list[str],
    control_sha: str | None,
) -> dict:
    scored = score_round(
        [subnet, *harness_answers(image_sha256)],
        image_sha256=image_sha256,
        checks=checks,
    )
    scored["control_image_sha256"] = control_sha
    return scored


def unscored_round(image_sha256: str, reason: str) -> dict:
    return {
        "mechanism": "uplift-proof-v1",
        "on_chain_weights": False,
        "threshold": THRESHOLD,
        "image_sha256": image_sha256,
        "control_image_sha256": None,
        "selected_miner": None,
        "reject_reason": reason,
        "miners": [],
        "weight_u16_sum": 0,
        "notes": "the sample payload is not scored as a miner round.",
    }


def _hash_answer(answer: MinerAnswer) -> str:
    payload = {
        "claimed_image_sha256": answer.claimed_image_sha256,
        "miner_id": answer.miner_id,
        "outcome": answer.outcome,
        "reasoning": answer.reasoning,
    }
    return sha256_hex(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
