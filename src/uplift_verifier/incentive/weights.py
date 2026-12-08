"""validator weight commits, and the rule that drops a copied vector."""

from __future__ import annotations

import json

from uplift_verifier.hashing import sha256_hex


def commit_hash(validator_id: str, epoch: int, weights: dict[str, float], salt: str) -> str:
    if not isinstance(salt, str) or not salt.strip():
        raise ValueError("salt is required")
    rounded = {miner_id: f"{float(weights[miner_id]):.6f}" for miner_id in sorted(weights)}
    payload = {
        "epoch": epoch,
        "salt": salt,
        "validator": validator_id,
        "weights": rounded,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256_hex(raw)


def adjudicate_weights(assigned: set[str], submitted: dict[str, float]) -> tuple[str, dict[str, float], str]:
    """keep weights only for miners this validator was assigned.

    if more of the submitted weight sits on unassigned miners than on
    assigned miners, the whole vector is dropped. copying another
    validator's vector fails that test when the assignments differ.
    negative or non-finite weights drop the vector too.
    """
    illegal = 0.0
    legal = 0.0
    kept: dict[str, float] = {}
    for miner_id, weight in submitted.items():
        value = float(weight)
        if value != value or value in (float("inf"), float("-inf")) or value < 0:
            return "dropped", {}, "invalid weight"
        if miner_id not in assigned:
            illegal += value
            continue
        legal += value
        kept[miner_id] = value
    if illegal > legal:
        return "dropped", {}, "weight copy"
    return "accepted", kept, ""
