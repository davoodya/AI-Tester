"""Command-line front-end for AI Tester."""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import replace
from collections import defaultdict
from collections.abc import Callable, Sequence

from .engine import (
    DEFAULT_CONCURRENCY,
    DEFAULT_MAX_TOKENS,
    DEFAULT_TEMPERATURE,
    InputValidationError,
    Result,
    TestRequest,
    Transport,
    list_models,
    parse_items,
    preflight_models,
    run_matrix,
)
from .export import build_document, json_text, write_csv, write_json
from .history import HistoryStore

DEFAULT_MESSAGE = "Reply only: OK"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ai_tester",
        description="Test OpenAI-compatible text-completions endpoints.",
    )
    parser.add_argument("-t", "--type", dest="api_type", metavar="TYPE")
    parser.add_argument("-u", "--url", dest="base_url", metavar="URL")
    parser.add_argument("-k", "--key", dest="api_key", metavar="KEY")
    parser.add_argument(
        "-m", "--model", dest="model", metavar="MODEL", help="comma-separated list or file path"
    )
    parser.add_argument(
        "-M", "--message", dest="message", metavar="MESSAGE", help="comma-separated list or file path"
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=DEFAULT_CONCURRENCY,
        metavar="N",
        help=f"maximum concurrent model conversations (default: {DEFAULT_CONCURRENCY})",
    )
    parser.add_argument(
        "--proxy",
        metavar="SCHEMA://IP:PORT",
        help="route both HTTP and HTTPS requests through this proxy; blank means direct",
    )
    parser.add_argument(
        "--stream", action="store_true", help="render streamed tokens as they arrive"
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=DEFAULT_TEMPERATURE,
        metavar="N",
        help=f"sampling temperature (default: {DEFAULT_TEMPERATURE})",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=DEFAULT_MAX_TOKENS,
        metavar="N",
        help=f"maximum generated tokens (default: {DEFAULT_MAX_TOKENS})",
    )
    parser.add_argument("--top-p", type=float, metavar="N", help="nucleus sampling value")
    parser.add_argument(
        "--system-prompt", metavar="TEXT", help="optional system/developer instruction"
    )
    parser.add_argument(
        "--reasoning-effort",
        metavar="VALUE",
        help="High, Medium, Low, Extra High, XHigh, MAX, Ultra, or a custom literal",
    )
    parser.add_argument("--last", "-l", action="store_true", help="replay the most recent stored request")
    parser.add_argument("--models-only", action="store_true", help="list provider models without sending chat")
    parser.add_argument("--json", action="store_true", help="print one structured JSON document")
    parser.add_argument(
        "--export-json", metavar="PATH", help="write the run JSON document to PATH"
    )
    parser.add_argument(
        "--export-csv", metavar="PATH", help="write one CSV row per result to PATH"
    )
    parser.add_argument(
        "--history-db",
        default="ai-tester.db",
        metavar="PATH",
        help="SQLite history path (default: ai-tester.db; contains the API key)",
    )
    return parser


def parse_list(value: str) -> list[str]:
    """Read non-empty items from a file or comma-separated input."""
    return parse_items(value)


def _prompt(
    input_fn: Callable[[str], str], prompt: str, default: str | None = None
) -> str:
    suffix = f" [{default}]" if default is not None else ""
    value = input_fn(f"{prompt}{suffix}: ").strip()
    if not value and default is not None:
        return default
    return value


def _print_results(results: list[Result]) -> None:
    grouped: dict[str, list[Result]] = defaultdict(list)
    for result in results:
        grouped[result.model].append(result)

    for model, model_results in grouped.items():
        print(f"Model: {model}")
        for result in model_results:
            print(f"  Turn {result.message_index + 1}/{len(model_results)}")
            if result.warning:
                print(f"    Warning: {result.warning}")
            if result.error is not None:
                print(f"    Error ({result.error_kind or 'unknown'}): {result.error}")
                if result.http_status is not None:
                    print(f"    HTTP status: {result.http_status}")
                if result.error_explanation:
                    print(f"    Why: {result.error_explanation}")
                if result.raw_error_body is not None:
                    print("    Provider response:")
                    print(result.raw_error_body)
            else:
                print(f"    Response: {result.response_text}")
                print(f"    Latency: {result.latency_ms} ms")
                print(f"    Prompt tokens: {_format_usage(result.input_tokens)}")
                print(f"    Completion tokens: {_format_usage(result.output_tokens)}")


