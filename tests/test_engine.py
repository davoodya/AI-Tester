from dataclasses import dataclass

from ai_tester.engine import Result, TestRequest, TransportResponse, Usage, normalize_compatibility


@dataclass
class FakeTransport:
    response_text: str = "OK"
    input_tokens: int | None = 11
    output_tokens: int | None = 3

    def __post_init__(self) -> None:
        self.calls: list[TestRequest] = []

    def complete(self, request: TestRequest) -> TransportResponse:
        self.calls.append(request)
        return TransportResponse(
            text=self.response_text,
            usage=Usage(
                input_tokens=self.input_tokens,
                output_tokens=self.output_tokens,
            ),
        )


def test_openai_aliases_normalize_to_canonical_type() -> None:
    assert normalize_compatibility("1") == "openai"
    assert normalize_compatibility("openai") == "openai"
    assert normalize_compatibility("o") == "openai"


def test_anthropic_aliases_normalize_to_canonical_type() -> None:
    assert normalize_compatibility("2") == "anthropic"
    assert normalize_compatibility("anthropic") == "anthropic"
    assert normalize_compatibility("a") == "anthropic"


def test_engine_uses_provider_usage_and_returns_complete_result() -> None:
    from ai_tester.engine import run

    transport = FakeTransport()
    request = TestRequest(
        compatibility="1",
        base_url="https://provider.example/v1/",
        api_key="secret",
        model="test-model",
        message="Reply only: OK",
    )

    result = run(request, transport=transport)

    assert result == Result(
        model="test-model",
        message_index=0,
        response_text="OK",
        latency_ms=result.latency_ms,
        input_tokens=11,
        output_tokens=3,
        usage_reported=True,
        error=None,
    )
    assert result.latency_ms >= 0
    assert transport.calls == [request]
