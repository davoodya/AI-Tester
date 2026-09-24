import json
from pathlib import Path

from ai_tester.cli import main
from ai_tester.engine import ModelListResult, TestRequest, TransportResponse, Usage


class ListingChatTransport:
    def __init__(self) -> None:
        self.calls = 0
        self.listed_paths: list[str] = []

    def fetch_models(self, request: TestRequest, path: str):
        self.listed_paths.append(path)
        if path == "/models":
            return ("available-model",)
        raise AssertionError("OpenAI listing must not try the Anthropic fallback path")

    def complete(self, request: TestRequest) -> TransportResponse:
        self.calls += 1
        return TransportResponse(
            text="OK", usage=Usage(input_tokens=3, output_tokens=1)
        )


def base_args() -> list[str]:
    return [
        "-t", "1",
        "-u", "https://provider.example/v1",
        "-k", "secret",
    ]


def test_models_only_lists_models_without_sending_chat(capsys) -> None:
    transport = ListingChatTransport()

    exit_code = main(base_args() + ["--models-only"], transport=transport)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "available-model" in output
    assert transport.calls == 0
    assert transport.listed_paths == ["/models"]


def test_preflight_warns_for_unserved_model_before_chat(capsys) -> None:
    transport = ListingChatTransport()

    exit_code = main(
        base_args() + ["-m", "missing-model", "-M", "hello"], transport=transport
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Warning: requested model(s) not served" in output
    assert "missing-model" in output
    assert transport.calls == 1


def test_last_replays_stored_request_without_prompting(tmp_path: Path, capsys) -> None:
    db_path = tmp_path / "history.db"
    original = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="stored-secret",
        model="model-a,model-b",
        message="one,two",
        temperature=0.6,
        max_tokens=77,
        top_p=0.7,
        system_prompt="Be exact.",
        reasoning_effort="high",
        stream=False,
        proxy="http://127.0.0.1:8080",
    )
    from ai_tester.history import HistoryStore
    from ai_tester.engine import Result

    store = HistoryStore(db_path)
    store.save_run(
        original,
        [
            Result("model-a", 0, "A", 1.0, 1, 1, True),
            Result("model-b", 0, "B", 1.0, 1, 1, True),
        ],
    )

    class ReplayTransport:
        def __init__(self) -> None:
            self.calls = []

        def complete(self, request: TestRequest) -> TransportResponse:
            self.calls.append(request)
            return TransportResponse("OK", Usage(1, 1, True))

    transport = ReplayTransport()
    exit_code = main(
        ["--last", "--history-db", str(db_path)],
        transport=transport,
        input_fn=lambda prompt: (_ for _ in ()).throw(AssertionError(prompt)),
    )

    assert exit_code == 0
    assert len(transport.calls) == 1
    assert transport.calls[0].model == "model-b"
    assert transport.calls[0].temperature == 0.6
    assert transport.calls[0].max_tokens == 77
    assert transport.calls[0].top_p == 0.7
    assert transport.calls[0].system_prompt == "Be exact."
    assert transport.calls[0].reasoning_effort == "high"
    assert transport.calls[0].proxy == "http://127.0.0.1:8080"
    assert "Response: OK" in capsys.readouterr().out
