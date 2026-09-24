from dataclasses import dataclass, field
from typing import Any

import pytest

from ai_tester.cli import main
from ai_tester.engine import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_TEMPERATURE,
    InputValidationError,
    RequestsAnthropicTransport,
    RequestsOpenAITransport,
    Result,
    TestRequest,
    TransportFailure,
    TransportResponse,
    Usage,
    run,
)


@dataclass
class FakeStreamSession:
    lines: list[Any]
    status_code: int = 200
    payload: dict[str, Any] | None = None
    posts: list[dict[str, Any]] = field(default_factory=list)
    proxies: dict[str, str] = field(default_factory=dict)
    trust_env: bool = True

    def post(self, url, *, headers, json, timeout, stream=False):
        self.posts.append(
            {
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                "stream": stream,
            }
        )
        return FakeStreamResponse(self.status_code, self.lines, self.payload or {})

    def close(self) -> None:
        return None


class FakeStreamResponse:
    def __init__(self, status_code, lines, payload):
        self.status_code = status_code
        self.text = str(payload)
        self._lines = lines
        self._payload = payload

    def iter_lines(self, *, decode_unicode):
        assert decode_unicode is True
        return iter(self._lines)

    def json(self):
        return self._payload


class RecordingTransport:
    def __init__(self, failures=None):
        self.calls: list[TestRequest] = []
        self._failures = list(failures or [])

    def complete(self, request: TestRequest) -> TransportResponse:
        self.calls.append(request)
        if self._failures:
            failure = self._failures.pop(0)
            if failure:
                raise failure
        return TransportResponse(
            text="OK",
            usage=Usage(input_tokens=19, output_tokens=5),
        )


def request(**overrides) -> TestRequest:
    values = {
        "compatibility": "openai",
        "base_url": "https://provider.example/v1",
        "api_key": "secret",
        "model": "test-model",
        "message": "Hello",
    }
    values.update(overrides)
    return TestRequest(**values)


def test_openai_stream_uses_include_usage_and_reads_final_chunk() -> None:
    chunks: list[str] = []
    session = FakeStreamSession(
        lines=[
            b'data: {"choices":[{"delta":{"content":"Hel"}}]}',
            b"",
            b'data: {"choices":[{"delta":{"content":"lo"}}]}',
            b'data: {"choices":[],"usage":{"prompt_tokens":13,"completion_tokens":4}}',
            b"data: [DONE]",
        ]
    )
    value = request(
        stream=True,
        on_stream_chunk=chunks.append,
    )

    response = RequestsOpenAITransport(session_factory=lambda: session).complete(value)

    assert response.text == "Hello"
    assert response.usage == Usage(input_tokens=13, output_tokens=4, reported=True)
    assert chunks == ["Hel", "lo"]
    assert session.posts[0]["json"]["stream"] is True
    assert session.posts[0]["json"]["stream_options"] == {"include_usage": True}
    assert session.posts[0]["stream"] is True


def test_anthropic_stream_merges_start_and_delta_usage() -> None:
    chunks: list[str] = []
    session = FakeStreamSession(
        lines=[
            'data: {"type":"message_start","usage":{"input_tokens":17}}',
            'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"س"}}',
            'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"لام"}}',
            'data: {"type":"message_delta","usage":{"output_tokens":6}}',
            'data: {"type":"message_stop"}',
        ]
    )
    value = request(
        compatibility="anthropic",
        stream=True,
        on_stream_chunk=chunks.append,
    )

    response = RequestsAnthropicTransport(session_factory=lambda: session).complete(value)

    assert response.text == "سلام"
    assert response.usage == Usage(input_tokens=17, output_tokens=6, reported=True)
    assert chunks == ["س", "لام"]


def test_advanced_parameters_reach_both_provider_payloads() -> None:
    openai_session = FakeStreamSession(
        lines=[], payload={"choices": [{"message": {"content": "OK"}}]}
    )
    anthropic_session = FakeStreamSession(
        lines=[], payload={"content": [{"type": "text", "text": "OK"}]}
    )
    value = request(
        temperature=0.77,
        max_tokens=321,
        top_p=0.42,
        system_prompt="Be exact.",
        reasoning_effort="xhigh",
    )

    RequestsOpenAITransport(session_factory=lambda: openai_session).complete(value)
    anthropic = request(
        compatibility="anthropic",
        temperature=0.77,
        max_tokens=321,
        top_p=0.42,
        system_prompt="Be exact.",
        reasoning_effort="xhigh",
    )
    RequestsAnthropicTransport(session_factory=lambda: anthropic_session).complete(anthropic)

    openai_body = openai_session.posts[0]["json"]
    assert openai_body["messages"][0] == {"role": "system", "content": "Be exact."}
    assert openai_body["temperature"] == 0.77
    assert openai_body["max_tokens"] == 321
    assert openai_body["top_p"] == 0.42
    assert openai_body["reasoning_effort"] == "xhigh"

    anthropic_body = anthropic_session.posts[0]["json"]
    assert anthropic_body["system"] == "Be exact."
    assert anthropic_body["temperature"] == 0.77
    assert anthropic_body["max_tokens"] == 321
    assert anthropic_body["top_p"] == 0.42
    assert anthropic_body["thinking"] == {"type": "enabled", "effort": "xhigh"}


