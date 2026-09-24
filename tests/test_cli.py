import pytest

from ai_tester.cli import main
from tests.test_engine import FakeTransport


def test_cli_prints_response_latency_and_provider_tokens(capsys) -> None:
    exit_code = main(
        [
            "-t",
            "1",
            "-u",
            "https://provider.example/v1",
            "-k",
            "secret",
            "-m",
            "test-model",
            "-M",
            "Reply only: OK",
        ],
        input_fn=lambda prompt: pytest.fail(f"unexpected prompt: {prompt}"),
        transport=FakeTransport(input_tokens=17, output_tokens=2),
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "OK" in output
    assert "Latency:" in output
    assert "Prompt tokens: 17" in output
    assert "Completion tokens: 2" in output


def test_cli_prompts_for_missing_template_inputs() -> None:
    answers = iter(
        ["1", "https://provider.example/v1", "secret", "test-model", ""]
    )
    prompts: list[str] = []
    transport = FakeTransport()

    def answer(prompt: str) -> str:
        prompts.append(prompt)
        return next(answers)

    exit_code = main([], input_fn=answer, transport=transport)

    assert exit_code == 0
    assert any("choice (1 or 2)" in prompt for prompt in prompts)
    assert any("Base URL" in prompt for prompt in prompts)
    assert any("API Key" in prompt for prompt in prompts)
    assert any("Model" in prompt for prompt in prompts)
    assert any("Message" in prompt for prompt in prompts)
    assert transport.calls[0].message == "Reply only: OK"


def test_cli_rejects_invalid_explicit_type_without_transport(capsys) -> None:
    transport = FakeTransport()

    exit_code = main(
        [
            "-t",
            "gemini",
            "-u",
            "https://provider.example/v1",
            "-k",
            "secret",
            "-m",
            "test-model",
            "-M",
            "Reply only: OK",
        ],
        input_fn=lambda prompt: pytest.fail(f"unexpected prompt: {prompt}"),
        transport=transport,
    )

    assert exit_code == 1
    assert "Invalid compatibility type" in capsys.readouterr().err
    assert transport.calls == []
