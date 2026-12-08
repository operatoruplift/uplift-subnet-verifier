"""incentive mechanism: scores, copies, deposits, and validator weights."""

import json
from dataclasses import dataclass

import pytest

from uplift_verifier.incentive.market import Market, run_scripted_market
from uplift_verifier.incentive.scoring import (
    COLLUSION_MULTIPLIER,
    CONFIDENT_WRONG_BRIER,
    DEPOSIT_FLOOR,
    IMMUNITY_CONFIRMED,
    MIN_DEPOSIT,
    OWNER_SHARE,
    POOL,
    PROVISIONAL_CAP,
    SLASH_FRACTION,
    brier_score,
    canonical_answer,
    hyperparameters,
    mark_copies,
    probability_from_verdict,
    score_verdict,
)
from uplift_verifier.incentive.weights import adjudicate_weights, commit_hash


@dataclass
class _Sub:
    miner_id: str
    sequence: int
    canonical: str


def _by_id(result: dict) -> dict:
    return {item["id"]: item for item in result["miners"]}


def test_brier_rewards_calibration_over_a_confident_habit():
    assert brier_score(1, 1) == 1
    assert brier_score(0, 0) == 1
    assert brier_score(0.5, 1) == 0.75
    assert brier_score(0.99, 0) == pytest.approx(0.0199)
    balanced = [1, 0, 1, 0]
    honest = sum(brier_score(0.92 if label else 0.08, label) for label in balanced) / 4
    always = sum(brier_score(0.99, label) for label in balanced) / 4
    fence = sum(brier_score(0.5, label) for label in balanced) / 4
    assert honest > fence > always


def test_canonical_copy_keeps_only_the_earliest_answer():
    first = _Sub("a", 1, "same")
    second = _Sub("b", 2, "same")
    assert mark_copies([first, second]) == {"b"}
    tied = [_Sub("a", 1, "same"), _Sub("b", 1, "same")]
    assert mark_copies(tied) == {"a", "b"}
    assert canonical_answer(0.921, "Shoes are visible.") == canonical_answer(
        0.924, "shoes   are visible."
    )
    assert canonical_answer(0.92, "method one") != canonical_answer(0.92, "method two")


def test_verdict_mapping_and_deposit_signal():
    scored = score_verdict(
        outcome="pass",
        confidence=0.9,
        reasoning="shoes are visible",
        checks=["shoes are visible"],
        label=1,
    )
    assert scored["probability_pass"] == 0.9
    assert scored["quality"] == pytest.approx(brier_score(0.9, 1))
    assert scored["deposit_would_be_reduced"] is False
    wrong = score_verdict(
        outcome="fail",
        confidence=0.99,
        reasoning="shoes are visible",
        checks=["shoes are visible"],
        label=1,
    )
    assert wrong["probability_pass"] == pytest.approx(0.01)
    assert wrong["brier"] < CONFIDENT_WRONG_BRIER
    assert wrong["deposit_would_be_reduced"] is True
    assert probability_from_verdict("fail", 0) == 1
    with pytest.raises(ValueError):
        probability_from_verdict("pass", True)
    with pytest.raises(ValueError):
        score_verdict(outcome="pass", confidence=0.2, reasoning="x", checks=[], label=2)


def test_weight_copy_is_dropped_and_a_bad_commit_is_rejected():
    assigned = {"abstain"}
    copied = {"honest": 0.7, "always-pass": 0.3}
    status, kept, reason = adjudicate_weights(assigned, copied)
    assert status == "dropped"
    assert kept == {}
    assert reason == "weight copy"
    status, kept, reason = adjudicate_weights({"honest"}, {"honest": 0.4, "other": 0.1})
    assert status == "accepted"
    assert kept == {"honest": 0.4}
    status, kept, reason = adjudicate_weights({"honest"}, {"honest": -0.2})
    assert status == "dropped"
    assert reason == "invalid weight"
    digest = commit_hash("alpha", 1, {"honest": 0.5}, "salt")
    assert digest == commit_hash("alpha", 1, {"honest": 0.5}, "salt")
    assert digest != commit_hash("alpha", 1, {"honest": 0.6}, "salt")
    with pytest.raises(ValueError):
        commit_hash("alpha", 1, {"honest": 0.5}, "  ")


