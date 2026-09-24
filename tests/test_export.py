import csv
import json
from pathlib import Path

from ai_tester.engine import Result, TestRequest
from ai_tester.export import build_document, json_text, write_csv, write_json


def request() -> TestRequest:
    return TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model-a,model-b",
        message="first,second",
        proxy="http://127.0.0.1:8080",
    )


def results() -> list[Result]:
    return [
        Result("model-a", 0, "A", 12.5, 7, 3, True),
        Result(
            "model-b",
            1,
            "",
            20.0,
            None,
            None,
            False,
            error="HTTP 400",
            error_kind="http",
            http_status=400,
            error_explanation="Bad request",
            raw_error_body='{"error":"bad"}',
        ),
    ]


def test_json_document_matches_contract_and_round_trips() -> None:
    document = build_document(request(), results())
    parsed = json.loads(json_text(document))

    assert parsed["compatibility"] == "openai"
    assert parsed["base_url"] == "https://provider.example/v1"
    assert parsed["proxy"] == "http://127.0.0.1:8080"
    assert parsed["models"] == ["model-a", "model-b"]
    assert parsed["results"][0] == {
        "model": "model-a",
        "message_index": 0,
        "message_preview": "first",
        "response_text": "A",
        "latency_ms": 12.5,
        "input_tokens": 7,
        "output_tokens": 3,
        "usage_reported": True,
        "error": None,
    }
    assert parsed["results"][1]["input_tokens"] is None
    assert parsed["results"][1]["output_tokens"] is None
    assert parsed["results"][1]["error"] == {
        "message": "HTTP 400",
        "status_code": 400,
        "explanation": "Bad request",
        "provider_error": '{"error":"bad"}',
        "kind": "http",
    }
    assert parsed["summary"] == {
        "total_calls": 2,
        "failed": 1,
        "total_input_tokens": 7,
        "total_output_tokens": 3,
    }
    assert json.loads(json.dumps(parsed, ensure_ascii=False)) == parsed


def test_json_and_csv_export_write_expected_files(tmp_path: Path) -> None:
    document = build_document(request(), results())

    json_path = write_json(tmp_path / "run.json", document)
    csv_path = write_csv(tmp_path / "run.csv", results())

    assert json.loads(json_path.read_text(encoding="utf-8")) == document
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows == [
        {
            "model": "model-a",
            "message_index": "0",
            "latency_ms": "12.5",
            "input_tokens": "7",
            "output_tokens": "3",
            "status": "ok",
        },
        {
            "model": "model-b",
            "message_index": "1",
            "latency_ms": "20.0",
            "input_tokens": "",
            "output_tokens": "",
            "status": "error",
        },
    ]