def test_bare_request_omits_optional_advanced_fields() -> None:
    session = FakeStreamSession(
        lines=[], payload={"choices": [{"message": {"content": "OK"}}]}
    )

    RequestsOpenAITransport(session_factory=lambda: session).complete(request())

    body = session.posts[0]["json"]
    assert body["temperature"] == DEFAULT_TEMPERATURE
    assert body["max_tokens"] == DEFAULT_MAX_TOKENS
    assert "top_p" not in body
    assert "reasoning_effort" not in body
    assert body["messages"] == [{"role": "user", "content": "Hello"}]
    assert "stream_options" not in body


def test_reasoning_400_retries_once_without_field_and_reports_reason() -> None:
    transport = RecordingTransport(
        failures=[
            TransportFailure(
                kind="http",
                message="HTTP 400",
                status=400,
                body='{"error":"unsupported reasoning_effort"}',
            ),
            None,
        ]
    )
    value = request(reasoning_effort="Ultra")

    result = run(value, transport=transport)

    assert result.error is None
    assert result.warning == (
        "Endpoint rejected reasoning_effort 'ultra' with HTTP 400; "
        "the request was retried once without the field."
    )
    assert [call.reasoning_effort for call in transport.calls] == ["ultra", None]


def test_second_reasoning_400_returns_error_and_preserves_provider_body() -> None:
    second = TransportFailure(
        kind="http",
        message="HTTP 400",
        status=400,
        body='{"error":"still invalid"}',
    )
    transport = RecordingTransport(failures=[TransportFailure(kind="http", message="HTTP 400", status=400), second])
    value = request(reasoning_effort="custom-mode")

    result = run(value, transport=transport)

    assert result.error == "HTTP 400"
    assert result.http_status == 400
    assert result.raw_error_body == '{"error":"still invalid"}'
    assert result.warning == (
        "Endpoint rejected reasoning_effort 'custom-mode' with HTTP 400; "
        "the request was retried once without the field."
    )
    assert [call.reasoning_effort for call in transport.calls] == ["custom-mode", None]


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_reasoning_effort_is_rejected(value: str) -> None:
    with pytest.raises(InputValidationError, match="Reasoning effort"):
        request(reasoning_effort=value)


def test_reasoning_known_labels_normalize_to_provider_literals() -> None:
    literals = {
        "High": "high",
        "Medium": "medium",
        "Low": "low",
        "Extra High": "extra_high",
        "XHigh": "xhigh",
        "MAX": "max",
        "Ultra": "ultra",
    }
    for label, literal in literals.items():
        assert request(reasoning_effort=label).reasoning_effort == literal
    assert request(reasoning_effort="Vendor-X9").reasoning_effort == "Vendor-X9"


def test_cli_accepts_streaming_and_advanced_flags(capsys) -> None:
    transport = RecordingTransport()
    exit_code = main(
        [
            "-t", "1",
            "-u", "https://provider.example/v1",
            "-k", "secret",
            "-m", "test-model",
            "-M", "Hello",
            "--stream",
            "--temperature", "0.8",
            "--max-tokens", "123",
            "--top-p", "0.9",
            "--system-prompt", "Be brief.",
            "--reasoning-effort", "Extra High",
        ],
        transport=transport,
    )

    sent = transport.calls[0]
    assert exit_code == 0
    assert sent.stream is True
    assert sent.temperature == 0.8
    assert sent.max_tokens == 123
    assert sent.top_p == 0.9
    assert sent.system_prompt == "Be brief."
    assert sent.reasoning_effort == "extra_high"
    assert "Response: OK" in capsys.readouterr().out


def test_streaming_callback_receives_incremental_text_and_final_result_is_not_duplicated(
    capsys,
) -> None:
    class StreamingTransport:
        def complete(self, request: TestRequest) -> TransportResponse:
            assert request.on_stream_chunk is not None
            request.on_stream_chunk("one ")
            request.on_stream_chunk("two")
            return TransportResponse(
                text="one two", usage=Usage(input_tokens=3, output_tokens=2)
            )

    exit_code = main(
        [
            "-t", "1",
            "-u", "https://provider.example/v1",
            "-k", "secret",
            "-m", "test-model",
            "-M", "Hello",
            "--stream",
        ],
        transport=StreamingTransport(),
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert output.startswith("one two\n")
    assert "Response: one two" in output
    assert "Prompt tokens: 3" in output
