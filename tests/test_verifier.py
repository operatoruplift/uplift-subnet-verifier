import base64
import json
import threading
from pathlib import Path
from urllib.request import Request, urlopen

import pytest

from uplift_verifier.chutes import fixture_body, mock_completion, summarize_catalog
from uplift_verifier.config import DEFAULT_CHUTES_MODEL, Settings, load_settings
from uplift_verifier.demo import serve
from uplift_verifier.errors import SubnetTimeout, UnusableOutput
from uplift_verifier.fallback import FailClosedReviewer
from uplift_verifier.hashing import sha256_hex, verdict_sha256
from uplift_verifier.images import MAX_IMAGE_BYTES, sample_png, sniff_image
from uplift_verifier.parse import extract_json_object, parse_verdict_text
from uplift_verifier.service import ReviewService
from uplift_verifier.yugos import request_has_image

ROOT = Path(__file__).resolve().parents[1]


def settings(**overrides) -> Settings:
    base = dict(
        mode="mock",
        chutes_api_key="",
        chutes_model=DEFAULT_CHUTES_MODEL,
        chutes_base_url="https://llm.chutes.ai/v1",
        chutes_timeout=5,
        chutes_json_mode=True,
        yugos_api_key="",
        yugos_model="yugos",
        yugos_base_url="https://api.yugos.ai/v1",
        yugos_timeout=5,
        central_base_url="",
        central_api_key="",
        central_model="",
        central_timeout=5,
    )
    base.update(overrides)
    return Settings(**base)


class QueueTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, body, headers, timeout):
        return self._next("POST", url, body, headers, timeout)

    def get(self, url, headers, timeout):
        return self._next("GET", url, None, headers, timeout)

    def _next(self, kind, url, body, headers, timeout):
        self.calls.append(
            {"kind": kind, "url": url, "body": body, "headers": dict(headers), "timeout": timeout}
        )
        if not self.responses:
            raise AssertionError(f"unexpected {kind} {url}")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def catalog():
    return (
        200,
        json.dumps(
            {
                "data": [
                    {
                        "id": DEFAULT_CHUTES_MODEL,
                        "input_modalities": ["text", "image"],
                        "supported_features": ["json_mode"],
                    }
                ]
            }
        ).encode(),
    )


def chat(content: str, model: str = "answered-model") -> tuple[int, bytes]:
    return 200, mock_completion(model=model, content=content, completion_id="chatcmpl-test")


RUBRIC = json.dumps(
    {
        "checks": ["shoes are visible"],
        "disqualifiers": ["the frame is blank"],
        "strictness": "strict",
        "notes": "from the router",
    }
)
VERDICT = json.dumps(
    {"outcome": "pass", "confidence": 0.75, "reasoning": "shoes are in the frame"}
)


def test_mock_review_is_deterministic_and_records_both_subnets():
    service = ReviewService(settings(chutes_api_key="secret-chutes", yugos_api_key="secret-yugos"))
    image = sample_png()
    first = service.review(image=image, goal="morning run", rules=["shoes are visible"])
    second = service.review(image=image, goal="morning run", rules=["shoes are visible"])
    assert first == second
    assert first["path"] == "mock"
    assert first["outcome"] == "fail"
    assert first["answered_by"]["subnet"] == "chutes"
    assert first["answered_by"]["netuid"] == 64
    assert first["attempts"][0]["subnet"] == "yugos"
    assert first["attempts"][0]["netuid"] == 34
    assert first["attempts"][0]["path"] == "mock"
    assert len(first["verdict_sha256"]) == 64
    assert len(first["answered_by"]["response_sha256"]) == 64
    blob = json.dumps(first)
    assert "secret-chutes" not in blob
    assert "secret-yugos" not in blob
    other = service.review(image=sample_png(32), goal="morning run", rules=["shoes are visible"])
    assert other["verdict_sha256"] != first["verdict_sha256"]
    assert other["image_sha256"] != first["image_sha256"]


def test_verdict_hash_matches_the_documented_preimage():
    service = ReviewService(settings())
    image = sample_png()
    result = service.review(image=image, goal="morning run", rules=["outside"])
    rubric_hash = result["attempts"][0]["response_sha256"]
    digest = verdict_sha256(
        outcome=result["outcome"],
        confidence=result["confidence"],
        reasoning=result["reasoning"],
        subnet=result["answered_by"]["subnet"],
        netuid=result["answered_by"]["netuid"],
        model=result["answered_by"]["model"],
        image_sha256=result["image_sha256"],
        rubric_response_sha256=rubric_hash,
    )
    assert digest == result["verdict_sha256"]
    assert result["image_sha256"] == sha256_hex(image)


