"""Shared machine-readable serialization and export helpers."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable

from .engine import Result, TestRequest, parse_items


CSV_FIELDS = (
    "model",
    "message_index",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "status",
)


def _error_payload(result: Result) -> dict[str, Any] | None:
    if result.error is None:
        return None
    return {
        "message": result.error,
        "status_code": result.http_status,
        "explanation": result.error_explanation,
        "provider_error": result.raw_error_body,
        "kind": result.error_kind,
    }


def result_document(result: Result, *, message_preview: str) -> dict[str, Any]:
    """Serialize one result using the shared JSON result contract."""
    return {
        "model": result.model,
        "message_index": result.message_index,
        "message_preview": message_preview,
        "response_text": result.response_text,
        "latency_ms": result.latency_ms,
        "input_tokens": result.input_tokens if result.usage_reported else None,
        "output_tokens": result.output_tokens if result.usage_reported else None,
        "usage_reported": result.usage_reported,
        "error": _error_payload(result),
    }


def build_document(request: TestRequest, results: Iterable[Result]) -> dict[str, Any]:
    """Build the one structured document shared by run and history exports."""
    messages = parse_items(request.message)
    result_items = [
        result_document(
            result,
            message_preview=(
                messages[result.message_index]
                if result.message_index < len(messages)
                else request.message
            ),
        )
        for result in results
    ]
    reported_input = [item["input_tokens"] for item in result_items if item["input_tokens"] is not None]
    reported_output = [item["output_tokens"] for item in result_items if item["output_tokens"] is not None]
    return {
        "compatibility": request.compatibility,
        "base_url": request.base_url,
        "proxy": request.proxy,
        "models": parse_items(request.model),
        "results": result_items,
        "summary": {
            "total_calls": len(result_items),
            "failed": sum(item["error"] is not None for item in result_items),
            "total_input_tokens": sum(reported_input) if reported_input else None,
            "total_output_tokens": sum(reported_output) if reported_output else None,
        },
    }


def json_text(document: dict[str, Any]) -> str:
    """Return stable, human-diffable JSON with non-ASCII text preserved."""
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def write_json(path: str | Path, document: dict[str, Any]) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json_text(document), encoding="utf-8")
    return destination


def write_csv(path: str | Path, results: Iterable[Result]) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for result in results:
            writer.writerow(
                {
                    "model": result.model,
                    "message_index": result.message_index,
                    "latency_ms": result.latency_ms,
                    "input_tokens": result.input_tokens if result.usage_reported else None,
                    "output_tokens": result.output_tokens if result.usage_reported else None,
                    "status": "error" if result.error is not None else "ok",
                }
            )
    return destination
