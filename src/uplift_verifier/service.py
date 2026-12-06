"""join the rubric subnet, the vision subnet, and the central fallback."""

from dataclasses import asdict, dataclass, field

from uplift_verifier.chutes import SUBNET as CHUTES_NAME
from uplift_verifier.chutes import NETUID as CHUTES_NETUID
from uplift_verifier.chutes import ChutesClient, fixture_body, verdict_from_body
from uplift_verifier.errors import SubnetError, UnusableOutput
from uplift_verifier.fallback import CentralReviewer, reviewer_from_settings
from uplift_verifier.hashing import sha256_hex, verdict_sha256
from uplift_verifier.http_client import clip
from uplift_verifier.images import sniff_image
from uplift_verifier.prompts import local_rubric
from uplift_verifier.yugos import SUBNET as YUGOS_NAME
from uplift_verifier.yugos import NETUID as YUGOS_NETUID
from uplift_verifier.yugos import YugosClient


@dataclass
class Attempt:
    role: str
    subnet: str
    netuid: int | None
    path: str
    ok: bool
    model: str | None = None
    response_sha256: str | None = None
    error: str | None = None
    detail: str | None = None

    def public(self) -> dict:
        return asdict(self)


@dataclass
class ReviewState:
    outcome: str
    confidence: float
    reasoning: str
    path: str
    verdict_sha256: str
    image_sha256: str
    answered_by: Attempt
    rubric: dict
    attempts: list[Attempt] = field(default_factory=list)
    fallback_reason: str | None = None

    def public(self) -> dict:
        return {
            "outcome": self.outcome,
            "confidence": self.confidence,
            "reasoning": self.reasoning,
            "path": self.path,
            "verdict_sha256": self.verdict_sha256,
            "image_sha256": self.image_sha256,
            "answered_by": self.answered_by.public(),
            "rubric": self.rubric,
            "attempts": [item.public() for item in self.attempts],
            "fallback_reason": self.fallback_reason,
        }