def test_live_request_shapes_and_success_path():
    transport = QueueTransport(
        [
            chat(RUBRIC, model="router-model"),
            catalog(),
            chat(VERDICT, model=DEFAULT_CHUTES_MODEL),
        ]
    )
    service = ReviewService(
        settings(
            mode="live",
            chutes_api_key="chutes-key",
            yugos_api_key="yugos-key",
        ),
        transport=transport,
    )
    result = service.review(image=sample_png(), goal="morning run", rules=["shoes are visible"])
    assert result["path"] == "live"
    assert result["outcome"] == "pass"
    assert result["confidence"] == 0.75
    assert result["rubric"]["strictness"] == "strict"
    assert result["rubric"]["source"] == "yugos"
    assert result["answered_by"]["model"] == DEFAULT_CHUTES_MODEL
    assert result["attempts"][0]["model"] == "router-model"

    yugos_call, catalog_call, chutes_call = transport.calls
    assert yugos_call["kind"] == "POST"
    assert yugos_call["url"] == "https://api.yugos.ai/v1/chat/completions"
    yugos_body = json.loads(yugos_call["body"])
    assert yugos_body["model"] == "yugos"
    assert yugos_body["temperature"] == 0
    assert "response_format" not in yugos_body
    assert isinstance(yugos_body["messages"][1]["content"], str)
    assert request_has_image(yugos_body) is False
    assert yugos_call["headers"]["Authorization"] == "Bearer yugos-key"
    assert b"yugos-key" not in yugos_call["body"]

    assert catalog_call["kind"] == "GET"
    assert catalog_call["url"].endswith("/models")

    chutes_body = json.loads(chutes_call["body"])
    assert chutes_body["model"] == DEFAULT_CHUTES_MODEL
    assert chutes_body["response_format"] == {"type": "json_object"}
    parts = chutes_body["messages"][1]["content"]
    assert parts[0]["type"] == "text"
    assert "shoes are visible" in parts[0]["text"]
    assert parts[1]["type"] == "image_url"
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert chutes_call["headers"]["Authorization"] == "Bearer chutes-key"
    assert b"chutes-key" not in chutes_call["body"]


def test_unusable_vision_output_falls_back_and_keeps_the_raw_hash():
    bad = mock_completion(model="m", content="not a verdict", completion_id="bad")
    transport = QueueTransport([chat(RUBRIC), catalog(), (200, bad)])
    service = ReviewService(
        settings(mode="live", chutes_api_key="ck", yugos_api_key="yk"),
        transport=transport,
    )
    result = service.review(image=sample_png(), goal="read", rules=["a book is visible"])
    assert result["path"] == "fallback"
    assert result["outcome"] == "fail"
    assert result["answered_by"]["subnet"] == "central"
    assert result["answered_by"]["netuid"] is None
    vision = result["attempts"][1]
    assert vision["ok"] is False
    assert vision["response_sha256"] == sha256_hex(bad)
    assert result["fallback_reason"]
    assert "centralized reviewer" in result["reasoning"]


def test_timeout_uses_a_pluggable_reviewer():
    class Scripted:
        name = "scripted"

        def review(self, **kwargs):
            assert kwargs["image"].startswith(b"\x89PNG")
            verdict = {
                "outcome": "pass",
                "confidence": 0.25,
                "reasoning": "scripted central reviewer looked at the photo",
            }
            raw = json.dumps(verdict).encode()
            return raw, verdict

    service = ReviewService(settings(), reviewer=Scripted())
    result = service.review(
        image=sample_png(),
        goal="gym",
        rules=["inside a gym"],
        force_timeout=True,
    )
    assert result["path"] == "fallback"
    assert result["outcome"] == "pass"
    assert result["answered_by"]["model"] == "scripted"
    assert result["attempts"][-2]["error"] == "timed out"
    assert result["fallback_reason"] == "timed out"


