import pytest

from ai_tester.cli import main
from ai_tester.engine import TransportFailure
from tests.test_errors_retry_proxy import SequenceTransport
from tests.test_matrix import MatrixTransport


def base_args(**overrides):
    args = {
        "-t": "1",
        "-u": "https://provider.example/v1",
        "-k": "secret",
        "-m": "a",
        "-M": "one",
    }
    args.update(overrides)
    flattened = []
    for key, value in args.items():
        flattened.extend((key, value))
    return flattened


def test_cli_renders_http_status_reason_and_raw_provider_body(capsys) -> None:
    failure = TransportFailure(
        kind="http", message="HTTP 404", status=404, body='{"error":"model missing"}'
    )

    exit_code = main(
        base_args(),
        transport=SequenceTransport([failure]),
        sleep_fn=lambda _: None,
    )

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "Error (http): HTTP 404" in output
    assert "HTTP status: 404" in output
    assert "Why:" in output
    assert "Base URL" in output
    assert 'Provider response:\n{"error":"model missing"}' in output


def test_cli_renders_typed_connection_failure(capsys) -> None:
    exit_code = main(
        base_args(),
        transport=SequenceTransport(
            [
                TransportFailure(kind="dns", message="Name or service not known")
                for _ in range(3)
            ]
        ),
        sleep_fn=lambda _: None,
    )

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "Error (dns): Name or service not known" in output
    assert "Why:" in output


def test_cli_passes_proxy_to_engine_request() -> None:
    transport = MatrixTransport()

    exit_code = main(
        base_args(**{"--proxy": "http://127.0.0.1:8080"}),
        transport=transport,
    )

    assert exit_code == 0
    assert transport.calls[0].proxy == "http://127.0.0.1:8080"


def test_cli_rejects_invalid_proxy_before_transport(capsys) -> None:
    transport = MatrixTransport()

    exit_code = main(
        base_args(**{"--proxy": "127.0.0.1:8080"}),
        transport=transport,
    )

    assert exit_code == 1
    assert "proxy" in capsys.readouterr().err
    assert transport.calls == []
