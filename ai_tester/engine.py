"""Provider-agnostic request execution for AI Tester."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse

from .errors import explain_kind, explain_status

DEFAULT_MAX_TOKENS = 1024
DEFAULT_TEMPERATURE = 0.3
DEFAULT_TIMEOUT_SECONDS = 60
DEFAULT_CONCURRENCY = 4
MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 2
RETRYABLE_HTTP_STATUSES = {429}
RETRYABLE_ERROR_KINDS = {"timeout", "connection", "dns", "proxy"}
SUPPORTED_COMPATIBILITIES = {"openai", "anthropic"}
REASONING_EFFORT_LABELS = {
    "high": "high",
    "medium": "medium",
    "low": "low",
    "extra high": "extra_high",
    "extra-high": "extra_high",
    "extra_high": "extra_high",
    "xhigh": "xhigh",
    "x-high": "xhigh",
    "x_high": "xhigh",
    "max": "max",
    "ultra": "ultra",
}
_COMPATIBILITY_ALIASES = {
    "1": "openai",
    "openai": "openai",
    "o": "openai",
    "2": "anthropic",
    "anthropic": "anthropic",
    "a": "anthropic",
}


class InputValidationError(ValueError):
    """Raised when a request is invalid before transport is invoked."""


@dataclass(frozen=True)
class TransportFailure(Exception):
    kind: str
    message: str
    status: int | None = None
    body: str | None = None

    def __str__(self) -> str:
        return self.message


def normalize_compatibility(value: str) -> str:
    """Return the canonical compatibility name or raise a clear error."""
    try:
        normalized = _COMPATIBILITY_ALIASES[str(value).strip().lower()]
    except (KeyError, TypeError) as exc:
        accepted = ", ".join(sorted(SUPPORTED_COMPATIBILITIES))
        raise InputValidationError(
            f"Invalid compatibility type {value!r}; use 1/openai/o or 2/anthropic/a ({accepted})."
        ) from exc
    return normalized


def _require_non_empty(value: str, field: str) -> str:
    normalized = str(value).strip()
    if not normalized:
        raise InputValidationError(f"{field} is required and cannot be empty.")
    return normalized


def _validate_http_url(value: str) -> str:
    normalized = _require_non_empty(value, "Base URL").rstrip("/")
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise InputValidationError(
            "Invalid base URL: include a full http:// or https:// URL with a host."
        )
    return normalized


def _validate_proxy(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    normalized = value.strip().rstrip("/")
    parsed = urlparse(normalized)
    try:
        port = parsed.port
    except ValueError as exc:
        raise InputValidationError(f"Invalid proxy {value!r}: port is invalid.") from exc
    if parsed.scheme not in {"http", "https", "socks5", "socks5h"} or not parsed.hostname or port is None:
        raise InputValidationError(
            f"Invalid proxy {value!r}; use SCHEMA://IP:PORT."
        )
    return normalized


def _validate_optional_float(value: float | None, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputValidationError(f"{field} must be a number.")
    return float(value)


def _validate_reasoning_effort(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InputValidationError("Reasoning effort must be non-empty when provided.")
    label = value.strip().lower()
    if label in REASONING_EFFORT_LABELS:
        return REASONING_EFFORT_LABELS[label]
    return value


def parse_items(value: str) -> list[str]:
    """Read items from a text file, or split a comma-separated inline value."""
    path = Path(value)
    if path.is_file():
        return [
            line.strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class TestRequest:
    compatibility: str
    base_url: str
    api_key: str
    model: str
    message: str
    stream: bool = False
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    messages: tuple[dict[str, str], ...] = ()
    proxy: str | None = None
    temperature: float = DEFAULT_TEMPERATURE
    max_tokens: int = DEFAULT_MAX_TOKENS
    top_p: float | None = None
    system_prompt: str | None = None
    reasoning_effort: str | None = None
    on_stream_chunk: Callable[[str], None] | None = field(
        default=None, compare=False, repr=False
    )
    __test__ = False

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "compatibility", normalize_compatibility(self.compatibility)
        )
        object.__setattr__(self, "base_url", _validate_http_url(self.base_url))
        object.__setattr__(self, "api_key", _require_non_empty(self.api_key, "API key"))
        object.__setattr__(self, "model", _require_non_empty(self.model, "Model"))
        object.__setattr__(self, "message", _require_non_empty(self.message, "Message"))
        object.__setattr__(self, "proxy", _validate_proxy(self.proxy))
        temperature = _validate_optional_float(self.temperature, "Temperature")
        if temperature is None:
            raise InputValidationError("Temperature must be a number.")
        object.__setattr__(self, "temperature", temperature)
        if (
            isinstance(self.max_tokens, bool)
            or not isinstance(self.max_tokens, int)
            or self.max_tokens < 1
        ):
            raise InputValidationError("Max tokens must be a positive integer.")
        object.__setattr__(
            self, "top_p", _validate_optional_float(self.top_p, "Top-p")
        )
        object.__setattr__(
            self,
            "system_prompt",
            self.system_prompt.strip()
            if isinstance(self.system_prompt, str) and self.system_prompt.strip()
            else None,
        )
        object.__setattr__(
            self,
            "reasoning_effort",
            _validate_reasoning_effort(self.reasoning_effort),
        )
        if not isinstance(self.stream, bool):
            raise InputValidationError("Stream must be a boolean.")
        if not isinstance(self.messages, tuple):
            raise InputValidationError("Messages must be a sequence of chat messages.")
        if not self.messages:
            object.__setattr__(self, "messages", ({"role": "user", "content": self.message},))


@dataclass(frozen=True)
class Result:
    model: str
    message_index: int
    response_text: str
    latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    usage_reported: bool
    error: str | None = None
    error_kind: str | None = None
    http_status: int | None = None
    error_explanation: str | None = None
    raw_error_body: str | None = None
    warning: str | None = None


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None
    output_tokens: int | None
    reported: bool = True


@dataclass(frozen=True)
class TransportResponse:
    text: str
    usage: Usage


class StreamEmitter(Protocol):
    def __call__(self, text: str) -> None:
        """Render one streamed text delta immediately."""


class Transport(Protocol):
    def complete(self, request: TestRequest) -> TransportResponse:
        """Execute one non-streaming chat request."""


class ModelListingTransport(Protocol):
    def fetch_models(self, request: TestRequest, path: str) -> tuple[str, ...]:
        """Fetch model identifiers from one provider-compatible listing path."""


@dataclass(frozen=True)
class ModelListResult:
    models: tuple[str, ...]
    source_path: str | None = None
    error_kind: str | None = None
    http_status: int | None = None
    error_explanation: str | None = None
    raw_error_body: str | None = None


def _classify_requests_exception(exc: Exception) -> TransportFailure:
    import requests

    message = str(exc) or type(exc).__name__
    if isinstance(exc, requests.exceptions.ProxyError):
        kind = "proxy"
    elif isinstance(exc, requests.exceptions.SSLError):
        kind = "ssl"
    elif isinstance(exc, requests.exceptions.Timeout):
        kind = "timeout"
    elif isinstance(exc, requests.exceptions.ConnectionError):
        lowered = message.lower()
        kind = (
            "dns"
            if any(
                token in lowered
                for token in (
                    "name resolution",
                    "getaddrinfo",
                    "nodename",
                    "name or service not known",
                    "temporary failure in name resolution",
                )
            )
            else "connection"
        )
    else:
        kind = "internal"
    return TransportFailure(kind=kind, message=message)


def _decode_sse_line(line: str | bytes) -> str:
    return line.decode("utf-8", errors="replace") if isinstance(line, bytes) else line


def _iter_sse_payloads(response: Any) -> Iterator[dict[str, Any]]:
    for raw_line in response.iter_lines(decode_unicode=True):
        line = _decode_sse_line(raw_line).strip()
        if not line or not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            payload = json.loads(data)
        except json.JSONDecodeError as exc:
            raise TransportFailure(
                kind="internal", message=f"Invalid streaming JSON: {exc}"
            ) from exc
        if isinstance(payload, dict):
            yield payload


def _emit(request: TestRequest, text: str) -> None:
    if text and request.on_stream_chunk is not None:
        request.on_stream_chunk(text)


def _openai_payload(request: TestRequest) -> dict[str, Any]:
    messages = list(request.messages)
    if request.system_prompt:
        messages.insert(0, {"role": "system", "content": request.system_prompt})
    payload: dict[str, Any] = {
        "model": request.model,
        "messages": messages,
        "max_tokens": request.max_tokens,
        "temperature": request.temperature,
        "stream": request.stream,
    }
    if request.top_p is not None:
        payload["top_p"] = request.top_p
    if request.reasoning_effort is not None:
        payload["reasoning_effort"] = request.reasoning_effort
    if request.stream:
        payload["stream_options"] = {"include_usage": True}
    return payload


def _anthropic_payload(request: TestRequest) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": request.model,
        "messages": list(request.messages),
        "max_tokens": request.max_tokens,
        "temperature": request.temperature,
        "stream": request.stream,
    }
    if request.system_prompt:
        payload["system"] = request.system_prompt
    if request.top_p is not None:
        payload["top_p"] = request.top_p
    if request.reasoning_effort is not None:
        payload["thinking"] = {"type": "enabled", "effort": request.reasoning_effort}
    return payload


def _configured_session(request: TestRequest, session_factory: Callable[[], Any] | None) -> Any:
    import requests

    session = session_factory() if session_factory else requests.Session()
    session.trust_env = False
    session.proxies = (
        {"http": request.proxy, "https": request.proxy} if request.proxy else {}
    )
    return session


def _raise_for_status(response: Any) -> None:
    if not 200 <= response.status_code < 300:
        raise TransportFailure(
            kind="http",
            message=f"HTTP {response.status_code}",
            status=response.status_code,
            body=response.text,
        )


def _openai_stream(request: TestRequest, response: Any) -> TransportResponse:
    parts: list[str] = []
    usage: dict[str, Any] | None = None
    for chunk in _iter_sse_payloads(response):
        choices = chunk.get("choices") or []
        if choices:
            content = (choices[0].get("delta") or {}).get("content")
            if isinstance(content, str) and content:
                parts.append(content)
                _emit(request, content)
        if isinstance(chunk.get("usage"), dict):
            usage = chunk["usage"]
    return TransportResponse(
        text="".join(parts),
        usage=Usage(
            input_tokens=usage.get("prompt_tokens") if usage is not None else None,
            output_tokens=usage.get("completion_tokens") if usage is not None else None,
            reported=usage is not None,
        ),
    )


def _anthropic_stream(request: TestRequest, response: Any) -> TransportResponse:
    parts: list[str] = []
    usage: dict[str, Any] = {}
    usage_reported = False
    for event in _iter_sse_payloads(response):
        event_type = event.get("type")
        if event_type == "content_block_delta":
            text = (event.get("delta") or {}).get("text")
            if isinstance(text, str) and text:
                parts.append(text)
                _emit(request, text)
        event_usage = event.get("usage")
        if event_type in {"message_start", "message_delta"} and isinstance(event_usage, dict):
            usage.update(event_usage)
            usage_reported = True
    return TransportResponse(
        text="".join(parts),
        usage=Usage(
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            reported=usage_reported,
        ),
    )


class RequestsOpenAITransport:
    """The concrete OpenAI-compatible HTTP transport port."""

    def fetch_models(self, request: TestRequest, path: str) -> tuple[str, ...]:
        if request.compatibility != "openai":
            raise TransportFailure(
                kind="internal", message="The OpenAI model lister cannot serve Anthropic."
            )
        session = _configured_session(request, self._session_factory)
        try:
            response = session.get(
                f"{request.base_url}{path}",
                headers={
                    "Authorization": f"Bearer {request.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=20,
            )
            _raise_for_status(response)
            payload = response.json()
        except Exception as exc:
            if isinstance(exc, TransportFailure):
                raise
            raise _classify_requests_exception(exc) from exc
        finally:
            if self._session_factory is None:
                session.close()
        models = payload.get("data", payload.get("models", []))
        identifiers: list[str] = []
        for model in models:
            if not isinstance(model, dict):
                continue
            identifier = model.get("id", model.get("name"))
            if identifier:
                identifiers.append(str(identifier))
        return tuple(identifiers)

    def __init__(self, session_factory: Callable[[], Any] | None = None) -> None:
        self._session_factory = session_factory

    def complete(self, request: TestRequest) -> TransportResponse:
        if request.compatibility != "openai":
            raise TransportFailure(kind="internal", message="The OpenAI transport cannot execute an Anthropic request.")

        session = _configured_session(request, self._session_factory)
        try:
            response = session.post(
                f"{request.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {request.api_key}",
                    "Content-Type": "application/json",
                },
                json=_openai_payload(request),
                timeout=request.timeout_seconds,
                stream=request.stream,
            )
            _raise_for_status(response)
            if request.stream:
                return _openai_stream(request, response)
            payload = response.json()
        except Exception as exc:
            if isinstance(exc, TransportFailure):
                raise
            raise _classify_requests_exception(exc) from exc
        finally:
            if self._session_factory is None:
                session.close()

        text = payload["choices"][0]["message"]["content"]
        usage = payload.get("usage")
        return TransportResponse(
            text=text,
            usage=Usage(
                input_tokens=usage.get("prompt_tokens") if usage is not None else None,
                output_tokens=usage.get("completion_tokens") if usage is not None else None,
                reported=usage is not None,
            ),
        )


class RequestsAnthropicTransport:
    """The concrete Anthropic-compatible HTTP transport port."""

    def __init__(self, session_factory: Callable[[], Any] | None = None) -> None:
        self._session_factory = session_factory

    def _session(self, request: TestRequest) -> Any:
        return _configured_session(request, self._session_factory)

    def complete(self, request: TestRequest) -> TransportResponse:
        if request.compatibility != "anthropic":
            raise TransportFailure(
                kind="internal",
                message="The Anthropic transport cannot execute an OpenAI request.",
            )
        session = self._session(request)
        try:
            response = session.post(
                f"{request.base_url}/v1/messages",
                headers={
                    "x-api-key": request.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=_anthropic_payload(request),
                timeout=request.timeout_seconds,
                stream=request.stream,
            )
            _raise_for_status(response)
            if request.stream:
                return _anthropic_stream(request, response)
            payload = response.json()
        except Exception as exc:
            if isinstance(exc, TransportFailure):
                raise
            raise _classify_requests_exception(exc) from exc
        finally:
            if self._session_factory is None:
                session.close()
        text = "".join(
            block.get("text", "")
            for block in payload.get("content", [])
            if block.get("type") == "text"
        )
        usage = payload.get("usage")
        return TransportResponse(
            text=text,
            usage=Usage(
                input_tokens=usage.get("input_tokens") if usage is not None else None,
                output_tokens=usage.get("output_tokens") if usage is not None else None,
                reported=usage is not None,
            ),
        )

    def fetch_models(self, request: TestRequest, path: str) -> tuple[str, ...]:
        session = self._session(request)
        try:
            response = session.get(
                f"{request.base_url}{path}",
                headers={
                    "x-api-key": request.api_key,
                    "anthropic-version": "2023-06-01",
                },
                timeout=20,
            )
        except Exception as exc:
            raise _classify_requests_exception(exc) from exc
        finally:
            if self._session_factory is None:
                session.close()

        if not 200 <= response.status_code < 300:
            raise TransportFailure(
                kind="http",
                message=f"HTTP {response.status_code}",
                status=response.status_code,
                body=response.text,
            )
        payload = response.json()
        models = payload.get("data", payload.get("models", []))
        identifiers: list[str] = []
        for model in models:
            if not isinstance(model, dict):
                continue
            identifier = model.get("id", model.get("name"))
            if identifier:
                identifiers.append(str(identifier))
        return tuple(identifiers)


def _is_retryable(failure: TransportFailure) -> bool:
    return (
        failure.status in RETRYABLE_HTTP_STATUSES
        or (failure.status is not None and 500 <= failure.status < 600)
        or failure.kind in RETRYABLE_ERROR_KINDS
    )


def _default_transport(request: TestRequest) -> Transport:
    if request.compatibility == "anthropic":
        return RequestsAnthropicTransport()
    return RequestsOpenAITransport()


def run(
    request: TestRequest,
    *,
    transport: Transport | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Result:
    """Run one request, retry transient failures, and always return a Result."""
    call = _PlannedCall(request.model, 0, request)
    return _run_call(
        call, transport or _default_transport(request), sleep_fn=sleep_fn
    )


@dataclass(frozen=True)
class _PlannedCall:
    model: str
    message_index: int
    request: TestRequest


def _run_model(
    model: str,
    messages: list[str],
    shared: TestRequest,
    transport: Transport,
    sleep_fn: Callable[[float], None],
) -> list[Result]:
    results: list[Result] = []
    replay_exact = len(shared.messages) > 1
    conversation: list[dict[str, str]] = (
        list(shared.messages) if replay_exact else []
    )
    for message_index, message in enumerate(messages):
        if replay_exact:
            turn_request = replace(shared, model=model, message=message)
        else:
            conversation.append({"role": "user", "content": message})
            turn_request = replace(
                shared,
                model=model,
                message=message,
                messages=tuple(conversation),
            )
        result = _run_call(
            _PlannedCall(model, message_index, turn_request), transport, sleep_fn
        )
        results.append(result)
        conversation.append(
            {
                "role": "assistant",
                "content": result.response_text
                if result.error is None
                else f"[previous turn failed: {result.error}]",
            }
        )
    return results


def _failure_result(
    call: _PlannedCall,
    failure: TransportFailure,
    latency_ms: float,
    warning: str | None = None,
) -> Result:
    explanation = (
        explain_status(failure.status)
        if failure.kind == "http" and failure.status is not None
        else explain_kind(failure.kind)
    )
    return Result(
        model=call.model,
        message_index=call.message_index,
        response_text="",
        latency_ms=latency_ms,
        input_tokens=None,
        output_tokens=None,
        usage_reported=False,
        error=failure.message,
        error_kind=failure.kind,
        http_status=failure.status,
        error_explanation=explanation,
        raw_error_body=failure.body,
        warning=warning,
    )


def _run_call(
    call: _PlannedCall,
    transport: Transport,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Result:
    started_at = time.perf_counter()
    last_failure: TransportFailure | None = None
    warning: str | None = None
    reasoning_dropped = False
    for attempt in range(1, MAX_ATTEMPTS + 1):
        active_call = call
        if reasoning_dropped:
            active_call = replace(
                call,
                request=replace(call.request, reasoning_effort=None),
            )
        try:
            response = transport.complete(active_call.request)
        except TransportFailure as exc:
            last_failure = exc
        except Exception as exc:
            last_failure = TransportFailure(
                kind="internal", message=str(exc) or type(exc).__name__
            )
        else:
            return Result(
                model=call.model,
                message_index=call.message_index,
                response_text=response.text,
                latency_ms=round((time.perf_counter() - started_at) * 1000, 1),
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                usage_reported=response.usage.reported,
                warning=warning,
            )
        if (
            last_failure.status == 400
            and call.request.reasoning_effort is not None
            and not reasoning_dropped
        ):
            reasoning_dropped = True
            warning = (
                f"Endpoint rejected reasoning_effort {call.request.reasoning_effort!r} "
                "with HTTP 400; the request was retried once without the field."
            )
            if attempt >= MAX_ATTEMPTS:
                break
            continue
        if attempt < MAX_ATTEMPTS and _is_retryable(last_failure):
            sleep_fn(RETRY_DELAY_SECONDS * attempt)
            continue
        break
    return _failure_result(
        call,
        last_failure or TransportFailure(kind="internal", message="Request failed."),
        round((time.perf_counter() - started_at) * 1000, 1),
        warning,
    )


def run_matrix(
    request: TestRequest,
    *,
    transport: Transport | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[Result]:
    """Run every model conversation through a bounded, independent worker pool."""
    if isinstance(concurrency, bool) or not isinstance(concurrency, int) or concurrency < 1:
        raise InputValidationError("Concurrency must be a positive integer.")

    models = parse_items(request.model)
    messages = parse_items(request.message)
    if not models:
        raise InputValidationError("At least one model is required.")
    if not messages:
        raise InputValidationError("At least one message is required.")

    active_transport = transport or _default_transport(request)
    model_results: list[list[Result] | None] = [None] * len(models)
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = {
            executor.submit(
                _run_model, model, messages, request, active_transport, sleep_fn
            ): index
            for index, model in enumerate(models)
        }
        for future in as_completed(futures):
            model_results[futures[future]] = future.result()

    return [result for results in model_results if results for result in results]


def _model_list_failure(failure: TransportFailure) -> ModelListResult:
    explanation = (
        explain_status(failure.status)
        if failure.kind == "http" and failure.status is not None
        else explain_kind(failure.kind)
    )
    return ModelListResult(
        models=(),
        source_path=None,
        error_kind=failure.kind,
        http_status=failure.status,
        error_explanation=explanation,
        raw_error_body=failure.body,
    )


def list_models(
    request: TestRequest,
    *,
    transport: ModelListingTransport | None = None,
) -> ModelListResult:
    """List provider models using the compatibility-specific endpoint policy."""
    active_transport: ModelListingTransport = transport or _default_transport(request)  # type: ignore[assignment]
    paths = ("/models",) if request.compatibility == "openai" else ("/v1/models", "/models")
    last_failure: TransportFailure | None = None
    for path in paths:
        try:
            models = active_transport.fetch_models(request, path)
        except TransportFailure as exc:
            last_failure = exc
            continue
        except Exception as exc:
            last_failure = TransportFailure(
                kind="internal", message=str(exc) or type(exc).__name__
            )
            continue
        return ModelListResult(models=models, source_path=path)
    return _model_list_failure(
        last_failure or TransportFailure(kind="internal", message="Model listing failed.")
    )


def preflight_models(
    request: TestRequest,
    *,
    transport: ModelListingTransport | None = None,
    warning_callback: Callable[[str], None] = print,
) -> ModelListResult:
    """Best-effort model check; unavailable listing never blocks a chat run."""
    active_transport: ModelListingTransport = transport or _default_transport(request)  # type: ignore[assignment]
    if not hasattr(active_transport, "fetch_models"):
        return ModelListResult(models=())
    listing = list_models(request, transport=active_transport)
    if listing.error_kind is not None or not listing.models:
        return listing
    served = set(listing.models)
    missing = [model for model in parse_items(request.model) if model not in served]
    if missing:
        warning_callback("Warning: requested model(s) not served by the endpoint: " + ", ".join(missing))
    return listing