def test_http_error_and_bad_rubric_still_review_the_photo():
    bad_rubric = mock_completion(model="m", content="hello", completion_id="rubric-bad")
    transport = QueueTransport(
        [
            (200, bad_rubric),
            catalog(),
            chat(VERDICT),
        ]
    )
    service = ReviewService(
        settings(mode="live", chutes_api_key="ck", yugos_api_key="yk"),
        transport=transport,
    )
    result = service.review(image=sample_png(), goal="run", rules=["outside"])
    assert result["path"] == "live"
    assert result["rubric"]["source"] == "local"
    assert result["rubric"]["checks"] == ["outside"]
    failed = result["attempts"][0]
    assert failed["subnet"] == "yugos"
    assert failed["ok"] is False
    assert failed["response_sha256"] == sha256_hex(bad_rubric)
    assert result["attempts"][1]["subnet"] == "local"

    denied = b'{"error":"Missing or invalid auth header"}'
    transport = QueueTransport([chat(RUBRIC), catalog(), (401, denied)])
    service = ReviewService(
        settings(mode="live", chutes_api_key="ck", yugos_api_key="yk"),
        transport=transport,
    )
    result = service.review(image=sample_png(), goal="run", rules=["outside"])
    assert result["path"] == "fallback"
    vision = next(item for item in result["attempts"] if item["role"] == "vision")
    assert vision["error"] == "http 401"
    assert vision["response_sha256"] == sha256_hex(denied)


def test_model_without_image_input_does_not_send_the_photo():
    payload = {
        "data": [{"id": DEFAULT_CHUTES_MODEL, "input_modalities": ["text"], "supported_features": []}]
    }
    transport = QueueTransport([chat(RUBRIC), (200, json.dumps(payload).encode())])
    service = ReviewService(
        settings(mode="live", chutes_api_key="ck", yugos_api_key="yk"),
        transport=transport,
    )
    result = service.review(image=sample_png(), goal="run", rules=["outside"])
    assert result["path"] == "fallback"
    assert [call["kind"] for call in transport.calls] == ["POST", "GET"]
    assert "image input" in result["attempts"][1]["error"] or "image input" in (
        result["attempts"][1]["detail"] or ""
    )


def test_timeout_exception_from_the_transport():
    transport = QueueTransport([chat(RUBRIC), catalog(), SubnetTimeout("timed out")])
    service = ReviewService(
        settings(mode="live", chutes_api_key="ck", yugos_api_key="yk"),
        transport=transport,
        reviewer=FailClosedReviewer(),
    )
    result = service.review(image=sample_png(), goal="run", rules=["outside"])
    assert result["path"] == "fallback"
    assert result["attempts"][1]["error"] == "timed out"
    assert result["attempts"][1]["response_sha256"] is None


def test_central_reviewer_uses_the_same_image_message_shape():
    transport = QueueTransport(
        [
            chat(RUBRIC),
            catalog(),
            (500, b'{"error":"down"}'),
            chat(VERDICT, model="central-model"),
        ]
    )
    service = ReviewService(
        settings(
            mode="live",
            chutes_api_key="ck",
            yugos_api_key="yk",
            central_base_url="https://central.example/v1",
            central_api_key="central-key",
            central_model="central-model",
        ),
        transport=transport,
    )
    result = service.review(image=sample_png(), goal="run", rules=["outside"])
    assert result["outcome"] == "pass"
    assert result["answered_by"]["subnet"] == "central"
    assert result["answered_by"]["model"] == "central-model"
    central_call = transport.calls[-1]
    assert central_call["url"] == "https://central.example/v1/chat/completions"
    body = json.loads(central_call["body"])
    assert body["model"] == "central-model"
    assert "response_format" not in body
    assert body["messages"][1]["content"][1]["type"] == "image_url"
    assert b"central-key" not in central_call["body"]


def test_fixture_is_labeled_and_skips_the_network():
    transport = QueueTransport([])
    service = ReviewService(settings(), transport=transport)
    result = service.review(
        image=sample_png(), goal="run", rules=["outside"], use_fixture=True
    )
    assert transport.calls == []
    assert result["path"] == "fixture"
    assert result["outcome"] == "pass"
    assert "not a judgment" in result["reasoning"]
    parsed = parse_verdict_text(json.loads(fixture_body())["choices"][0]["message"]["content"])
    assert parsed["outcome"] == "pass"