def test_scripted_epoch_ranks_honest_work_and_zeros_copies():
    result = run_scripted_market()
    miners = _by_id(result)
    ordered = [item["id"] for item in result["miners"] if item["emission"] > 0]
    assert ordered[0] == "honest"
    assert ordered[1] == "abstain"
    assert miners["always-pass"]["emission"] < miners["abstain"]["emission"]
    assert miners["echo"]["emission"] < miners["abstain"]["emission"]
    assert "collusion penalty" in miners["always-pass"]["flags"]
    assert "collusion penalty" in miners["echo"]["flags"]
    assert "collusion penalty" not in miners["honest"]["flags"]
    assert "collusion penalty" not in miners["abstain"]["flags"]
    assert miners["copier"]["score"] == 0
    assert miners["copier"]["emission"] == 0
    assert miners["copier"]["fees"] == 0
    assert "copied" in miners["copier"]["flags"]
    assert miners["newcomer"]["share"] == 0
    assert miners["newcomer"]["score"] > 0.9
    assert miners["newcomer"]["confirmed"] == 2
    assert "warming up" in miners["newcomer"]["flags"]
    assert miners["confident-wrong"]["deposit"] == 0
    assert miners["confident-wrong"]["status"] == "removed"
    assert result["treasury"] > 0
    assert miners["honest"]["deposit"] == MIN_DEPOSIT
    emissions = sum(item["emission"] for item in result["miners"])
    assert emissions == pytest.approx(POOL * (1 - OWNER_SHARE))
    assert result["owner_reward"] == pytest.approx(POOL * OWNER_SHARE)
    assert emissions + result["owner_reward"] == pytest.approx(POOL)
    validators = {item["id"]: item for item in result["validators"]}
    assert validators["gamma"]["status"] == "dropped"
    assert validators["gamma"]["reason"] == "weight copy"
    assert validators["gamma"]["fees"] == 0
    assert validators["alpha"]["status"] == "accepted"
    assert validators["beta"]["fees"] > 0
    assert result["review_fees"] == pytest.approx(result["confirmed_tasks"])
    blob = json.dumps(result).lower()
    for banned in ("gamble", "wager", "payout", "jackpot"):
        assert banned not in blob
    assert "get rewarded" not in blob or "gets rewarded" in blob
    assert any("gets rewarded" in event for event in result["events"])
    assert result["disclaimer"].startswith("These miners are scripted")


def test_sybil_clones_do_not_multiply_the_reward():
    def run(clone_count: int) -> float:
        market = Market(["shoes are visible"])
        market.register_miner("honest", MIN_DEPOSIT)
        for index in range(clone_count):
            market.register_miner(f"clone-{index}", MIN_DEPOSIT)
        for index, label in enumerate([1, 0, 1, 0]):
            task_id = f"t{index}"
            market.post_task(task_id)
            market.submit("honest", task_id, 0.9 if label else 0.1, "shoes are visible. method honest.")
            for clone in range(clone_count):
                market.submit(
                    f"clone-{clone}",
                    task_id,
                    0.9 if label else 0.1,
                    "shoes are visible. method honest.",
                )
            market.confirm(task_id, label, confirmer="app")
        names = ["honest"] + [f"clone-{index}" for index in range(clone_count)]
        market.register_validator("v", names)
        result = market.finish()
        miners = _by_id(result)
        total = miners["honest"]["emission"]
        for index in range(clone_count):
            assert miners[f"clone-{index}"]["emission"] == 0
            total += miners[f"clone-{index}"]["emission"]
        return total

    assert run(0) == pytest.approx(run(4))


def test_unconfirmed_flood_cannot_outrank_one_confirmed_answer():
    market = Market(["shoes are visible"])
    market.register_miner("flood", MIN_DEPOSIT)
    market.register_miner("confirmed", MIN_DEPOSIT)
    for index in range(20):
        task_id = f"open-{index}"
        market.post_task(task_id)
        market.submit("flood", task_id, 0.99, "shoes are visible")
    for index in range(3):
        task_id = f"closed-{index}"
        market.post_task(task_id)
        market.submit("confirmed", task_id, 1, "shoes are visible")
        market.confirm(task_id, 1, confirmer="app")
    market.register_validator("v", ["flood", "confirmed"])
    miners = _by_id(market.finish())
    assert miners["flood"]["score"] <= PROVISIONAL_CAP
    assert miners["confirmed"]["score"] == pytest.approx(1)
    assert miners["confirmed"]["emission"] > miners["flood"]["emission"]


def test_immunity_holds_until_three_confirmations():
    market = Market([])
    market.register_miner("new", MIN_DEPOSIT)
    for index in range(IMMUNITY_CONFIRMED - 1):
        task_id = f"t{index}"
        market.post_task(task_id)
        market.submit("new", task_id, 1, "clear")
        market.confirm(task_id, 1, confirmer="app")
    market.register_validator("v", ["new"])
    assert _by_id(market.finish())["new"]["share"] == 0

    market = Market([])
    market.register_miner("ready", MIN_DEPOSIT)
    for index in range(IMMUNITY_CONFIRMED):
        task_id = f"t{index}"
        market.post_task(task_id)
        market.submit("ready", task_id, 1, "clear")
        market.confirm(task_id, 1, confirmer="app")
    market.register_validator("v", ["ready"])
    assert _by_id(market.finish())["ready"]["share"] == pytest.approx(1)