def _format_usage(value: int | None) -> str:
    return "not reported" if value is None else str(value)


def _print_models(listing) -> None:
    if listing.error_kind is not None:
        print(f"Model listing failed ({listing.error_kind}).", file=sys.stderr)
        if listing.error_explanation:
            print(f"Why: {listing.error_explanation}", file=sys.stderr)
        if listing.raw_error_body is not None:
            print(listing.raw_error_body, file=sys.stderr)
        return
    print(f"Available models ({listing.source_path or 'unknown source'}):")
    for model in listing.models:
        print(f"  - {model}")


def main(
    argv: Sequence[str] | None = None,
    *,
    input_fn: Callable[[str], str] = input,
    transport: Transport | None = None,
    sleep_fn: Callable[[float], None] | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    history = HistoryStore(args.history_db)

    try:
        if args.last:
            request = history.latest_request()
            if request is None:
                print("No stored request found in history.", file=sys.stderr)
                return 1
        else:
            api_type = args.api_type
            if api_type is None:
                print("Select API type:\n  1 -> OpenAI Compatible\n  2 -> Anthropic Compatible")
                api_type = _prompt(input_fn, "Enter choice (1 or 2)")

            base_url = args.base_url
            if base_url is None:
                base_url = _prompt(input_fn, "Enter Base URL")

            api_key = args.api_key
            if api_key is None:
                api_key = _prompt(input_fn, "Enter API Key")

            if args.models_only:
                request = TestRequest(
                    compatibility=api_type,
                    base_url=base_url,
                    api_key=api_key,
                    model="models-only",
                    message="models-only",
                )
                listing = list_models(request, transport=transport)
                _print_models(listing)
                return 1 if listing.error_kind is not None else 0

            model = args.model
            if model is None:
                model = _prompt(input_fn, "Enter Model name(s) or file path")

            message = args.message
            if message is None:
                message = _prompt(input_fn, "Enter Message(s) or file path", DEFAULT_MESSAGE)

            request = TestRequest(
                compatibility=api_type,
                base_url=base_url,
                api_key=api_key,
                model=model,
                message=message,
                stream=args.stream,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                top_p=args.top_p,
                system_prompt=args.system_prompt,
                reasoning_effort=args.reasoning_effort,
                proxy=args.proxy,
                on_stream_chunk=(
                    (lambda text: print(text, end="", flush=True)) if args.stream else None
                ),
            )
        if args.stream:
            request = replace(
                request,
                on_stream_chunk=lambda text: print(text, end="", flush=True),
            )
        preflight_models(
            request,
            transport=transport,  # type: ignore[arg-type]
            warning_callback=(lambda message: print(message, file=sys.stderr))
            if args.json
            else print,
        )
        results = run_matrix(
            request,
            transport=transport,
            concurrency=args.concurrency,
            sleep_fn=sleep_fn or time.sleep,
        )
        history.save_run(request, results)
        if args.export_json:
            write_json(args.export_json, build_document(request, results))
        if args.export_csv:
            write_csv(args.export_csv, results)
        if args.stream:
            print()
        if args.json:
            print(json_text(build_document(request, results)), end="")
    except (EOFError, KeyboardInterrupt):
        print("Input cancelled by user.", file=sys.stderr)
        return 1
    except (InputValidationError, OSError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        return 1 if any(result.error is not None for result in results) else 0
    _print_results(results)
    return 1 if any(result.error is not None for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