def test_input_validation_and_image_types():
    service = ReviewService(settings())
    with pytest.raises(ValueError, match="rule"):
        service.review(image=sample_png(), goal="run", rules=["  "])
    with pytest.raises(ValueError, match="jpeg"):
        service.review(image=b"not a photo", goal="run", rules=["outside"])
    assert sniff_image(b"GIF89a" + b"\x00" * 8) == "image/gif"
    assert sniff_image(b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"rest") == "image/webp"
    huge = b"\xff\xd8\xff" + b"\x00" * MAX_IMAGE_BYTES
    with pytest.raises(ValueError, match="4 mb"):
        sniff_image(huge)


def test_parser_accepts_fenced_json_and_rejects_bad_scores():
    text = '```json\n{"outcome":"fail","confidence":0,"reasoning":"too dark"}\n```'
    assert parse_verdict_text(text)["outcome"] == "fail"
    prose = 'note {"outcome":"pass","confidence":1,"reasoning":"ok"} trailing'
    assert extract_json_object(prose)["outcome"] == "pass"
    with pytest.raises(UnusableOutput):
        parse_verdict_text('{"outcome":"pass","confidence":80,"reasoning":"too high"}')
    with pytest.raises(UnusableOutput):
        parse_verdict_text('{"outcome":"maybe","confidence":0.2,"reasoning":"no"}')
    with pytest.raises(UnusableOutput):
        parse_verdict_text('{"outcome":"pass","confidence":true,"reasoning":"no"}')
    with pytest.raises(UnusableOutput):
        parse_verdict_text('{"outcome":"pass","confidence":0.2,"reasoning":"  "}')


def test_goal_and_rule_limits():
    service = ReviewService(settings())
    with pytest.raises(ValueError, match="too long"):
        service.review(image=sample_png(), goal="g" * 201, rules=["outside"])
    with pytest.raises(ValueError, match="too long"):
        service.review(image=sample_png(), goal="run", rules=["x"] * 21)


def test_catalog_snapshot_still_lists_the_default_vision_model():
    evidence = json.loads((ROOT / "evidence" / "chutes-vision-models-2026-12-06.json").read_text())
    assert evidence["count_image"] == 18
    assert evidence["count_all"] == 29
    summary = summarize_catalog({"data": evidence["models"]}, DEFAULT_CHUTES_MODEL)
    assert summary["image_input_count"] == 18
    assert summary["default_model_ready"] is True
    probes = json.loads((ROOT / "evidence" / "probes-2026-12-06.json").read_text())
    assert probes["chutes_models"]["status"] == 200
    assert probes["chutes_chat_without_key"]["status"] == 401
    assert probes["yugos_chat_without_key"]["status"] == 401
    assert probes["sn19"]["name"] == "blockmachine"


def test_docs_avoid_em_dashes_and_name_the_sections():
    paths = [
        ROOT / "README.md",
        ROOT / "SUBMISSION.md",
        ROOT / "GTM.md",
        ROOT / "docs" / "subnets.md",
        ROOT / "docs" / "incentive.md",
        ROOT / "src" / "uplift_verifier" / "demo.py",
        ROOT / "src" / "uplift_verifier" / "page.html",
        ROOT / "demo" / "narration.txt",
    ]
    required = [
        "## The problem",
        "## Why Bittensor",
        "## The architecture",
        "## Demo flow",
        "## Impact",
        "## What's next",
        "```mermaid",
        "commitment deposit",
    ]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for heading in required:
        assert heading in readme
    assert "get paid" not in readme.lower()
    incentive = (ROOT / "docs" / "incentive.md").read_text(encoding="utf-8")
    assert "0.18" in incentive
    assert "0.15" in incentive
    assert "commitment deposit" in incentive.lower()
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text
        assert "\u2013" not in text
        lowered = text.lower()
        for banned in ("gamble", "gambling", "wager", "jackpot", "payout", "get paid"):
            assert banned not in lowered, path.name


def test_confirmed_account_count_replaces_the_old_user_figure():
    copy_paths = [
        ROOT / "README.md",
        ROOT / "SUBMISSION.md",
        ROOT / "GTM.md",
        ROOT / "src" / "uplift_verifier" / "page.html",
        ROOT / "demo" / "narration.txt",
        ROOT / "demo" / "make_video.py",
    ]
    old_phrases = (
        "2,000 users",
        "2,000 people",
        "2000 users",
        "2000 people",
        "two thousand",
        "over 2,000",
        "more than 2,000",
    )
    for path in copy_paths:
        text = path.read_text(encoding="utf-8")
        assert "7,150 accounts" in text, path.name
        lowered = text.lower()
        for phrase in old_phrases:
            assert phrase not in lowered, (path.name, phrase)
        assert "\u2014" not in text
        assert "\u2013" not in text


