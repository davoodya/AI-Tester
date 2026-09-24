from pathlib import Path

from ai_tester.history import HistoryStore
from ai_tester.engine import Result, TestRequest


def request() -> TestRequest:
    return TestRequest(
        compatibility="anthropic",
        base_url="https://provider.example",
        api_key="stored-secret",
        model="claude-test",
        message="first,second",
        stream=True,
        proxy="http://127.0.0.1:8080",
        temperature=0.7,
        max_tokens=222,
        top_p=0.8,
        system_prompt="Be exact.",
        reasoning_effort="xhigh",
    )


def result() -> Result:
    return Result(
        model="claude-test",
        message_index=0,
        response_text="OK",
        latency_ms=12.5,
        input_tokens=7,
        output_tokens=3,
        usage_reported=True,
    )


def test_history_round_trips_request_and_result_and_replay_fidelity(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    original = request()

    row_id = store.save_run(original, [result()])[0]
    row = store.rows()[0]
    replayed = store.replay_request(row_id)

    expected_turn = TestRequest(
        compatibility="anthropic",
        base_url="https://provider.example",
        api_key="stored-secret",
        model="claude-test",
        message="first",
        stream=True,
        proxy="http://127.0.0.1:8080",
        temperature=0.7,
        max_tokens=222,
        top_p=0.8,
        system_prompt="Be exact.",
        reasoning_effort="xhigh",
        messages=({"role": "user", "content": "first"},),
    )
    assert row.request == expected_turn
    assert replayed == expected_turn
    assert row.result == result()
    assert row.result.input_tokens == 7
    assert row.result.output_tokens == 3
    assert row.request.stream is True
    assert row.request.proxy == "http://127.0.0.1:8080"
    assert row.request.temperature == 0.7
    assert row.request.max_tokens == 222
    assert row.request.top_p == 0.8
    assert row.request.system_prompt == "Be exact."
    assert row.request.reasoning_effort == "xhigh"
    assert store.latest_request() == expected_turn


def test_history_creates_database_with_owner_only_permissions(tmp_path: Path) -> None:
    path = tmp_path / "history.db"
    HistoryStore(path).save_run(request(), [result()])

    assert path.stat().st_mode & 0o777 == 0o600
