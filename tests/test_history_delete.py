from pathlib import Path

from ai_tester.engine import Result, TestRequest
from ai_tester.history import HistoryStore


def test_delete_removes_only_selected_history_row(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model-a",
        message="hello",
    )
    first = Result("model-a", 0, "first", 1.0, 1, 1, True)
    second = Result("model-b", 0, "second", 2.0, 2, 2, True)
    first_id, second_id = store.save_run(request, [first, second])

    assert store.delete(first_id) is True
    assert store.delete(first_id) is False
    remaining = store.rows()
    assert len(remaining) == 1
    assert remaining[0].id == second_id
    assert remaining[0].result.response_text == "second"
