"""Tests for the navbar, results pane, theming and customization controls."""

from pathlib import Path

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _store_result(db: Path, **overrides):
    from ai_tester.engine import Result, TestRequest
    from ai_tester.history import HistoryStore

    request = TestRequest(
        compatibility="openai",
        base_url=overrides.get("base_url", "https://provider.example/v1"),
        api_key="secret",
        model=overrides.get("model", "model-a"),
        message="hello",
        proxy=overrides.get("proxy", "http://127.0.0.1:8080"),
    )
    result = Result(
        overrides.get("model", "model-a"),
        0,
        overrides.get("response", "the response body"),
        overrides.get("latency", 42.5),
        11,
        22,
        True,
    )
    return HistoryStore(db).save_run(request, [result])[0]


def test_navbar_exposes_four_panes_in_order(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        assert [window.navbar.tabText(i) for i in range(window.navbar.count())] == [
            "Main",
            "History",
            "Results",
            "Customization",
            "About",
        ]
        assert window.stack.count() == 5
        for index, page in enumerate(
            (
                window.main_scroll,
                window.history_panel,
                window.results_page,
                window.customization_page,
                window.about_page,
            )
        ):
            window.navbar.setCurrentIndex(index)
            app.processEvents()
            assert window.stack.currentWidget() is page
    finally:
        window.close()
        app.processEvents()


def test_navbar_and_history_button_stay_in_sync(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_HISTORY)
        app.processEvents()
        assert window.history_open_button.isChecked() is True
        window.navbar.setCurrentIndex(window.PAGE_MAIN)
        app.processEvents()
        assert window.history_open_button.isChecked() is False

        window.history_open_button.setChecked(True)
        app.processEvents()
        assert window.stack.currentWidget() is window.history_panel
        window.history_close_button.click()
        app.processEvents()
        assert window.stack.currentWidget() is window.main_scroll
        assert window.navbar.currentIndex() == window.PAGE_MAIN
    finally:
        window.close()
        app.processEvents()


def test_results_pane_lists_every_stored_request(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QTextBrowser, QToolButton

    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    _store_result(db, model="model-a")
    _store_result(db, model="model-b", base_url="https://other.example/v1")
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_RESULTS)
        app.processEvents()
        cards = [
            widget
            for widget in window.results_page.findChildren(QToolButton)
            if widget.isCheckable() and "model-" in widget.text()
        ]
        assert len(cards) == 2
        # Collapsed: the header shows Model / Base URL / Proxy.
        collapsed = next(card for card in cards if "model-a" in card.text())
        assert "https://provider.example/v1" in collapsed.text()
        assert "127.0.0.1:8080" in collapsed.text()
        # Expanded: a readable detail browser appears with metrics + response.
        details = window.results_page.findChildren(QTextBrowser)
        assert all(not detail.isVisible() for detail in details)
        collapsed.setChecked(True)
        app.processEvents()
        visible = [detail for detail in details if detail.isVisible()]
        assert len(visible) == 1
        text = visible[0].toPlainText()
        assert "Latency: 42.5 ms" in text
        assert "Input tokens: 11" in text
        assert "Output tokens: 22" in text
        assert "the response body" in text
        assert "2 stored result(s)" == window.results_count_label.text()
    finally:
        window.close()
        app.processEvents()


def test_results_pane_is_scrollable(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    for index in range(12):
        _store_result(db, model=f"model-{index}")
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_RESULTS)
        app.processEvents()
        assert window.results_scroll.widgetResizable() is True
        assert window.results_scroll.widget() is not None
    finally:
        window.close()
        app.processEvents()


def test_results_pane_updates_after_delete_and_new_run(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QToolButton

    from ai_tester.engine import Result
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    row_id = _store_result(db)
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_RESULTS)
        app.processEvents()
        assert "1 stored result(s)" == window.results_count_label.text()

        window._delete_history_row(row_id)
        app.processEvents()
        assert "0 stored result(s)" == window.results_count_label.text()

        from ai_tester.engine import TestRequest

        request = TestRequest("openai", "https://x/v1", "k", "m", "hi")
        window._last_request = request
        window._last_results = [Result("m", 0, "ok", 1.0, 1, 1, True)]
        window._complete(window._last_results)
        app.processEvents()
        cards = [
            widget
            for widget in window.results_page.findChildren(QToolButton)
            if widget.isCheckable()
        ]
        assert cards and "1 stored result(s)" == window.results_count_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_results_use_a_crisp_text_browser_and_resizable_splitter(
    app, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QSplitter, QTextBrowser

    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        assert isinstance(window.results, QTextBrowser)
        assert isinstance(window.results_splitter, QSplitter)
        # A one-child splitter cannot be resized; the request pane makes it real.
        assert window.results_splitter.count() == 2
        # The whole Main pane scrolls, and it holds the splitter.
        assert window.main_scroll.widget() is window.main_page
        assert window.results_splitter in window.main_page.findChildren(
            type(window.results_splitter)
        )
        assert window.results_splitter.widget(1) is window.results_panel
        window.results_splitter.setSizes([300, 600])
        app.processEvents()
        sizes = window.results_splitter.sizes()
        assert sizes[1] > sizes[0], sizes
    finally:
        window.close()
        app.processEvents()


def test_customization_controls_change_and_persist_the_theme(app, tmp_path: Path) -> None:
    from ai_tester.settings import UiSettings, load_settings
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_CUSTOMIZATION)
        app.processEvents()
        assert window.stack.currentWidget() is window.customization_page

        window.font_size_spin.setValue(16)
        app.processEvents()
        assert window.settings.font_size == 16
        assert window.font().pointSize() == 16

        window.results_font_size_spin.setValue(19)
        window.element_scale_spin.setValue(140)
        app.processEvents()
        assert window.settings.results_font_size == 19
        assert window.settings.element_scale == 140

        window.accent_combo.setCurrentText("Emerald")
        app.processEvents()
        assert window.settings.accent == "#10b981"

        window.background_combo.setCurrentText("Paper")
        app.processEvents()
        assert window.settings.background == "#f8fafc"

        stored = load_settings(window.settings_file)
        assert stored == window.settings
        assert stored.font_size == 16 and stored.accent == "#10b981"

        window._reset_theme()
        app.processEvents()
        assert window.settings == UiSettings()
        assert load_settings(window.settings_file) == UiSettings()
    finally:
        window.close()
        app.processEvents()


def test_customization_offers_presets_and_custom_entries(app, tmp_path: Path) -> None:
    from ai_tester.settings import CUSTOM_COLOR_LABEL, CUSTOM_FONT_LABEL
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    try:
        assert window.font_combo.itemText(window.font_combo.count() - 1) == CUSTOM_FONT_LABEL
        assert (
            window.background_combo.itemText(window.background_combo.count() - 1)
            == CUSTOM_COLOR_LABEL
        )
        assert window.accent_combo.itemText(window.accent_combo.count() - 1) == CUSTOM_COLOR_LABEL
        assert window.font_combo.count() > 5
        assert window.background_combo.count() > 5
    finally:
        window.close()
        app.processEvents()


def test_settings_survive_a_window_restart(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    first = _create_window_class(history_path=str(db))()
    first.font_size_spin.setValue(15)
    first.accent_combo.setCurrentText("Violet")
    first.close()
    app.processEvents()

    second = _create_window_class(history_path=str(db))()
    try:
        assert second.settings.font_size == 15
        assert second.settings.accent == "#8b5cf6"
        assert second.font().pointSize() == 15
        assert second.font_combo.currentText() == "Segoe UI"
        assert second.accent_combo.currentText() == "Violet"
    finally:
        second.close()
        app.processEvents()


def test_replay_from_history_returns_to_main_pane(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    row_id = _store_result(db)
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_HISTORY)
        app.processEvents()
        captured = []
        window._start_replay(row_id, run_callback=captured.append)
        app.processEvents()
        assert window.stack.currentWidget() is window.main_scroll
        assert window.navbar.currentIndex() == window.PAGE_MAIN
        assert captured and captured[0].base_url == "https://provider.example/v1"
    finally:
        window.close()
        app.processEvents()
