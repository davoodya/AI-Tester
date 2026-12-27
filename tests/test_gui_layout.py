"""GUI layout and interaction regression tests."""

from pathlib import Path

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_messages_start_ltr_and_switch_to_rtl_from_persian(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        field = window.messages[0]
        assert field.layoutDirection().name == "LeftToRight"
        field.setPlainText("Hello world")
        assert field.layoutDirection().name == "LeftToRight"
        field.setPlainText("سلام دنیا")
        assert field.layoutDirection().name == "RightToLeft"
    finally:
        window.close()
        app.processEvents()


def test_typing_in_messages_does_not_trigger_recursive_signal_crash(app, tmp_path: Path) -> None:
    from PySide6.QtTest import QTest

    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        field = window.messages[0]
        field.setFocus()
        QTest.keyClicks(field, "hello")
        app.processEvents()
        QTest.keyClicks(field, " ")
        app.processEvents()
        field.setFocus()
        QTest.keyClicks(field, "s")
        app.processEvents()
        assert field.toPlainText() == "hello s"
    finally:
        window.close()
        app.processEvents()


def test_results_history_layout_is_resizable_and_history_starts_collapsed(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QSplitter

    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        assert isinstance(window.results_splitter, QSplitter)
        # The Main pane is wrapped in a whole-pane scroll area.
        assert window.stack.currentWidget() is window.main_scroll
        assert window.main_scroll.widget() is window.main_page
        assert window.history_panel.parentWidget() is window.stack
        assert window.history_open_button.isChecked() is False
        assert window.history_panel.isVisible() is False

        window.history_open_button.setChecked(True)
        app.processEvents()
        assert window.stack.currentWidget() is window.history_panel
        assert window.history_panel.isVisible() is True
        assert window.history_table.minimumHeight() >= 220

        window.history_close_button.click()
        app.processEvents()
        assert window.stack.currentWidget() is window.main_scroll
        assert window.history_panel.isVisible() is False
        assert window.history_open_button.isChecked() is False
    finally:
        window.close()
        app.processEvents()


def test_replay_closes_history_before_running_request(app, tmp_path: Path) -> None:
    from ai_tester.engine import Result, TestRequest
    from ai_tester.gui import _create_window_class
    from ai_tester.history import HistoryStore

    db = tmp_path / "history.db"
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model",
        message="hello",
    )
    row_id = HistoryStore(db).save_run(request, [Result("model", 0, "OK", 1, 1, 1, True)])[0]
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.history_open_button.click()
        app.processEvents()
        assert window.stack.currentWidget() is window.history_panel
        captured = []
        window._start_replay(row_id, run_callback=captured.append)
        app.processEvents()
        assert window.stack.currentWidget() is window.main_scroll
        assert window.history_open_button.isChecked() is False
        assert captured[0] == request
    finally:
        window.close()
        app.processEvents()


def test_history_actions_have_fixed_readable_button_widths(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QPushButton

    from ai_tester.engine import Result, TestRequest
    from ai_tester.gui import _create_window_class
    from ai_tester.history import HistoryStore

    db = tmp_path / "history.db"
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model",
        message="hello",
    )
    HistoryStore(db).save_run(request, [Result("model", 0, "ok", 1.0, 1, 1, True)])
    window = _create_window_class(history_path=str(db))()
    try:
        window.history_open_button.setChecked(True)
        app.processEvents()
        actions = [b for b in window.history_table.findChildren(QPushButton) if b.text() in {"Replay", "Delete"}]
        assert {b.text() for b in actions} == {"Replay", "Delete"}
        assert all(b.minimumWidth() >= 72 for b in actions)
    finally:
        window.close()
        app.processEvents()