class ReviewService:
    def __init__(self, settings, transport=None, reviewer: CentralReviewer | None = None):
        self.settings = settings
        self.yugos = YugosClient(settings, transport)
        self.chutes = ChutesClient(settings, transport)
        self.reviewer = reviewer or reviewer_from_settings(settings, transport)

    def review(
        self,
        *,
        image: bytes,
        goal: str,
        rules: list[str],
        force_timeout: bool = False,
        use_fixture: bool = False,
    ) -> dict:
        goal = goal.strip()
        rules = [rule.strip() for rule in rules if rule and rule.strip()]
        if not goal:
            raise ValueError("goal is required")
        if not rules:
            raise ValueError("at least one rule is required")
        if len(goal) > 200:
            raise ValueError("goal is too long")
        if len(rules) > 20 or any(len(rule) > 300 for rule in rules):
            raise ValueError("rules are too long")
        mime = sniff_image(image)
        image_sha = sha256_hex(image)

        rubric, rubric_attempts, rubric_hash = self._rubric(goal, rules)
        attempts = list(rubric_attempts)

        if use_fixture:
            raw = fixture_body()
            verdict = verdict_from_body(raw)
            attempt = Attempt(
                role="vision",
                subnet=CHUTES_NAME,
                netuid=CHUTES_NETUID,
                path="fixture",
                ok=True,
                model=_model_from_raw(raw, self.settings.chutes_model),
                response_sha256=sha256_hex(raw),
            )
            attempts.append(attempt)
            return self._pack(
                verdict, attempt, rubric, attempts, image_sha, rubric_hash, None
            ).public()

        if force_timeout:
            attempt = Attempt(
                role="vision",
                subnet=CHUTES_NAME,
                netuid=CHUTES_NETUID,
                path="live" if self.chutes.live else "mock",
                ok=False,
                model=self.settings.chutes_model,
                error="timed out",
                detail="demo switch forced a timeout before the vision call",
            )
            attempts.append(attempt)
            return self._fallback(
                goal, rules, rubric, image, mime, attempts, image_sha, rubric_hash, "timed out"
            ).public()

        try:
            raw, verdict, path = self.chutes.complete(goal, rules, rubric, image, mime)
        except SubnetError as exc:
            attempt = _failed_attempt("vision", CHUTES_NAME, CHUTES_NETUID, self.chutes.live, self.settings.chutes_model, exc)
            attempts.append(attempt)
            return self._fallback(
                goal, rules, rubric, image, mime, attempts, image_sha, rubric_hash, attempt.error or "subnet error"
            ).public()

        attempt = Attempt(
            role="vision",
            subnet=CHUTES_NAME,
            netuid=CHUTES_NETUID,
            path=path,
            ok=True,
            model=_model_from_raw(raw, self.settings.chutes_model),
            response_sha256=sha256_hex(raw),
        )
        attempts.append(attempt)
        return self._pack(
            verdict, attempt, rubric, attempts, image_sha, rubric_hash, None
        ).public()

    def _rubric(self, goal: str, rules: list[str]) -> tuple[dict, list[Attempt], str | None]:
        try:
            raw, rubric, path = self.yugos.complete(goal, rules)
        except SubnetError as exc:
            failed = _failed_attempt(
                "rubric", YUGOS_NAME, YUGOS_NETUID, self.yugos.live, self.settings.yugos_model, exc
            )
            note = "local rubric used because subnet 34 did not return a usable rubric"
            rubric = local_rubric(goal, rules, note)
            rubric["source"] = "local"
            local_attempt = Attempt(
                role="rubric",
                subnet="local",
                netuid=None,
                path="local",
                ok=True,
                detail=note,
            )
            return rubric, [failed, local_attempt], failed.response_sha256
        rubric = dict(rubric)
        rubric["source"] = "yugos"
        attempt = Attempt(
            role="rubric",
            subnet=YUGOS_NAME,
            netuid=YUGOS_NETUID,
            path=path,
            ok=True,
            model=_model_from_raw(raw, self.settings.yugos_model),
            response_sha256=sha256_hex(raw),
        )
        return rubric, [attempt], attempt.response_sha256

    def _fallback(
        self,
        goal,
        rules,
        rubric,
        image,
        mime,
        attempts,
        image_sha,
        rubric_hash,
        reason,
    ) -> ReviewState:
        try:
            raw, verdict = self.reviewer.review(
                goal=goal, rules=rules, rubric=rubric, image=image, mime=mime
            )
            error = None
            detail = None
        except (SubnetError, UnusableOutput) as exc:
            from uplift_verifier.fallback import FailClosedReviewer

            raw, verdict = FailClosedReviewer().review(
                goal=goal, rules=rules, rubric=rubric, image=image, mime=mime
            )
            error = type(exc).__name__
            detail = clip(str(exc))
        attempt = Attempt(
            role="verdict",
            subnet="central",
            netuid=None,
            path="fallback",
            ok=True,
            model=_model_from_raw(raw, getattr(self.reviewer, "name", "central")),
            response_sha256=sha256_hex(raw),
            error=error,
            detail=detail,
        )
        attempts.append(attempt)
        return self._pack(verdict, attempt, rubric, attempts, image_sha, rubric_hash, reason)

    def _pack(
        self,
        verdict: dict,
        answered_by: Attempt,
        rubric: dict,
        attempts: list[Attempt],
        image_sha: str,
        rubric_hash: str | None,
        fallback_reason: str | None,
    ) -> ReviewState:
        digest = verdict_sha256(
            outcome=verdict["outcome"],
            confidence=verdict["confidence"],
            reasoning=verdict["reasoning"],
            subnet=answered_by.subnet,
            netuid=answered_by.netuid,
            model=answered_by.model,
            image_sha256=image_sha,
            rubric_response_sha256=rubric_hash,
        )
        return ReviewState(
            outcome=verdict["outcome"],
            confidence=verdict["confidence"],
            reasoning=verdict["reasoning"],
            path=answered_by.path,
            verdict_sha256=digest,
            image_sha256=image_sha,
            answered_by=answered_by,
            rubric={
                "checks": rubric["checks"],
                "disqualifiers": rubric["disqualifiers"],
                "strictness": rubric["strictness"],
                "notes": rubric.get("notes", ""),
                "source": rubric.get("source", "yugos"),
            },
            attempts=attempts,
            fallback_reason=fallback_reason,
        )


def _model_from_raw(raw: bytes, default: str) -> str:
    try:
        import json

        payload = json.loads(raw.decode("utf-8"))
        model = payload.get("model")
        if isinstance(model, str) and model:
            return model
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        pass
    return default


def _failed_attempt(role, subnet, netuid, live: bool, model: str, exc: Exception) -> Attempt:
    body = getattr(exc, "body", None)
    detail_source = ""
    if isinstance(body, bytes) and body:
        detail_source = body.decode("utf-8", errors="replace")
    elif str(exc):
        detail_source = str(exc)
    return Attempt(
        role=role,
        subnet=subnet,
        netuid=netuid,
        path="live" if live else "mock",
        ok=False,
        model=model,
        response_sha256=sha256_hex(body) if isinstance(body, bytes) else None,
        error=_error_label(exc),
        detail=clip(detail_source) if detail_source else None,
    )


def _error_label(exc: Exception) -> str:
    status = getattr(exc, "status", None)
    if status:
        return f"http {status}"
    text = str(exc).strip() or type(exc).__name__
    return clip(text, 80)
