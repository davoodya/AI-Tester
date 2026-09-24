import threading
import time
from dataclasses import dataclass

import pytest

from ai_tester.engine import (
    Result,
    TestRequest,
    TransportResponse,
    Usage,
    run_matrix,
)


@dataclass
class MatrixTransport:
    fail_models: set[str] | None = None
    fail_cells: set[tuple[str, str]] | None = None
    delay_seconds: float = 0

    def __post_init__(self) -> None:
        self.fail_models = self.fail_models or set()
        self.fail_cells = self.fail_cells or set()
        self.calls: list[TestRequest] = []
        self.calls_lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.active_lock = threading.Lock()

    def complete(self, request: TestRequest) -> TransportResponse:
        with self.active_lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.delay_seconds:
                time.sleep(self.delay_seconds)
            with self.calls_lock:
                self.calls.append(request)
            if request.model in self.fail_models:
                raise RuntimeError(f"model {request.model} failed")
            if (request.model, request.message) in self.fail_cells:
                raise RuntimeError(f"cell {request.model}/{request.message} failed")
            return TransportResponse(
                text=f"{request.model}:{len(request.messages)}",
                usage=Usage(
                    input_tokens=len(request.messages) * 10,
                    output_tokens=len(request.messages),
                ),
            )
        finally:
            with self.active_lock:
                self.active -= 1


def test_matrix_expands_every_model_and_message() -> None:
    transport = MatrixTransport()
    results = run_matrix(
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key="secret",
            model="a,b",
            message="one,two",
        ),
        transport=transport,
    )

    assert [(result.model, result.message_index) for result in results] == [
        ("a", 0),
        ("a", 1),
        ("b", 0),
        ("b", 1),
    ]
    assert all(isinstance(result, Result) for result in results)
    assert len(results) == 4


def test_conversation_accumulates_assistant_replies_within_each_model() -> None:
    transport = MatrixTransport()
    results = run_matrix(
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key="secret",
            model="a,b",
            message="one,two",
        ),
        transport=transport,
    )

    calls_by_model = {
        model: [call for call in transport.calls if call.model == model]
        for model in ("a", "b")
    }
    assert [[message["content"] for message in call.messages] for call in calls_by_model["a"]] == [
        ["one"],
        ["one", "a:1", "two"],
    ]
    assert [[message["content"] for message in call.messages] for call in calls_by_model["b"]] == [
        ["one"],
        ["one", "b:1", "two"],
    ]
    assert all(call.message == "one" for call in calls_by_model["a"][:1])
    assert all(call.message == "two" for call in calls_by_model["a"][1:])


def test_each_turn_keeps_provider_usage_and_latency() -> None:
    results = run_matrix(
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key="secret",
            model="a",
            message="one,two",
        ),
        transport=MatrixTransport(),
    )

    assert [(r.input_tokens, r.output_tokens) for r in results] == [(10, 1), (30, 3)]
    assert all(r.latency_ms >= 0 for r in results)
    assert all(r.usage_reported for r in results)


def test_failure_is_recorded_and_other_models_continue() -> None:
    transport = MatrixTransport(fail_models={"a"})

    results = run_matrix(
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key="secret",
            model="a,b",
            message="one,two",
        ),
        transport=transport,
    )

    assert len(results) == 4
    assert {result.model for result in results if result.error} == {"a"}
    assert {result.model for result in results if result.error is None} == {"b"}
    assert all("model a failed" in result.error for result in results if result.error)


def test_one_failed_cell_does_not_stop_later_cells() -> None:
    transport = MatrixTransport(fail_cells={("a", "one")})

    results = run_matrix(
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key="secret",
            model="a,b",
            message="one,two",
        ),
        transport=transport,
    )

    assert len(results) == 4
    assert len(transport.calls) == 4
    assert sum(result.error is not None for result in results) == 1
    second_turn = next(result for result in results if result.model == "a" and result.message_index == 1)
    second_turn_call = next(
        call
        for call in transport.calls
        if call.model == "a" and call.message == "two"
    )
    assert second_turn_call.messages[-2:] == (
        {"role": "assistant", "content": "[previous turn failed: cell a/one failed]"},
        {"role": "user", "content": "two"},
    )
    assert second_turn.error is None
    assert [
        (result.model, result.message_index, result.error is not None)
        for result in results
    ] == [
        ("a", 0, True),
        ("a", 1, False),
        ("b", 0, False),
        ("b", 1, False),
    ]


def test_concurrency_is_bounded_and_preserves_every_cell_once() -> None:
    transport = MatrixTransport(delay_seconds=0.03)
    models = "a,b,c,d,e"
    messages = "one,two,three"

    results = run_matrix(
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key="secret",
            model=models,
            message=messages,
        ),
        transport=transport,
        concurrency=2,
    )

    assert len(results) == 15
    assert transport.max_active == 2
    assert len(transport.calls) == 15
    assert sorted((r.model, r.message_index) for r in results) == sorted(
        (model, index) for model in "abcde" for index in range(3)
    )


def test_default_concurrency_is_four_workers() -> None:
    transport = MatrixTransport(delay_seconds=0.02)

    run_matrix(
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key="secret",
            model="a,b,c,d,e,f",
            message="one",
        ),
        transport=transport,
    )

    assert transport.max_active == 4
    assert len(transport.calls) == 6


def test_invalid_concurrency_is_rejected_before_transport() -> None:
    from ai_tester.engine import InputValidationError

    transport = MatrixTransport()
    with pytest.raises(InputValidationError, match="[Cc]oncurrency"):
        run_matrix(
            TestRequest(
                compatibility="openai",
                base_url="https://provider.example/v1",
                api_key="secret",
                model="a",
                message="one",
            ),
            transport=transport,
            concurrency=0,
        )
    assert transport.calls == []