def test_demo_page_reviews_a_photo_and_can_fall_back(tmp_path):
    service = ReviewService(settings())
    server = serve(service, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    base = f"http://{host}:{port}"
    try:
        page = urlopen(base + "/", timeout=5).read().decode()
        assert "subnet 64" in page
        health = json.loads(urlopen(base + "/api/health", timeout=5).read())
        assert health["chutes"]["live"] is False
        assert health["chutes"]["netuid"] == 64
        png = urlopen(base + "/sample-proof.png", timeout=5).read()
        assert png.startswith(b"\x89PNG")
        payload = json.dumps(
            {
                "goal": "morning run",
                "rules": ["outside"],
                "image_base64": "data:image/png;base64," + base64.b64encode(png).decode(),
            }
        ).encode()
        response = urlopen(
            Request(base + "/api/review", data=payload, headers={"Content-Type": "application/json"}),
            timeout=5,
        )
        body = json.loads(response.read())
        assert body["path"] == "mock"
        assert body["answered_by"]["netuid"] == 64
        assert body["verdict_sha256"]
        timeout_payload = json.dumps(
            {
                "goal": "morning run",
                "rules": ["outside"],
                "image_base64": base64.b64encode(png).decode(),
                "force_timeout": True,
            }
        ).encode()
        response = urlopen(
            Request(
                base + "/api/review",
                data=timeout_payload,
                headers={"Content-Type": "application/json"},
            ),
            timeout=5,
        )
        failed = json.loads(response.read())
        assert failed["path"] == "fallback"
        epoch = json.loads(urlopen(base + "/api/epoch", timeout=5).read())
        assert epoch["miners"][0]["id"] == "honest"
        score_payload = json.dumps(
            {
                "outcome": "pass",
                "confidence": 0.9,
                "reasoning": "outside",
                "checks": ["outside"],
                "label": 1,
            }
        ).encode()
        scored = json.loads(
            urlopen(
                Request(base + "/api/score", data=score_payload, headers={"Content-Type": "application/json"}),
                timeout=5,
            ).read()
        )
        assert scored["quality"] > 0.9
        false_timeout = json.dumps(
            {
                "goal": "morning run",
                "rules": ["outside"],
                "image_base64": base64.b64encode(png).decode(),
                "force_timeout": "false",
            }
        ).encode()
        untouched = json.loads(
            urlopen(
                Request(
                    base + "/api/review",
                    data=false_timeout,
                    headers={"Content-Type": "application/json"},
                ),
                timeout=5,
            ).read()
        )
        assert untouched["path"] == "mock"
    finally:
        server.shutdown()
        server.server_close()

    from urllib.error import HTTPError

    server = serve(ReviewService(settings()), "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        with pytest.raises(HTTPError) as caught:
            urlopen(
                Request(
                    f"http://{host}:{port}/api/review",
                    data=b'{"goal":"run","rules":["outside"],"image_base64":"%%%%"}',
                    headers={"Content-Type": "application/json"},
                ),
                timeout=5,
            )
        assert caught.value.code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_cli_review_prints_json(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    photo = tmp_path / "proof.png"
    photo.write_bytes(sample_png())
    monkeypatch.delenv("CHUTES_API_KEY", raising=False)
    monkeypatch.delenv("YUGOS_API_KEY", raising=False)
    from uplift_verifier.cli import main

    code = main(
        [
            "review",
            "--photo",
            str(photo),
            "--goal",
            "morning run",
            "--rule",
            "outside",
            "--mode",
            "mock",
        ]
    )
    assert code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["answered_by"]["netuid"] == 64


def test_cli_epoch_prints_the_honest_miner(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from uplift_verifier.cli import main

    code = main(["epoch", "--mode", "mock"])
    assert code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["miners"][0]["id"] == "honest"
    assert printed["validators"][-1]["status"] == "dropped"


def test_env_file_does_not_override_existing_keys(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("CHUTES_API_KEY=from-file\nUPLIFT_MODE=live\n")
    monkeypatch.setenv("CHUTES_API_KEY", "from-env")
    monkeypatch.delenv("UPLIFT_MODE", raising=False)
    loaded = load_settings(env)
    assert loaded.chutes_api_key == "from-env"
    assert loaded.mode == "live"
