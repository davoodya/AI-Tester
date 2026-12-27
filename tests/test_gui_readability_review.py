"""Regression tests for the readability / layout / About-pane review pass.

Each test here corresponds to a concrete UI defect the review surfaced, so a
regression fails loudly instead of silently degrading the interface.
"""

import re
from pathlib import Path

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _seed(db: Path, count: int = 1) -> list[int]:
    from ai_tester.engine import Result, TestRequest
    from ai_tester.history import HistoryStore

    store = HistoryStore(db)
    ids: list[int] = []
    for index in range(count):
        request = TestRequest(
            compatibility="openai",
            base_url=f"https://p{index}.example/v1",
            api_key="k",
            model=f"model-{index}",
            message="hi",
            proxy="http://127.0.0.1:8080",
        )
        ids.extend(
            store.save_run(request, [Result(f"model-{index}", 0, "body", 42.5, 11, 22, True)])
        )
    return ids


# --- Item 1: metrics must be visually separated -----------------------------
def test_metric_chips_use_a_real_separator_glyph() -> None:
    """Qt drops CSS ``gap``/``flex``; only literal characters create spacing."""
    from ai_tester.engine import Result, TestRequest
    from ai_tester.gui import METRIC_SEPARATOR, result_card_html, result_html
    from ai_tester.history import HistoryRow

    assert "•" in METRIC_SEPARATOR
    request = TestRequest("openai", "https://x/v1", "k", "m", "hi")
    result = Result("m", 0, "body", 1.0, 1, 2, True)
    for markup in (
        result_html(result, "hi"),
        result_card_html(HistoryRow(1, "now", request, result)),
    ):
        assert "•" in markup
        # Each metric still carries its own color class.
        assert "metric-latency" in markup
        assert "metric-input" in markup
        assert "metric-output" in markup


# --- Item 2: history rows must fit their action buttons --------------------
def test_history_default_row_height_fits_action_buttons(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QHeaderView, QPushButton

    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    _seed(db, 3)
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_HISTORY)
        app.processEvents()
        header = window.history_table.verticalHeader()
        assert header.sectionResizeMode(0) is QHeaderView.ResizeMode.Fixed
        assert header.defaultSectionSize() >= 40
        assert window.history_table.rowHeight(0) >= 40
        buttons = [
            b for b in window.history_table.findChildren(QPushButton) if b.text() in {"Replay", "Delete"}
        ]
        assert buttons
        for button in buttons:
            assert button.height() <= window.history_table.rowHeight(0), (
                f"{button.text()} is {button.height()}px inside a "
                f"{window.history_table.rowHeight(0)}px row"
            )
    finally:
        window.close()
        app.processEvents()


# --- Item 3: Replay from the Results pane ----------------------------------
def test_results_pane_has_a_replay_button_that_returns_to_main(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QPushButton

    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    _seed(db, 2)
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_RESULTS)
        app.processEvents()
        replays = [
            b for b in window.results_page.findChildren(QPushButton) if "Replay" in b.text()
        ]
        assert len(replays) == 2
        replays[0].click()
        app.processEvents()
        assert window.stack.currentWidget() is window.main_scroll
        assert window.navbar.currentIndex() == window.PAGE_MAIN
    finally:
        window.close()
        app.processEvents()


