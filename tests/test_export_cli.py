import csv
import json
from pathlib import Path

from ai_tester.cli import main
from ai_tester.engine import TestRequest, TransportResponse, Usage


class Transport:
    def complete(self, request: TestRequest) -> TransportResponse:
        return TransportResponse("OK", Usage(4, 2, True))


def args(tmp_path: Path) -> list[str]:
    return [
        "-t", "1",
        "-u", "https://provider.example/v1",
        "-k", "secret",
        "-m", "model-a",
        "-M", "hello",
        "--history-db", str(tmp_path / "history.db"),
    ]


def test_json_flag_emits_only_valid_json(capsys, tmp_path: Path) -> None:
    exit_code = main(args(tmp_path) + ["--json"], transport=Transport())

    output = capsys.readouterr().out
    document = json.loads(output)
    assert exit_code == 0
    assert document["compatibility"] == "openai"
    assert document["results"][0]["response_text"] == "OK"
    assert "Model: model-a" not in output


def test_json_and_csv_export_paths_write_files(capsys, tmp_path: Path) -> None:
    json_path = tmp_path / "out" / "run.json"
    csv_path = tmp_path / "out" / "run.csv"

    exit_code = main(
        args(tmp_path) + ["--export-json", str(json_path), "--export-csv", str(csv_path)],
        transport=Transport(),
    )

    assert exit_code == 0
    document = json.loads(json_path.read_text(encoding="utf-8"))
    assert document["results"][0]["model"] == "model-a"
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["model"] == "model-a"
    assert rows[0]["status"] == "ok"
    assert "Response: OK" in capsys.readouterr().out
