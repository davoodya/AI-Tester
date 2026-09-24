import pytest

from ai_tester.errors import ERROR_EXPLANATIONS, explain_status
from ai_tester.engine import (
    Result,
    RequestsOpenAITransport,
    TestRequest,
    TransportFailure,
    TransportResponse,
    Usage,
    run_matrix,
)

COVERAGE_STATUSES = (400, 401, 403, 404, 408, 413, 429, 500, 502, 503, 504, 529)


def make_request(**overrides):
    values = {
        "compatibility": "openai",
        "base_url": "https://provider.example/v1",
        "api_key": "secret",
        "model": "a",
        "message": "one",
    }
    values.update(overrides)
    return TestRequest(**values)


@pytest.mark.parametrize("status", COVERAGE_STATUSES)
def test_every_required_status_has_a_tool_specific_explanation(status: int) -> None:
    explanation = explain_status(status)

    assert explanation
    assert "AI Tester" in explanation or "request" in explanation.lower()


def test_404_explanation_names_both_real_local_causes() -> None:
    explanation = explain_status(404).lower()

    assert "base url" in explanation
    assert "model" in explanation


def test_unknown_status_explains_itself_without_losing_the_status() -> None:
    explanation = explain_status(418)

    assert "418" in explanation
    assert explanation


def test_explanation_map_has_exact_coverage_floor() -> None:
    assert set(ERROR_EXPLANATIONS) == set(COVERAGE_STATUSES)


class SequenceTransport:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def complete(self, request: TestRequest) -> TransportResponse:
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.mark.parametrize(
    "failure",
    [
        TransportFailure(kind="http", message="HTTP 429", status=429, body='{"error":"slow down"}'),
        TransportFailure(kind="http", message="HTTP 500", status=500, body="server error"),
        TransportFailure(kind="timeout", message="request timed out"),
        TransportFailure(kind="connection", message="connection reset"),
        TransportFailure(kind="dns", message="name resolution failed"),
        TransportFailure(kind="proxy", message="proxy connection failed"),
    ],
)
def test_each_transient_branch_retries_and_then_succeeds(failure) -> None:
    success = TransportResponse("OK", Usage(7, 2))
    transport = SequenceTransport([failure, success])
    sleeps: list[float] = []

    result = run_matrix(
        make_request(), transport=transport, sleep_fn=sleeps.append
    )[0]

    assert result.error is None
    assert result.response_text == "OK"
    assert transport.calls == 2
    assert sleeps == [2.0]


def test_retry_stops_after_three_attempts_and_returns_complete_error_result() -> None:
    failure = TransportFailure(
        kind="http", message="HTTP 503", status=503, body='{"error":"unavailable"}'
    )
    transport = SequenceTransport([failure, failure, failure, TransportResponse("late", Usage(1, 1))])
    sleeps: list[float] = []

    result = run_matrix(
        make_request(), transport=transport, sleep_fn=sleeps.append
    )[0]

    assert transport.calls == 3
    assert sleeps == [2.0, 4.0]
    assert result.error_kind == "http"
    assert result.http_status == 503
    assert result.error_explanation == explain_status(503)
    assert result.raw_error_body == '{"error":"unavailable"}'
    assert result.latency_ms >= 0


def test_non_transient_http_status_does_not_retry() -> None:
    transport = SequenceTransport(
        [TransportFailure(kind="http", message="HTTP 400", status=400, body="bad request")]
    )
    result = run_matrix(
        make_request(), transport=transport, sleep_fn=lambda _: pytest.fail("must not sleep")
    )[0]

    assert transport.calls == 1
    assert result.error_kind == "http"
    assert result.http_status == 400
    assert result.raw_error_body == "bad request"


@pytest.mark.parametrize(
    ("kind", "message"),
    [
        ("dns", "DNS lookup failed"),
        ("connection", "connection refused"),
        ("ssl", "certificate verify failed"),
        ("proxy", "proxy connect failed"),
        ("timeout", "read timed out"),
    ],
)
def test_connection_failures_become_typed_results_instead_of_crashing(kind, message) -> None:
    attempts = 3 if kind in {"dns", "connection", "proxy", "timeout"} else 1
    transport = SequenceTransport(
        [TransportFailure(kind=kind, message=message) for _ in range(attempts)]
    )

    result = run_matrix(
        make_request(), transport=transport, sleep_fn=lambda _: None
    )[0]

    assert isinstance(result, Result)
    assert result.error_kind == kind
    assert result.error == message
    assert result.error_explanation


def test_unexpected_exception_becomes_internal_result() -> None:
    transport = SequenceTransport([RuntimeError("unexpected parser bug")])

    result = run_matrix(
        make_request(), transport=transport, sleep_fn=lambda _: None
    )[0]

    assert result.error_kind == "internal"
    assert result.error == "unexpected parser bug"
    assert result.error_explanation
    assert result.raw_error_body is None


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self.payload = payload or {}
        self.text = text

    def json(self):
        return self.payload


class FakeSession:
    instances: list["FakeSession"] = []
    next_response: FakeResponse | None = None

    def __init__(self):
        self.trust_env = True
        self.proxies: dict[str, str] = {}
        self.calls: list[dict] = []
        self.response = self.next_response or FakeResponse(
            payload={"choices": [{"message": {"content": "OK"}}], "usage": {}}
        )
        self.__class__.instances.append(self)

    def post(self, url, **kwargs):
        self.calls.append({"url": url, **kwargs})
        return self.response

    def close(self):
        pass


def test_http_transport_preserves_status_explanation_and_raw_body() -> None:
    FakeSession.instances = []
    FakeSession.next_response = FakeResponse(
        status_code=404, text='{"error":{"message":"model missing"}}'
    )
    transport = RequestsOpenAITransport(session_factory=FakeSession)

    try:
        with pytest.raises(TransportFailure) as captured:
            transport.complete(make_request())
    finally:
        FakeSession.next_response = None

    failure = captured.value
    assert failure.kind == "http"
    assert failure.status == 404
    assert failure.body == '{"error":{"message":"model missing"}}'
    result = run_matrix(
        make_request(),
        transport=SequenceTransport([failure]),
        sleep_fn=lambda _: None,
    )[0]
    assert result.http_status == 404
    assert result.error_explanation == explain_status(404)
    assert result.raw_error_body == '{"error":{"message":"model missing"}}'


def test_proxy_is_applied_to_both_http_and_https_without_ambient_environment() -> None:
    FakeSession.instances = []
    request = make_request(proxy="http://127.0.0.1:8080")
    transport = RequestsOpenAITransport(session_factory=FakeSession)

    transport.complete(request)

    session = FakeSession.instances[0]
    assert session.trust_env is False
    assert session.proxies == {
        "http": "http://127.0.0.1:8080",
        "https": "http://127.0.0.1:8080",
    }


def test_blank_proxy_goes_direct_even_when_environment_proxies_exist(monkeypatch) -> None:
    FakeSession.instances = []
    monkeypatch.setenv("HTTP_PROXY", "http://ambient.invalid:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://ambient.invalid:3128")
    transport = RequestsOpenAITransport(session_factory=FakeSession)

    transport.complete(make_request(proxy=None))

    session = FakeSession.instances[0]
    assert session.trust_env is False
    assert session.proxies == {}


def test_proxy_validation_rejects_missing_scheme_or_port() -> None:
    with pytest.raises(ValueError, match="proxy"):
        make_request(proxy="127.0.0.1:8080")
    with pytest.raises(ValueError, match="proxy"):
        make_request(proxy="http://127.0.0.1")