def test_one_confident_miss_reduces_the_deposit_and_does_not_remove_the_miner():
    market = Market([])
    market.register_miner("mixed", MIN_DEPOSIT)
    for index, label in enumerate([1, 1, 1, 0]):
        task_id = f"t{index}"
        market.post_task(task_id)
        probability = 0.99
        market.submit("mixed", task_id, probability, "note")
        market.confirm(task_id, label, confirmer="app")
    market.register_validator("v", ["mixed"])
    miner = _by_id(market.finish())["mixed"]
    assert miner["status"] == "active"
    assert miner["deposit"] == pytest.approx(MIN_DEPOSIT * (1 - SLASH_FRACTION))
    assert miner["deposit"] >= DEPOSIT_FLOOR
    assert "deposit reduced" in miner["flags"]
    assert "removed" not in miner["flags"]


def test_edges_reject_bad_registration_double_submit_and_miner_confirms():
    market = Market(["outside"])
    with pytest.raises(ValueError, match="minimum"):
        market.register_miner("poor", 0.1)
    market.register_miner("miner", MIN_DEPOSIT)
    with pytest.raises(ValueError, match="already"):
        market.register_miner("miner", MIN_DEPOSIT)
    market.post_task("one")
    with pytest.raises(ValueError, match="probability"):
        market.submit("miner", "one", 1.2, "outside")
    with pytest.raises(ValueError, match="reasoning"):
        market.submit("miner", "one", 0.4, "  ")
    market.submit("miner", "one", 0.4, "outside")
    with pytest.raises(ValueError, match="already submitted"):
        market.submit("miner", "one", 0.4, "outside")
    with pytest.raises(ValueError, match="miner cannot confirm"):
        market.confirm("one", 0, confirmer="miner")
    market.confirm("one", 0, confirmer="app")
    with pytest.raises(ValueError, match="already confirmed"):
        market.confirm("one", 1, confirmer="app")
    with pytest.raises(ValueError, match="unknown"):
        market.confirm("missing", 1, confirmer="app")
    market.register_validator("v", ["miner"])
    first = market.finish()
    assert market.finish() == first
    with pytest.raises(ValueError, match="finished"):
        market.submit("miner", "one", 0.2, "outside")


def test_commit_mismatch_rejects_the_validator_and_release_returns_the_deposit():
    market = Market([])
    market.register_miner("miner", MIN_DEPOSIT)
    market.post_task("one")
    market.submit("miner", "one", 1, "seen")
    market.confirm("one", 1, confirmer="app")
    market.register_validator("v", ["miner"], salt="salt")
    digest = commit_hash("v", market.epoch, {"miner": 1}, "salt")
    market.reveal("v", {"miner": 0.2}, "salt", digest)
    result = market.finish()
    validator = result["validators"][0]
    assert validator["status"] == "rejected"
    assert validator["reason"] == "commit mismatch"
    assert result["owner_reward"] == 0
    miners = _by_id(result)
    assert miners["miner"]["emission"] == 0
    assert miners["miner"]["fees"] == pytest.approx(0.8)
    assert result["treasury"] == pytest.approx(POOL + 0.2)

    idle = Market([])
    idle.register_miner("idle", 2)
    returned = idle.release_deposit("idle")
    assert returned == 2
    with pytest.raises(ValueError, match="not active"):
        idle.release_deposit("idle")


def test_provisional_work_does_not_dilute_a_confirmed_record():
    market = Market(["shoes are visible"])
    market.register_miner("both", MIN_DEPOSIT)
    market.post_task("closed")
    market.submit("both", "closed", 1, "shoes are visible")
    market.confirm("closed", 1, confirmer="app")
    for index in range(10):
        task_id = f"open-{index}"
        market.post_task(task_id)
        market.submit("both", task_id, 0.1, "shoes are visible")
    market.register_validator("v", ["both"])
    assert _by_id(market.finish())["both"]["score"] == pytest.approx(1)


def test_hyperparameters_are_the_documented_knobs():
    values = hyperparameters()
    assert values["owner_share"] == OWNER_SHARE
    assert values["provisional_cap"] == PROVISIONAL_CAP
    assert values["immunity_confirmed"] == IMMUNITY_CONFIRMED
    assert values["collusion_multiplier"] == COLLUSION_MULTIPLIER
    assert set(values) >= {
        "min_deposit",
        "slash_fraction",
        "deposit_floor",
        "miner_fee_share",
        "validator_fee_share",
        "confident_wrong_brier",
    }
