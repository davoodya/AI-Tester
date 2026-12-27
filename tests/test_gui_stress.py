"""Stress and crash-hunt tests for the GUI.

These exercise the paths a user actually hits (rapid navigation, theme churn,
deleting rows while cards are expanded, many messages) and assert the process
survives them.
"""

from pathlib import Path

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _seed(db: Path, count: int = 5) -> list[int]:
    from ai_tester.engine import Result, TestRequest
    from ai_tester.history import HistoryStore

    store = HistoryStore(db)
    ids: list[int] = []
    for index in range(count):
        request = TestRequest(
            compatibility="openai",
            base_url=f"https://provider-{index}.example/v1",
            api_key="secret",
            model=f"model-{index}",
            message="hello",
            proxy=None if index % 2 else f"http://127.0.0.1:{9000 + index}",
        )
        results = [
            Result(f"model-{index}", 0, f"body {index}", 1.0 + index, index, index * 2, True)
        ]
        if index % 3 == 0:
            results.append(
                Result(
                    f"model-{index}",
                    0,
                    "",
                    2.0,
                    None,
                    None,
                    False,
                    error="boom",
                    error_kind="http",
                    error_explanation="rejected",
                    raw_error_body="<raw>",
                )
            )
        ids.extend(store.save_run(request, results))
    return ids


def test_navigating_every_pane_repeatedly_does_not_crash(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    _seed(db, 4)
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        for _ in range(12):
            for index in range(4):
                window.navbar.setCurrentIndex(index)
                app.processEvents()
    finally:
        window.close()
        app.processEvents()


def test_theme_churn_while_on_every_pane_does_not_crash(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    _seed(db, 3)
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        for index in range(4):
            window.navbar.setCurrentIndex(index)
            app.processEvents()
            for size in (8, 20, 32, 11):
                window.font_size_spin.setValue(size)
                app.processEvents()
                window.results_font_size_spin.setValue(size)
                app.processEvents()
            window.background_combo.setCurrentText("White")
            window.accent_combo.setCurrentText("Amber")
            app.processEvents()
    finally:
        window.close()
        app.processEvents()


def test_expanding_cards_then_deleting_rows_does_not_crash(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QToolButton

    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    ids = _seed(db, 5)
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_RESULTS)
        app.processEvents()
        toggles = [
            widget
            for widget in window.results_page.findChildren(QToolButton)
            if widget.isCheckable()
        ]
        assert toggles
        for toggle in toggles:
            toggle.setChecked(True)
        app.processEvents()
        for row_id in ids:
            window._delete_history_row(row_id)
            app.processEvents()
        assert window.results_count_label.text() == "0 stored result(s)"
        window._refresh_results_pane()
        app.processEvents()
    finally:
        window.close()
        app.processEvents()


def test_many_messages_add_and_remove_does_not_crash(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QGroupBox, QPushButton, QTextEdit

    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        group = next(
            item
            for item in window.findChildren(QGroupBox)
            if item.title() == "Messages"
        )
        layout = group.layout()
        for _ in range(15):
            window._add_message_widget(layout)
        app.processEvents()
        assert len(window.messages) == 16
        for field in window.messages[1:]:
            field.setPlainText("x" * 200)
        app.processEvents()
        # Remove down to one field; the last one must stay.
        while len(window.messages) > 1:
            field = window.messages[-1]
            row = field.parentWidget()
            assert row is not None
            buttons = row.findChildren(QPushButton)
            buttons[-1].click()
            app.processEvents()
        assert len(window.messages) == 1
        assert all(isinstance(field, QTextEdit) for field in window.messages)
    finally:
        window.close()
        app.processEvents()


def test_persian_and_code_responses_render_both_directions(app, tmp_path: Path) -> None:
    from ai_tester.engine import Result, TestRequest
    from ai_tester.gui import _create_window_class, render_results

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        request = TestRequest("openai", "https://x/v1", "k", "m", "hi")
        window._last_request = request
        window._last_results = [
            Result("m", 0, "سلام دنیا", 1.0, 1, 1, True),
            Result("m", 1, "```python\nprint('x')\n```", 2.0, 2, 2, True),
            Result("m", 2, "plain english", 3.0, None, None, False),
        ]
        window.results.setHtml(
            render_results(request, window._last_results, window.settings)
        )
        app.processEvents()
        rendered = window.results.toHtml()
        # Qt normalizes <pre> away and treats align="left" as the default, so
        # assert on what it actually keeps: the RTL flag and right alignment.
        assert 'dir="rtl"' in rendered or "dir='rtl'" in rendered
        assert 'align="right"' in rendered
        assert "not reported" in window.results.toPlainText()
        assert "plain english" in window.results.toPlainText()
        assert "سلام دنیا" in window.results.toPlainText()
    finally:
        window.close()
        app.processEvents()


def test_run_with_invalid_numeric_input_reports_error_without_crashing(
    app, tmp_path: Path
) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        window.temperature.setText("not-a-number")
        window.run_button.click()
        app.processEvents()
        assert "Input error" in window.status.text()
        assert window.worker is None
    finally:
        window.close()
        app.processEvents()


def test_empty_history_and_empty_results_are_safe(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        assert window.history_table.rowCount() == 0
        window.navbar.setCurrentIndex(window.PAGE_RESULTS)
        app.processEvents()
        assert window.results_count_label.text() == "0 stored result(s)"
        window._start_replay(9999, run_callback=lambda request: None)
        app.processEvents()
        assert "not found" in window.status.text().lower()
    finally:
        window.close()
        app.processEvents()
