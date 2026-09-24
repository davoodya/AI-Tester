import json
from pathlib import Path

from ai_tester.gui import _create_window_class
from ai_tester.history import HistoryStore
from ai_tester.engine import Result, TestRequest


def test_history_panel_shows_rows_and_delete_refreshes_without_affecting_others(
    tmp_path: Path,
) -> None:
    from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget

    db = tmp_path / "history.db"
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model-a",
        message="hello",
        proxy=None,
    )
    store = HistoryStore(db)
    first_id, second_id = store.save_run(
        request,
        [
            Result("model-a", 0, "first", 1.0, 1, 1, True),
            Result("model-b", 0, "second", 2.0, 2, 2, True),
        ],
    )

    app = QApplication.instance() or QApplication([])
    window = _create_window_class(history_path=db)()
    try:
        table = window.findChild(QTableWidget)
        assert table is not None
        assert table.rowCount() == 2
        item_a = table.item(1, 2)
        item_b = table.item(0, 2)
        assert item_a is not None and "model-a" in item_a.text()
        assert item_b is not None and "model-b" in item_b.text()
        assert "ai-tester.db" not in window.history_notice.text()
        assert "credential" in window.history_notice.text().lower()
        assert str(db) in window.history_notice.text()
        assert "Replay" in [button.text() for button in window.findChildren(QPushButton)]

        window._delete_history_row(first_id)
        assert table.rowCount() == 1
        assert window.history_store.rows()[0].id == second_id
    finally:
        window.close()
        app.processEvents()


def test_replay_action_uses_stored_request_fields(tmp_path: Path, monkeypatch) -> None:
    from PySide6.QtWidgets import QApplication

    db = tmp_path / "history.db"
    request = TestRequest(
        compatibility="anthropic",
        base_url="https://provider.example",
        api_key="stored-secret",
        model="claude",
        message="hello",
        stream=True,
        proxy="http://127.0.0.1:8080",
        temperature=0.7,
        max_tokens=222,
        top_p=0.8,
        system_prompt="Be exact.",
        reasoning_effort="xhigh",
    )
    row_id = HistoryStore(db).save_run(request, [Result("claude", 0, "OK", 1, 1, 1, True)])[0]
    app = QApplication.instance() or QApplication([])
    window = _create_window_class(history_path=db)()
    captured = []
    try:
        window._start_replay(row_id, run_callback=lambda replayed: captured.append(replayed))
        replayed = captured[0]
        assert replayed == request
    finally:
        window.close()
        app.processEvents()
