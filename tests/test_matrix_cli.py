from pathlib import Path

import pytest

from ai_tester.cli import main, parse_list
from tests.test_matrix import MatrixTransport


def test_parse_list_accepts_comma_separated_values() -> None:
    assert parse_list(" a, b ,, a ") == ["a", "b", "a"]


def test_parse_list_reads_file_with_comments_and_blanks(tmp_path: Path) -> None:
    source = tmp_path / "items.txt"
    source.write_text("# models\n\na\n  b  \n# ignored\nc\n", encoding="utf-8")

    assert parse_list(str(source)) == ["a", "b", "c"]


def test_cli_runs_cross_product_and_groups_results_by_model(capsys) -> None:
    transport = MatrixTransport()
    exit_code = main(
        [
            "-t", "1",
            "-u", "https://provider.example/v1",
            "-k", "secret",
            "-m", "a,b",
            "-M", "one,two",
            "--concurrency", "2",
        ],
        transport=transport,
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Model: a" in output
    assert "Turn 1/2" in output
    assert "Turn 2/2" in output
    assert "Model: b" in output
    assert "a:1" in output
    assert "b:1" in output
    assert len(transport.calls) == 4


def test_cli_reports_failure_and_exits_one_while_remaining_model_runs(capsys) -> None:
    transport = MatrixTransport(fail_models={"a"})

    exit_code = main(
        [
            "-t", "1",
            "-u", "https://provider.example/v1",
            "-k", "secret",
            "-m", "a,b",
            "-M", "one,two",
        ],
        transport=transport,
    )

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "Model: a" in output
    assert "Model: b" in output
    assert "model a failed" in output
    assert len(transport.calls) == 4


def test_cli_accepts_model_and_message_files(tmp_path: Path, capsys) -> None:
    models = tmp_path / "models.txt"
    messages = tmp_path / "messages.txt"
    models.write_text("# models\na\nb\n", encoding="utf-8")
    messages.write_text("# messages\none\ntwo\n", encoding="utf-8")
    transport = MatrixTransport()

    exit_code = main(
        [
            "-t", "1",
            "-u", "https://provider.example/v1",
            "-k", "secret",
            "-m", str(models),
            "-M", str(messages),
        ],
        transport=transport,
    )

    assert exit_code == 0
    assert len(transport.calls) == 4
    assert sorted(call.model for call in transport.calls) == ["a", "a", "b", "b"]
    assert sorted(call.message for call in transport.calls) == ["one", "one", "two", "two"]


def test_cli_rejects_invalid_concurrency(capsys) -> None:
    transport = MatrixTransport()
    exit_code = main(
        [
            "-t", "1",
            "-u", "https://provider.example/v1",
            "-k", "secret",
            "-m", "a",
            "-M", "one",
            "--concurrency", "0",
        ],
        transport=transport,
    )

    assert exit_code == 1
    assert "Concurrency" in capsys.readouterr().err
    assert transport.calls == []
