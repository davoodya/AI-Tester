import pytest

from ai_tester.engine import (
    ModelListResult,
    RequestsAnthropicTransport,
    TestRequest,
    TransportFailure,
    list_models,
    run,
)
from ai_tester.errors import explain_status


def anthropic_request(**overrides) -> TestRequest:
    values = {
        "compatibility": "2",
        "base_url": "https://anthropic.example",
        "api_key": "secret",
        "model": "claude-test",
        "message": "hello",
    }
    values.update(overrides)
    return TestRequest(**values)


class Response:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self.payload = payload or {}
        self.text = text

    def json(self):
        return self.payload


class Session:
    def __init__(self, post_response=None, get_responses=None):
        self.trust_env = True
        self.proxies: dict[str, str] = {}
        self.post_response = post_response
        self.get_responses = list(get_responses or [])
        self.posts: list[dict] = []
        self.gets: list[dict] = []

    def post(self, url, **kwargs):
        self.posts.append({"url": url, **kwargs})
        return self.post_response

    def get(self, url, **kwargs):
        self.gets.append({"url": url, **kwargs})
        return self.get_responses.pop(0)

    def close(self):
        pass


def test_anthropic_chat_uses_messages_path_auth_version_and_engine_max_tokens() -> None:
    session = Session(
        post_response=Response(
            payload={
                "content": [
                    {"type": "text", "text": "Hello "},
                    {"type": "tool_use", "id": "ignored", "name": "calc"},
                    {"type": "text", "text": "world"},
                ],
                "usage": {"input_tokens": 41, "output_tokens": 7},
            }
        )
    )
    transport = RequestsAnthropicTransport(session_factory=lambda: session)

    result = run(anthropic_request(), transport=transport)

    assert session.posts == [
        {
            "url": "https://anthropic.example/v1/messages",
            "headers": {
                "x-api-key": "secret",
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            "json": {
                "model": "claude-test",
                "messages": [{"role": "user", "content": "hello"}],
                "max_tokens": 1024,
                "temperature": 0.3,
                "stream": False,
            },
            "timeout": 60,
            "stream": False,
        }
    ]
    assert "Authorization" not in session.posts[0]["headers"]
    assert result.response_text == "Hello world"
    assert result.input_tokens == 41
    assert result.output_tokens == 7
    assert result.usage_reported is True


def test_run_matrix_uses_anthropic_transport_by_default(monkeypatch) -> None:
    import ai_tester.engine as engine_module

    request = anthropic_request(model="claude-a,claude-b", message="one")
    session = Session(
        post_response=Response(
            payload={"content": [{"type": "text", "text": "OK"}], "usage": {}}
        )
    )

    class Factory(RequestsAnthropicTransport):
        def __init__(self):
            super().__init__(session_factory=lambda: session)

    monkeypatch.setattr(engine_module, "RequestsAnthropicTransport", Factory)
    results = engine_module.run_matrix(
        request, concurrency=1, sleep_fn=lambda _: None
    )

    assert len(results) == 2
    assert len(session.posts) == 2
    assert [post["json"]["model"] for post in session.posts] == ["claude-a", "claude-b"]


def test_anthropic_conversation_keeps_user_and_assistant_message_roles() -> None:
    session = Session(
        post_response=Response(
            payload={"content": [{"type": "text", "text": "ok"}], "usage": {}}
        )
    )
    request = anthropic_request(
        messages=(
            {"role": "user", "content": "one"},
            {"role": "assistant", "content": "first"},
            {"role": "user", "content": "two"},
        )
    )

    run(request, transport=RequestsAnthropicTransport(session_factory=lambda: session))

    assert session.posts[0]["json"]["messages"] == [
        {"role": "user", "content": "one"},
        {"role": "assistant", "content": "first"},
        {"role": "user", "content": "two"},
    ]


def test_anthropic_http_error_uses_shared_explanation_and_preserves_raw_body() -> None:
    session = Session(
        post_response=Response(status_code=404, text='{"error":"missing model"}')
    )

    result = run(
        anthropic_request(),
        transport=RequestsAnthropicTransport(session_factory=lambda: session),
    )

    assert result.error_kind == "http"
    assert result.http_status == 404
    assert result.error_explanation == explain_status(404)
    assert result.raw_error_body == '{"error":"missing model"}'


def test_anthropic_proxy_and_direct_session_settings_match_openai_policy() -> None:
    proxy_session = Session(
        post_response=Response(
            payload={"content": [{"type": "text", "text": "OK"}], "usage": {}}
        )
    )
    RequestsAnthropicTransport(session_factory=lambda: proxy_session).complete(
        anthropic_request(proxy="http://127.0.0.1:8080")
    )
    assert proxy_session.trust_env is False
    assert proxy_session.proxies == {
        "http": "http://127.0.0.1:8080",
        "https": "http://127.0.0.1:8080",
    }

    direct_session = Session(
        post_response=Response(
            payload={"content": [{"type": "text", "text": "OK"}], "usage": {}}
        )
    )
    RequestsAnthropicTransport(session_factory=lambda: direct_session).complete(
        anthropic_request()
    )
    assert direct_session.trust_env is False
    assert direct_session.proxies == {}


def test_anthropic_listing_tries_versioned_path_first_and_reports_source() -> None:
    session = Session(
        get_responses=[
            Response(payload={"data": [{"id": "claude-a"}, {"name": "claude-b"}]})
        ]
    )

    result = list_models(
        anthropic_request(),
        transport=RequestsAnthropicTransport(session_factory=lambda: session),
    )

    assert result == ModelListResult(models=("claude-a", "claude-b"), source_path="/v1/models")
    assert [call["url"] for call in session.gets] == ["https://anthropic.example/v1/models"]
    assert session.gets[0]["headers"] == {
        "x-api-key": "secret",
        "anthropic-version": "2023-06-01",
    }


def test_anthropic_listing_falls_back_to_unversioned_path_and_reports_source() -> None:
    session = Session(
        get_responses=[
            Response(status_code=404, text='{"error":"not found"}'),
            Response(payload={"models": [{"id": "fallback-a"}, {"id": "fallback-b"}]}),
        ]
    )

    result = list_models(
        anthropic_request(),
        transport=RequestsAnthropicTransport(session_factory=lambda: session),
    )

    assert result == ModelListResult(models=("fallback-a", "fallback-b"), source_path="/models")
    assert [call["url"] for call in session.gets] == [
        "https://anthropic.example/v1/models",
        "https://anthropic.example/models",
    ]


class FakeListTransport:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.paths: list[str] = []

    def fetch_models(self, request, path):
        self.paths.append(path)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_listing_fallback_is_testable_through_transport_seam() -> None:
    transport = FakeListTransport(
        [
            TransportFailure(kind="http", message="HTTP 404", status=404, body="missing"),
            ("unversioned-model",),
        ]
    )

    result = list_models(anthropic_request(), transport=transport)

    assert isinstance(result, ModelListResult)
    assert result.models == ("unversioned-model",)
    assert result.source_path == "/models"
    assert transport.paths == ["/v1/models", "/models"]


def test_listing_returns_typed_failure_instead_of_raising_when_both_paths_fail() -> None:
    failures = [
        TransportFailure(kind="http", message="HTTP 404", status=404, body="versioned missing"),
        TransportFailure(kind="http", message="HTTP 401", status=401, body="unauthorized"),
    ]
    transport = FakeListTransport(failures)

    result = list_models(anthropic_request(), transport=transport)

    assert result.models == ()
    assert result.source_path is None
    assert result.error_kind == "http"
    assert result.http_status == 401
    assert result.error_explanation == explain_status(401)
    assert result.raw_error_body == "unauthorized"
