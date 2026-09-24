from pathlib import Path

from ai_tester.gui import _create_window_class, history_rows


def test_history_rows_contains_display_fields() -> None:
    from ai_tester.history import HistoryStore
    from ai_tester.engine import Result, TestRequest

    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model-a",
        message="hello",
    )
    store = HistoryStore(Path("/tmp/does-not-write.db"))
    row = type("Row", (), {
        "id": 4,
        "created_at": "2026-01-01T00:00:00+00:00",
        "request": request,
        "result": Result("model-a", 0, "OK", 12.5, None, None, False),
    })()
    values = history_rows([row])
    assert values[0][0] == 4
    assert "model-a" in values[0][2]
    assert "provider.example" in values[0][3]
    assert "hello" in values[0][4]
    assert "not reported" in values[0][6]
    assert values[0][7] == "ok"
