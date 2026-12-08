"""command line for a single review, the demo page, and a live catalog probe."""

import argparse
import json
import os
import sys
from pathlib import Path

from uplift_verifier.config import load_settings
from uplift_verifier.demo import serve
from uplift_verifier.http_client import UrllibTransport, decode_json
from uplift_verifier.service import ReviewService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uplift-verifier")
    sub = parser.add_subparsers(dest="command", required=True)

    review = sub.add_parser("review", help="review one photo")
    review.add_argument("--mode", choices=["auto", "mock", "live"], help="override UPLIFT_MODE")
    review.add_argument("--photo", required=True, type=Path)
    review.add_argument("--goal", required=True)
    review.add_argument("--rule", action="append", required=True)
    review.add_argument("--fixture", action="store_true", help="use the shipped sample answer")
    review.add_argument(
        "--force-timeout", action="store_true", help="skip the vision call and use the fallback"
    )

    serve_cmd = sub.add_parser("serve", help="open the local demo page")
    serve_cmd.add_argument("--mode", choices=["auto", "mock", "live"], help="override UPLIFT_MODE")
    serve_cmd.add_argument("--host", default="127.0.0.1")
    serve_cmd.add_argument("--port", type=int, default=8765)

    probe = sub.add_parser("probe", help="check the public chutes catalog and whether keys are set")
    probe.add_argument("--mode", choices=["auto", "mock", "live"], help="override UPLIFT_MODE")

    epoch = sub.add_parser("epoch", help="run the scripted validator epoch")
    epoch.add_argument("--mode", choices=["auto", "mock", "live"], help="override UPLIFT_MODE")

    args = parser.parse_args(argv)
    if args.mode:
        os.environ["UPLIFT_MODE"] = args.mode
    try:
        settings = load_settings(Path.cwd() / ".env")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.command == "probe":
        return _probe(settings)
    if args.command == "epoch":
        return _epoch()
    service = ReviewService(settings)
    if args.command == "serve":
        return _serve(service, args.host, args.port)
    return _review(service, args)


def _review(service: ReviewService, args) -> int:
    try:
        image = args.photo.read_bytes()
        result = service.review(
            image=image,
            goal=args.goal,
            rules=args.rule,
            force_timeout=args.force_timeout,
            use_fixture=args.fixture,
        )
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


def _serve(service: ReviewService, host: str, port: int) -> int:
    try:
        server = serve(service, host, port)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    bound_host, bound_port = server.server_address[:2]
    print(f"demo at http://{bound_host}:{bound_port}")
    if service.chutes.live or service.yugos.live or service.settings.central_is_configured():
        print("a key is set. keep this page on localhost so other people cannot spend it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")
    finally:
        server.server_close()
    return 0


def _epoch() -> int:
    from uplift_verifier.incentive.market import run_scripted_market

    print(json.dumps(run_scripted_market(), indent=2))
    return 0


def _probe(settings) -> int:
    print(f"mode {settings.mode}")
    print(f"chutes key {'set' if settings.chutes_api_key else 'not set'}")
    print(f"yugos key {'set' if settings.yugos_api_key else 'not set'}")
    print(f"central reviewer {'set' if settings.central_is_configured() else 'not set'}")
    print(f"chutes would run {'live' if settings.chutes_is_live() else 'mock'}")
    print(f"yugos would run {'live' if settings.yugos_is_live() else 'mock'}")
    url = f"{settings.chutes_base_url}/models"
    try:
        status, raw = UrllibTransport().get(url, {}, 15)
    except Exception as exc:
        print(f"chutes catalog request failed: {exc}")
        return 1
    print(f"GET {url} {status}")
    if status != 200:
        return 1
    try:
        payload = decode_json(raw)
    except Exception as exc:
        print(f"chutes catalog was not json: {exc}")
        return 1
    from uplift_verifier.chutes import summarize_catalog

    summary = summarize_catalog(payload, settings.chutes_model)
    print(
        f"models {summary['model_count']}, with image input {summary['image_input_count']}"
    )
    if summary["default_model_ready"]:
        print(f"{settings.chutes_model} lists image input")
    else:
        print(f"{settings.chutes_model} is not listed with image input")
        return 1
    return 0
