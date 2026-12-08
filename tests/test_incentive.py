"""validator gates, weights, and the traps that must not win."""

from uplift_verifier.incentive import THRESHOLD, MinerAnswer, score_round, to_u16


def miner(**overrides) -> MinerAnswer:
    base = dict(
        miner_id="chutes",
        source="subnet",
        label="chutes",
        ok=True,
        subnet="chutes",
        netuid=64,
        outcome="pass",
        confidence=0.75,
        reasoning="shoes are visible on the person, and the street is outside in daylight",
        claimed_image_sha256="ab" * 32,
        response_sha256="11" * 32,
        control_ok=True,
        saw_image=True,
        path="live",
    )
    base.update(overrides)
    return MinerAnswer(**base)


def test_formula_locks_a_clean_answer():
    scored = score_round(
        [miner()],
        image_sha256="ab" * 32,
        checks=["shoes are visible"],
    )
    row = scored["miners"][0]
    assert row["components"]["coverage"] == 1.0
    assert row["components"]["specificity"] == 0.85
    assert row["components"]["calibration"] == 1.0
    assert row["score"] == 0.9625
    assert row["eligible"] is True
    assert scored["selected_miner"] == "chutes"
    assert scored["weight_u16_sum"] == 65535
    assert row["weight_u16"] == 65535


def test_hard_gates_zero_the_score():
    image = "ab" * 32
    cases = [
        miner(ok=False, error="timed out"),
        miner(claimed_image_sha256=None),
        miner(claimed_image_sha256="cd" * 32),
        miner(control_ok=False),
        miner(control_ok=None),
        miner(reasoning="  "),
        miner(outcome="maybe"),
        miner(outcome="pass", confidence=0.99, reasoning="looks good"),
    ]
    for answer in cases:
        scored = score_round([answer], image_sha256=image, checks=["shoes are visible"])
        assert scored["miners"][0]["score"] == 0.0
        assert scored["selected_miner"] is None
        assert scored["miners"][0]["flags"]


def test_a_copy_does_not_take_the_original_down():
    image = "ab" * 32
    original = miner(reasoning="shoes are visible on an outside street this morning")
    copy = miner(
        miner_id="replay",
        source="harness",
        label="replay",
        subnet=None,
        netuid=None,
        reasoning=original.reasoning,
        response_sha256="22" * 32,
    )
    scored = score_round([original, copy], image_sha256=image, checks=["shoes are visible"])
    rows = {row["miner_id"]: row for row in scored["miners"]}
    assert rows["chutes"]["score"] > THRESHOLD
    assert "copied_reasoning" not in rows["chutes"]["flags"]
    assert rows["replay"]["score"] == 0.0
    assert "copied_reasoning" in rows["replay"]["flags"]
    assert scored["selected_miner"] == "chutes"


def test_two_subnet_copies_both_lose():
    image = "ab" * 32
    text = "shoes are visible on an outside street this morning"
    first = miner(miner_id="a", reasoning=text, response_sha256="11" * 32)
    second = miner(miner_id="b", reasoning=text, response_sha256="22" * 32)
    scored = score_round([first, second], image_sha256=image, checks=["shoes are visible"])
    assert scored["selected_miner"] is None
    assert all("copied_reasoning" in row["flags"] for row in scored["miners"])


def test_duplicate_body_does_not_grief_the_subnet_miner():
    image = "ab" * 32
    shared = "33" * 32
    original = miner(response_sha256=shared)
    twin = miner(
        miner_id="twin",
        source="harness",
        label="twin",
        subnet=None,
        netuid=None,
        reasoning="a different sentence about shoes that are visible outside",
        response_sha256=shared,
    )
    scored = score_round([original, twin], image_sha256=image, checks=["shoes are visible"])
    rows = {row["miner_id"]: row for row in scored["miners"]}
    assert "duplicate_body" not in rows["chutes"]["flags"]
    assert "duplicate_body" in rows["twin"]["flags"]
    assert scored["selected_miner"] == "chutes"


def test_a_strong_harness_answer_cannot_be_published():
    image = "ab" * 32
    weak = miner(
        reasoning="no",
        confidence=0.1,
        outcome="fail",
    )
    strong = miner(
        miner_id="local",
        source="harness",
        label="local",
        subnet=None,
        netuid=None,
        response_sha256="44" * 32,
    )
    scored = score_round([weak, strong], image_sha256=image, checks=["shoes are visible"])
    rows = {row["miner_id"]: row for row in scored["miners"]}
    assert rows["local"]["score"] > rows["chutes"]["score"]
    assert rows["local"]["eligible"] is False
    assert scored["selected_miner"] is None


def test_u16_weights_sum_to_the_chain_total():
    assert to_u16([0, 0, 0]) == [0, 0, 0]
    assert sum(to_u16([1, 1, 1, 1])) == 65535
    quarters = to_u16([1, 1, 1, 1])
    assert max(quarters) - min(quarters) <= 1
    split = to_u16([1, 2])
    assert split == [21845, 43690]
    assert sum(split) == 65535
