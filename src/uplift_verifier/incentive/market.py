"""one epoch of the proof-review market.

validators do not run the vision model. they score the probability a miner
reported, then a later confirmation from the app. miners put up a commitment
deposit. the deposit is reduced when a report is confidently wrong, and the
remainder is not returned if it falls below the floor.

this runtime does not submit weights to a live subnet. emission units are
accounting units, not TAO.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from uplift_verifier.incentive.scoring import (
    COLLUSION_AGREEMENT,
    COLLUSION_BRIER,
    COLLUSION_MIN_TASKS,
    COLLUSION_MULTIPLIER,
    DEPOSIT_FLOOR,
    IMMUNITY_CONFIRMED,
    MINER_FEE_SHARE,
    MIN_DEPOSIT,
    OWNER_SHARE,
    POOL,
    PROVISIONAL_CAP,
    SLASH_FRACTION,
    TASK_FEE,
    VALIDATOR_FEE_SHARE,
    brier_score,
    canonical_answer,
    confidently_wrong,
    hyperparameters,
    mark_copies,
    outcome_of,
    rubric_coverage,
)
from uplift_verifier.incentive.weights import adjudicate_weights, commit_hash

CHECKS = ("the person is outside", "shoes are visible")
LABELS = (1, 0, 1, 0, 1, 0, 1, 0)


def _num(value: float) -> float:
    return round(float(value), 6)


@dataclass
class Submission:
    miner_id: str
    probability: float
    reasoning: str
    sequence: int

    @property
    def canonical(self) -> str:
        return canonical_answer(self.probability, self.reasoning)


@dataclass
class Miner:
    miner_id: str
    name: str
    summary: str
    deposit: float
    status: str = "active"
    confirmed: int = 0
    flags: set[str] = field(default_factory=set)
    history: list[dict] = field(default_factory=list)
    provisional: list[float] = field(default_factory=list)
    fees: float = 0.0


@dataclass
class Task:
    task_id: str
    label: int | None = None
    submissions: list[Submission] = field(default_factory=list)
    included: list[Submission] = field(default_factory=list)
    copied: set[str] = field(default_factory=set)


@dataclass
class Validator:
    validator_id: str
    assigned: set[str]
    power: float = 1.0
    copy_of: str | None = None
    salt: str = ""
    status: str = "pending"
    weights: dict[str, float] = field(default_factory=dict)
    fees: float = 0.0
    reason: str = ""
    commit: str = ""
    manual: bool = False


class Market:
    def __init__(
        self,
        checks: list[str] | None = None,
        *,
        pool: float = POOL,
        owner_share: float = OWNER_SHARE,
        epoch: int = 1,
    ):
        self.checks = list(checks or [])
        self.pool = pool
        self.owner_share = owner_share
        self.epoch = epoch
        self.miners: dict[str, Miner] = {}
        self.tasks: dict[str, Task] = {}
        self.validators: dict[str, Validator] = {}
        self.events: list[str] = []
        self.treasury = 0.0
        self._sequence = 0
        self._result: dict | None = None

    def register_miner(self, miner_id: str, deposit: float, *, name: str = "", summary: str = "") -> None:
        if self._result is not None:
            raise ValueError("epoch is already finished")
        if miner_id in self.miners or miner_id in self.validators:
            raise ValueError("miner is already registered")
        if isinstance(deposit, bool) or not isinstance(deposit, (int, float)):
            raise ValueError("commitment deposit must be a number")
        if deposit < MIN_DEPOSIT:
            raise ValueError("commitment deposit is below the minimum")
        self.miners[miner_id] = Miner(
            miner_id=miner_id,
            name=name or miner_id,
            summary=summary,
            deposit=_num(deposit),
        )

    def register_validator(
        self,
        validator_id: str,
        assigned: list[str],
        *,
        power: float = 1.0,
        copy_of: str | None = None,
        salt: str = "epoch-salt",
    ) -> None:
        if validator_id in self.validators or validator_id in self.miners:
            raise ValueError("validator is already registered")
        if power <= 0:
            raise ValueError("validator power must be positive")
        unknown = [miner_id for miner_id in assigned if miner_id not in self.miners]
        if unknown:
            raise ValueError("validator assignment names an unknown miner")
        self.validators[validator_id] = Validator(
            validator_id=validator_id,
            assigned=set(assigned),
            power=float(power),
            copy_of=copy_of,
            salt=salt,
        )

    def post_task(self, task_id: str) -> None:
        if task_id in self.tasks:
            raise ValueError("task already exists")
        self.tasks[task_id] = Task(task_id=task_id)

    def submit(self, miner_id: str, task_id: str, probability: float, reasoning: str) -> None:
        if self._result is not None:
            raise ValueError("epoch is already finished")
        miner = self.miners.get(miner_id)
        if miner is None:
            raise ValueError("unknown miner")
        if miner.status != "active":
            raise ValueError("miner is not active")
        task = self.tasks.get(task_id)
        if task is None:
            raise ValueError("unknown task")
        if task.label is not None:
            raise ValueError("task is already confirmed")
        if any(item.miner_id == miner_id for item in task.submissions):
            raise ValueError("miner already submitted")
        if isinstance(probability, bool) or not isinstance(probability, (int, float)):
            raise ValueError("probability must be a number from 0 to 1")
        if probability < 0 or probability > 1:
            raise ValueError("probability must be a number from 0 to 1")
        if not isinstance(reasoning, str) or not reasoning.strip():
            raise ValueError("reasoning is empty")
        if len(reasoning) > 2000:
            raise ValueError("reasoning is too long")
        self._sequence += 1
        task.submissions.append(
            Submission(
                miner_id=miner_id,
                probability=float(probability),
                reasoning=reasoning.strip(),
                sequence=self._sequence,
            )
        )

    def confirm(self, task_id: str, label: int, confirmer: str) -> None:
        if self._result is not None:
            raise ValueError("epoch is already finished")
        if confirmer in self.miners:
            raise ValueError("a miner cannot confirm a task")
        if label not in (0, 1):
            raise ValueError("label must be 0 or 1")
        task = self.tasks.get(task_id)
        if task is None:
            raise ValueError("unknown task")
        if task.label is not None:
            raise ValueError("task is already confirmed")
        if not isinstance(confirmer, str) or not confirmer.strip():
            raise ValueError("confirmer is required")
        task.label = label

    def release_deposit(self, miner_id: str) -> float:
        miner = self.miners.get(miner_id)
        if miner is None:
            raise ValueError("unknown miner")
        if miner.status != "active":
            raise ValueError("miner is not active")
        if any(miner_id == item.miner_id and task.label is None for task in self.tasks.values() for item in task.submissions):
            raise ValueError("miner has an unconfirmed submission")
        amount = miner.deposit
        miner.deposit = 0.0
        miner.status = "released"
        return amount

    def finish(self) -> dict:
        if self._result is not None:
            return self._result
        self._score_tasks()
        penalized = self._collusion_ids()
        for miner_id in penalized:
            self.miners[miner_id].flags.add("collusion penalty")
        scores = {miner_id: self._score_of(miner, miner_id in penalized) for miner_id, miner in self.miners.items()}
        honest = self._honest_weights(scores)
        self._publish_weights(honest)
        shares, owner_reward, miner_pool = self._consensus()
        self._pay_emissions(shares, miner_pool)
        self._pay_fees(penalized)
        self._events(penalized, shares)
        self._result = self._public(scores, shares, owner_reward, miner_pool)
        return self._result

    def _score_tasks(self) -> None:
        for task in self.tasks.values():
            included: list[Submission] = []
            for submission in task.submissions:
                miner = self.miners[submission.miner_id]
                if miner.status != "active":
                    continue
                included.append(submission)
            task.included = included
            task.copied = mark_copies(included)
            for submission in included:
                miner = self.miners[submission.miner_id]
                copied = submission.miner_id in task.copied
                coverage = rubric_coverage(submission.reasoning, self.checks)
                if task.label is None:
                    miner.provisional.append(PROVISIONAL_CAP * coverage)
                    continue
                miner.confirmed += 1
                brier = brier_score(submission.probability, task.label)
                miner.history.append(
                    {
                        "task_id": task.task_id,
                        "outcome": outcome_of(submission.probability),
                        "brier": brier,
                        "coverage": coverage,
                        "copied": copied,
                    }
                )
                if copied:
                    miner.flags.add("copied")
                    continue
                if confidently_wrong(submission.probability, task.label):
                    self._reduce_deposit(miner)

    def _reduce_deposit(self, miner: Miner) -> None:
        miner.deposit = _num(miner.deposit * (1.0 - SLASH_FRACTION))
        miner.flags.add("deposit reduced")
        if miner.deposit < DEPOSIT_FLOOR:
            self.treasury = _num(self.treasury + miner.deposit)
            miner.deposit = 0.0
            miner.status = "removed"
            miner.flags.add("removed")

    def _collusion_ids(self) -> set[str]:
        ids = [miner.miner_id for miner in self.miners.values() if self._brier_mean(miner) is not None]
        penalized: set[str] = set()
        for index, left_id in enumerate(ids):
            for right_id in ids[index + 1 :]:
                shared = self._shared(left_id, right_id)
                if len(shared) < COLLUSION_MIN_TASKS:
                    continue
                agreement = sum(1 for left, right in shared if left["outcome"] == right["outcome"]) / len(shared)
                if agreement < COLLUSION_AGREEMENT:
                    continue
                left_mean = self._brier_mean(self.miners[left_id])
                right_mean = self._brier_mean(self.miners[right_id])
                if left_mean is None or right_mean is None:
                    continue
                if left_mean < COLLUSION_BRIER and right_mean < COLLUSION_BRIER:
                    penalized.add(left_id)
                    penalized.add(right_id)
        return penalized

    def _shared(self, left_id: str, right_id: str) -> list[tuple[dict, dict]]:
        right = {item["task_id"]: item for item in self.miners[right_id].history if not item["copied"]}
        pairs = []
        for item in self.miners[left_id].history:
            if item["copied"] or item["task_id"] not in right:
                continue
            pairs.append((item, right[item["task_id"]]))
        return pairs

    def _brier_mean(self, miner: Miner) -> float | None:
        values = [item["brier"] for item in miner.history if not item["copied"]]
        if not values:
            return None
        return sum(values) / len(values)

    def _score_of(self, miner: Miner, penalized: bool) -> float | None:
        multiplier = COLLUSION_MULTIPLIER if penalized else 1.0
        confirmed = [
            item["brier"] * item["coverage"] * multiplier
            for item in miner.history
            if not item["copied"]
        ]
        if confirmed:
            return sum(confirmed) / len(confirmed)
        if miner.history:
            return 0.0
        if miner.provisional:
            return min(PROVISIONAL_CAP, sum(miner.provisional) / len(miner.provisional))
        return None

    def _honest_weights(self, scores: dict[str, float | None]) -> dict[str, dict[str, float]]:
        vectors: dict[str, dict[str, float]] = {}
        for validator in self.validators.values():
            if validator.copy_of:
                continue
            vector: dict[str, float] = {}
            for miner_id in validator.assigned:
                miner = self.miners[miner_id]
                score = scores.get(miner_id)
                eligible = miner.status == "active" and miner.confirmed >= IMMUNITY_CONFIRMED and score is not None
                vector[miner_id] = float(score) if eligible else 0.0
            vectors[validator.validator_id] = vector
        for validator in self.validators.values():
            if not validator.copy_of:
                continue
            source = vectors.get(validator.copy_of)
            if source is None:
                raise ValueError("copy target has no weights")
            vectors[validator.validator_id] = dict(source)
        return vectors

    def reveal(self, validator_id: str, weights: dict[str, float], salt: str, commit: str) -> None:
        """optional path for a validator that publishes its own vector.

        the scripted epoch commits inside finish. tests use this to prove a
        mismatched reveal is rejected. call it before finish.
        """
        validator = self.validators.get(validator_id)
        if validator is None:
            raise ValueError("unknown validator")
        validator.manual = True
        validator.commit = commit
        if commit_hash(validator_id, self.epoch, weights, salt) != commit:
            validator.status = "rejected"
            validator.reason = "commit mismatch"
            validator.weights = {}
            validator.copy_of = None
            return
        status, kept, reason = adjudicate_weights(validator.assigned, weights)
        validator.status = status
        validator.weights = kept
        validator.reason = reason

    def _publish_weights(self, vectors: dict[str, dict[str, float]]) -> None:
        for validator in self.validators.values():
            if validator.manual:
                continue
            submitted = vectors[validator.validator_id]
            validator.commit = commit_hash(validator.validator_id, self.epoch, submitted, validator.salt)
            status, kept, reason = adjudicate_weights(validator.assigned, submitted)
            validator.status = status
            validator.weights = kept
            validator.reason = reason

    def _consensus(self) -> tuple[dict[str, float], float, float]:
        weighted: dict[str, float] = {}
        power: dict[str, float] = {}
        for validator in self.validators.values():
            if validator.status != "accepted":
                continue
            for miner_id, weight in validator.weights.items():
                if miner_id not in validator.assigned:
                    continue
                weighted[miner_id] = weighted.get(miner_id, 0.0) + weight * validator.power
                power[miner_id] = power.get(miner_id, 0.0) + validator.power
        means = {miner_id: weighted[miner_id] / power[miner_id] for miner_id in weighted}
        total = sum(means.values())
        if total <= 0:
            return {miner_id: 0.0 for miner_id in self.miners}, 0.0, 0.0
        shares = {miner_id: means.get(miner_id, 0.0) / total for miner_id in self.miners}
        owner_reward = self.pool * self.owner_share
        miner_pool = self.pool - owner_reward
        return shares, owner_reward, miner_pool

    def _pay_emissions(self, shares: dict[str, float], miner_pool: float) -> None:
        if miner_pool <= 0:
            self.treasury = _num(self.treasury + self.pool)
            return
        self._emission = {miner_id: miner_pool * share for miner_id, share in shares.items()}

    def _pay_fees(self, penalized: set[str]) -> None:
        accepted = [validator for validator in self.validators.values() if validator.status == "accepted"]
        for task in self.tasks.values():
            if task.label is None:
                continue
            qualities: dict[str, float] = {}
            multiplier = {miner_id: COLLUSION_MULTIPLIER if miner_id in penalized else 1.0 for miner_id in self.miners}
            for submission in task.included:
                if submission.miner_id in task.copied:
                    continue
                record = next(
                    item
                    for item in self.miners[submission.miner_id].history
                    if item["task_id"] == task.task_id
                )
                quality = record["brier"] * record["coverage"] * multiplier[submission.miner_id]
                if quality > 0:
                    qualities[submission.miner_id] = quality
            miner_part = TASK_FEE * MINER_FEE_SHARE
            validator_part = TASK_FEE * VALIDATOR_FEE_SHARE
            total_quality = sum(qualities.values())
            if total_quality > 0:
                for miner_id, quality in qualities.items():
                    self.miners[miner_id].fees = _num(
                        self.miners[miner_id].fees + miner_part * quality / total_quality
                    )
            else:
                self.treasury = _num(self.treasury + miner_part)
            if accepted:
                share = validator_part / len(accepted)
                for validator in accepted:
                    validator.fees = _num(validator.fees + share)
            else:
                self.treasury = _num(self.treasury + validator_part)

    def _events(self, penalized: set[str], shares: dict[str, float]) -> None:
        copied = sorted(miner.miner_id for miner in self.miners.values() if "copied" in miner.flags)
        if copied:
            self.events.append(
                "copied answers score 0. the earliest distinct answer keeps the task. "
                + ", ".join(copied)
                + "."
            )
        if penalized:
            names = ", ".join(sorted(penalized))
            self.events.append(
                names
                + " agreed on low-scoring answers often enough to take a collusion penalty."
            )
        for miner in self.miners.values():
            if "removed" in miner.flags:
                self.events.append(
                    miner.miner_id
                    + " was confidently wrong. the commitment deposit was reduced until it fell below the floor. the remainder stays in the treasury and is not returned."
                )
            elif "deposit reduced" in miner.flags:
                self.events.append(
                    miner.miner_id + " was confidently wrong. the commitment deposit was reduced."
                )
            if miner.status == "active" and 0 < miner.confirmed < IMMUNITY_CONFIRMED:
                miner.flags.add("warming up")
                self.events.append(
                    miner.miner_id
                    + f" has {miner.confirmed} confirmed reviews and is warming up until {IMMUNITY_CONFIRMED}."
                )
        for validator in self.validators.values():
            if validator.status == "dropped" and validator.reason == "weight copy":
                self.events.append(
                    validator.validator_id
                    + " copied another validator's weights and was dropped for this epoch."
                )
            elif validator.status == "dropped":
                self.events.append(validator.validator_id + " was dropped. " + validator.reason + ".")
            elif validator.status == "rejected":
                self.events.append(validator.validator_id + " was rejected. " + validator.reason + ".")
        leader = max(shares, key=lambda miner_id: (shares[miner_id], miner_id), default="")
        if leader and shares.get(leader, 0) > 0:
            self.events.append(leader + " has the largest emission share and gets rewarded for the calibrated answers.")

    def _public(
        self,
        scores: dict[str, float | None],
        shares: dict[str, float],
        owner_reward: float,
        miner_pool: float,
    ) -> dict:
        emission = getattr(self, "_emission", {miner_id: 0.0 for miner_id in self.miners})
        miners = []
        for miner in self.miners.values():
            score = scores.get(miner.miner_id)
            miners.append(
                {
                    "id": miner.miner_id,
                    "name": miner.name,
                    "summary": miner.summary,
                    "deposit": _num(miner.deposit),
                    "status": miner.status,
                    "confirmed": miner.confirmed,
                    "score": None if score is None else _num(score),
                    "share": _num(shares.get(miner.miner_id, 0.0)),
                    "emission": _num(emission.get(miner.miner_id, 0.0)),
                    "fees": _num(miner.fees),
                    "flags": sorted(miner.flags),
                }
            )
        miners.sort(key=lambda item: (-item["emission"], -item["fees"], item["id"]))
        for rank, item in enumerate(miners, start=1):
            item["rank"] = rank
        validators = []
        for validator in self.validators.values():
            validators.append(
                {
                    "id": validator.validator_id,
                    "status": validator.status,
                    "reason": validator.reason,
                    "power": validator.power,
                    "assigned": sorted(validator.assigned),
                    "fees": _num(validator.fees),
                    "commit": validator.commit,
                }
            )
        fee_total = _num(
            sum(item["fees"] for item in miners)
            + sum(item["fees"] for item in validators)
        )
        return {
            "title": "scripted epoch",
            "disclaimer": (
                "These miners are scripted. This board is not a judgment of an uploaded photo. "
                "Units are runtime accounting units, not TAO. No subnet weight was submitted."
            ),
            "epoch": self.epoch,
            "tasks": len(self.tasks),
            "confirmed_tasks": sum(1 for task in self.tasks.values() if task.label is not None),
            "pool": self.pool,
            "owner_reward": _num(owner_reward),
            "miner_pool": _num(miner_pool),
            "treasury": _num(self.treasury),
            "review_fees": fee_total,
            "hyperparameters": hyperparameters(),
            "miners": miners,
            "validators": validators,
            "events": list(self.events),
        }


def run_scripted_market() -> dict:
    """eight confirmed proofs, judged after the fact, with one copied validator."""
    market = Market(list(CHECKS), epoch=1)
    roster = [
        ("honest", "Honest", "Reports a probability close to the later confirmation."),
        ("always-pass", "Always pass", "Reports pass at 0.99 on every photo."),
        ("echo", "Echo", "Agrees with always pass, with different wording."),
        ("abstain", "Abstain", "Reports 0.50 every time."),
        ("copier", "Copier", "Repeats the honest answer after it is in."),
        ("newcomer", "Newcomer", "Two confirmed reviews. Still warming up."),
        ("confident-wrong", "Confident and wrong", "Sure of the wrong side."),
    ]
    for miner_id, name, summary in roster:
        market.register_miner(miner_id, MIN_DEPOSIT, name=name, summary=summary)
    texts = {
        "honest": "the person is outside. shoes are visible. method honest.",
        "always-pass": "the person is outside. shoes are visible. method always.",
        "echo": "the person is outside. shoes are visible. method echo.",
        "abstain": "the person is outside. shoes are visible. method abstain.",
        "newcomer": "the person is outside. shoes are visible. method new.",
        "confident-wrong": "the person is outside. shoes are visible. method inverted.",
    }
    for index, label in enumerate(LABELS):
        task_id = f"task-{index + 1}"
        market.post_task(task_id)
        reports = {
            "honest": 0.92 if label == 1 else 0.08,
            "always-pass": 0.99,
            "echo": 0.97,
            "abstain": 0.50,
            "newcomer": 0.92 if label == 1 else 0.08,
            "confident-wrong": 0.01 if label == 1 else 0.99,
        }
        order = ["honest", "always-pass", "echo", "abstain", "copier", "newcomer", "confident-wrong"]
        for miner_id in order:
            if miner_id == "newcomer" and index >= 2:
                continue
            if miner_id == "copier":
                probability = reports["honest"]
                reasoning = texts["honest"]
            else:
                probability = reports[miner_id]
                reasoning = texts[miner_id]
            market.submit(miner_id, task_id, probability, reasoning)
        market.confirm(task_id, label, confirmer="operator-uplift")
    market.register_validator("alpha", ["honest", "always-pass", "echo", "copier"], salt="alpha-salt")
    market.register_validator(
        "beta",
        ["abstain", "confident-wrong", "newcomer"],
        salt="beta-salt",
    )
    market.register_validator("gamma", ["abstain"], copy_of="alpha", salt="gamma-salt")
    return market.finish()