# --- Item 4: About pane ----------------------------------------------------
def test_about_pane_contains_required_information(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QLabel

    from ai_tester.gui import (
        APP_VERSION,
        AUTHOR_NAME,
        AUTHOR_ROLE,
        REPO_URL,
        _create_window_class,
    )

    assert APP_VERSION == "v1.4"
    assert AUTHOR_NAME == "Davood Yahay"
    assert AUTHOR_ROLE == "Cyber Security Consultant, Red Team Tools Developer"
    assert REPO_URL == "https://github.com/davoodya/AI-Tester"

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        assert "About" in [window.navbar.tabText(i) for i in range(window.navbar.count())]
        window.navbar.setCurrentIndex(window.PAGE_ABOUT)
        app.processEvents()
        assert window.stack.currentWidget() is window.about_page
        text = " ".join(
            label.text() for label in window.about_page.findChildren(QLabel) if label.text()
        )
        assert AUTHOR_NAME in text
        assert AUTHOR_ROLE in text
        assert APP_VERSION in text
        assert "github.com/davoodya/AI-Tester" in text
        # The logo asset must resolve next to the icon folder.
        assert window._logo_path().exists()
    finally:
        window.close()
        app.processEvents()


# --- Item 5: navbar centered + transparent ---------------------------------
def test_navbar_is_transparent_and_centered(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        css = window.styleSheet()
        assert "QTabBar{background:transparent}" in css
        assert "QTabBar::tab{background:transparent" in css
        assert window.navbar.drawBase() is False
        # Centered: the bar sits in the middle of the window, not flush left.
        window_width = window.width()
        bar = window.navbar
        left_gap = bar.x()
        right_gap = window_width - (bar.x() + bar.width())
        assert left_gap > 0, "navbar should not be flush left"
        assert abs(left_gap - right_gap) <= 4, (left_gap, right_gap)
        # Tabs must hug their labels. Stretching them (``setExpanding(True)``)
        # still centers the *group* but leaves each label hugging one edge of its
        # oversized button, which is what the user reported.
        assert window.navbar.expanding() is False
        widths = [window.navbar.tabRect(i).width() for i in range(window.navbar.count())]
        assert len(set(widths)) > 1, f"tabs all share one width, so they are stretched: {widths}"
    finally:
        window.close()
        app.processEvents()


# --- Item 6: whole-Main-pane scroll + inputs in the initial viewport --------
def test_main_pane_scrolls_as_a_whole_and_inputs_fit_initial_viewport(
    app, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QScrollBar

    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        # The whole Main pane is scrollable, not just the input column.
        assert window.stack.currentWidget() is window.main_scroll
        assert window.main_scroll.widget() is window.main_page
        # Results keeps its own inner scrolling.
        assert isinstance(window.results.verticalScrollBar(), QScrollBar)
        # At the default window size nothing needs scrolling.
        bar = window.main_scroll.verticalScrollBar()
        assert bar.maximum() == 0, "default view should fit without scrolling"
        viewport_bottom = window.main_scroll.viewport().height()
        for name in ("base_url", "api_key", "model", "proxy"):
            field = getattr(window, name)
            top = field.mapTo(window.main_scroll.viewport(), field.rect().topLeft()).y()
            assert top >= 0 and top + field.height() <= viewport_bottom, name
        message = window.messages[0]
        top = message.mapTo(window.main_scroll.viewport(), message.rect().topLeft()).y()
        assert top >= 0 and top + message.height() <= viewport_bottom
    finally:
        window.close()
        app.processEvents()


# --- Item 7: reasoning effort outside Advanced -----------------------------
def test_reasoning_effort_sits_next_to_streaming_not_in_advanced(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        assert window.advanced_box.isVisible() is False
        assert window.effort not in window.advanced_box.findChildren(type(window.effort))
        assert window.effort in window.request_pane.findChildren(type(window.effort))
        assert window.stream in window.request_pane.findChildren(type(window.stream))
        window.advanced_toggle.setChecked(True)
        app.processEvents()
        assert window.effort not in window.advanced_box.findChildren(type(window.effort))
        # The value still reaches the request.
        window.api_key.setText("secret")
        window.model.setText("test-model")
        window.messages[0].setPlainText("hello")
        window.effort.setCurrentText("High")
        assert window._request().reasoning_effort == "high"
    finally:
        window.close()
        app.processEvents()


# --- Item 8: scrollbars are opaque and flat --------------------------------
def test_scrollbars_use_opaque_flat_colors(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class, readable_palette

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    try:
        css = window.styleSheet()
        palette = readable_palette(window.settings.background, window.settings.accent)
        assert "QScrollBar:vertical{background:" + palette["background"] in css
        assert "QScrollBar::handle:vertical{background:" + palette["muted"] in css
        # Groove must not be transparent (that produced the dithered look).
        assert "QScrollBar:vertical{background:transparent" not in css
    finally:
        window.close()
        app.processEvents()


# --- Item 9: hint text is legible light-yellow -----------------------------
def test_hint_text_uses_a_readable_pale_yellow(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QLabel

    from ai_tester.gui import _create_window_class, readable_palette

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        palette = readable_palette(window.settings.background, window.settings.accent)
        hint = palette["hint"]
        assert hint.startswith("#") and len(hint) == 7
        # Light, warm, and clearly brighter than a dark background.
        red, green, blue = (int(hint[i : i + 2], 16) for i in (1, 3, 5))
        assert red > 200 and green > 200 and blue > 140, hint
        assert red >= green >= blue, "hint should read as warm pale yellow"
        for name in ("results_count_label", "results_hint"):
            label = getattr(window, name)
            assert label.objectName() in {"muted", "subtitle"}, name
        subtitle_labels = [
            label
            for label in window.findChildren(QLabel)
            if label.objectName() == "subtitle"
        ]
        assert subtitle_labels and subtitle_labels[0].text()
        assert "QLabel#muted{color:" + hint in window.styleSheet()
    finally:
        window.close()
        app.processEvents()


# --- Item 10 + 11: button height and the Back button label -----------------
def test_buttons_are_compact_and_history_back_button_is_renamed(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        assert window.history_close_button.text() == "Back to Main Pane"
        for name in ("run_button", "stop_button"):
            assert getattr(window, name).sizeHint().height() <= 40, name
    finally:
        window.close()
        app.processEvents()


# --- Regressions found while reviewing the rendered output ----------------
def test_metric_separator_survives_into_the_rendered_widget(app, tmp_path: Path) -> None:
    """The gap must exist in the *rendered* document, not just the source HTML.

    Qt drops ``display:flex``/``gap`` and ignores ``margin`` on inline spans, so
    a CSS-only gap silently disappears. This asserts the literal separator
    reaches the widget's plain text, which is what the user actually reads.
    """
    from ai_tester.engine import Result, TestRequest
    from ai_tester.gui import _create_window_class, render_results

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        request = TestRequest("openai", "https://x/v1", "k", "m", "hi")
        results = [Result("m", 0, "body", 234.5, 120, 340, True)]
        window.results.setHtml(render_results(request, results, window.settings))
        app.processEvents()

        rendered = window.results.toHtml()
        assert "flex" not in rendered, "Qt cannot honor flexbox; the gap would vanish"
        metric_line = next(
            line for line in window.results.toPlainText().splitlines() if "Latency" in line
        )
        assert "•" in metric_line
        # The chips must be separated by real characters, not run together.
        assert re.search(r"Latency:.*\S\s+•\s+Input", metric_line), metric_line
        assert re.search(r"Input:.*\S\s+•\s+Output", metric_line), metric_line
        # And nothing may be glued directly together.
        assert "msInput" not in metric_line and "120Output" not in metric_line
    finally:
        window.close()
        app.processEvents()


def test_about_logo_asset_is_bundled_by_the_spec() -> None:
    """The About logo must ship in the EXE or it silently disappears.

    A missing ``datas`` entry does not fail the build; the pane just renders
    without a logo at runtime. Assert the spec carries the asset.
    """
    from ai_tester.gui import ABOUT_LOGO_NAME

    spec = (Path(__file__).parents[1] / "ai-tester.spec").read_text(encoding="utf-8")
    assert ABOUT_LOGO_NAME in spec, "About logo missing from the PyInstaller spec"
    assert (Path(__file__).parents[1] / "icon" / ABOUT_LOGO_NAME).exists()


def test_about_logo_actually_renders_in_the_widget(app, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QLabel

    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_ABOUT)
        app.processEvents()
        logos = [
            label
            for label in window.about_page.findChildren(QLabel)
            if label.objectName() == "aboutLogo"
        ]
        assert len(logos) == 1
        pixmap = logos[0].pixmap()
        assert not pixmap.isNull(), "About logo did not render"
        assert pixmap.width() > 0 and pixmap.height() > 0
    finally:
        window.close()
        app.processEvents()


# --- Item 14: the extended customization controls -------------------------
def test_extended_customization_controls_exist_and_persist(app, tmp_path: Path) -> None:
    from ai_tester.settings import load_settings
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        window.navbar.setCurrentIndex(window.PAGE_CUSTOMIZATION)
        app.processEvents()

        # A one-click theme preset.
        assert window.theme_combo.count() >= 5
        window.theme_combo.setCurrentText("Dracula")
        app.processEvents()
        assert window.settings.background == "#282a36"
        assert window.settings.accent == "#bd93f9"

        # Corner radius and line spacing spinners.
        window.corner_radius_spin.setValue(0)
        app.processEvents()
        assert window.settings.corner_radius == 0
        window.line_height_spin.setValue(200)
        app.processEvents()
        assert window.settings.line_height == 200

        # Everything must survive a reload.
        stored = load_settings(window.settings_file)
        assert stored.background == "#282a36"
        assert stored.corner_radius == 0
        assert stored.line_height == 200
    finally:
        window.close()
        app.processEvents()


def test_text_color_override_and_auto_contrast(app, tmp_path: Path) -> None:
    from ai_tester.settings import load_settings
    from ai_tester.gui import _create_window_class

    window = _create_window_class(history_path=str(tmp_path / "history.db"))()
    window.show()
    try:
        window.text_color_combo.setCurrentText("Ink")
        app.processEvents()
        assert window.settings.text_color == "#0f172a"
        assert "#0f172a" in window.styleSheet()

        # "Auto (contrast)" clears the override so the theme derives its own.
        window.text_color_combo.setCurrentText("Auto (contrast)")
        app.processEvents()
        assert window.settings.text_color == ""
        assert load_settings(window.settings_file).text_color == ""
    finally:
        window.close()
        app.processEvents()


def test_line_height_setting_reaches_the_rendered_css() -> None:
    from ai_tester.gui import response_css
    from ai_tester.settings import UiSettings

    tight = response_css(UiSettings(line_height=100))
    airy = response_css(UiSettings(line_height=220))
    assert "line-height:1.0" in tight
    assert "line-height:2.2" in airy


def test_corner_radius_zero_produces_square_corners() -> None:
    from ai_tester.gui import build_stylesheet
    from ai_tester.settings import UiSettings

    square = build_stylesheet(UiSettings(corner_radius=0))
    rounded = build_stylesheet(UiSettings(corner_radius=14))
    assert "border-radius:0px" in square
    assert "border-radius:14px" in rounded
