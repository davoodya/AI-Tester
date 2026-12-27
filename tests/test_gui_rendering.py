from ai_tester.engine import Result, TestRequest
from ai_tester.gui import (
    aggregate_results,
    build_stylesheet,
    is_persian,
    readable_palette,
    render_results,
    result_card_html,
    result_html,
    token_text,
)
from ai_tester.settings import UiSettings


def test_persian_detection_keeps_english_and_code_ltr() -> None:
    assert is_persian("سلام دنیا")
    assert is_persian("Hello سلام")
    assert not is_persian("Hello world")
    assert not is_persian("print('سلام')")


def test_token_text_never_turns_missing_usage_into_zero() -> None:
    assert token_text(None) == "not reported"
    assert token_text(0) == "0"


def test_aggregate_results_reports_model_and_run_summaries() -> None:
    results = [
        Result("a", 0, "ok", 10.0, 5, 2, True),
        Result("a", 1, "", 20.0, None, None, False),
        Result("b", 0, "bad", 30.0, None, None, False, error="failed"),
    ]

    summary = aggregate_results(results)

    assert summary["total_calls"] == 3
    assert summary["failed"] == 1
    assert summary["total_input_tokens"] == 5
    assert summary["total_output_tokens"] == 2
    assert summary["models"]["a"]["calls"] == 2
    assert summary["models"]["a"]["failed"] == 0
    assert summary["models"]["a"]["latency_ms"] == 30.0
    assert summary["models"]["a"]["input_tokens"] == 5
    assert summary["models"]["a"]["output_tokens"] == 2
    assert summary["models"]["b"]["failed"] == 1
    assert summary["models"]["b"]["input_tokens"] is None


def test_render_results_contains_escaped_error_and_rtl_response() -> None:
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="a",
        message="سلام",
    )
    result = Result(
        "a",
        0,
        "سلام <ok>",
        12.5,
        None,
        None,
        False,
        error="bad <input>",
        error_kind="http",
        error_explanation="provider rejected <request>",
        raw_error_body="<raw>",
    )

    html = render_results(request, [result])

    assert "dir=\"rtl\"" in html
    assert "سلام &lt;ok&gt;" in html
    assert "bad &lt;input&gt;" in html
    assert "provider rejected &lt;request&gt;" in html
    assert "&lt;raw&gt;" in html
    assert "not reported" in html


def test_result_html_marks_english_and_code_ltr() -> None:
    result = Result("a", 0, "Hello\n```python\nprint('x')\n```", 1.0, 1, 1, True)

    html = result_html(result, "hello")

    assert 'dir="ltr"' in html
    assert "Hello" in html
    assert "print" in html


def test_persian_results_emit_alignment_qt_actually_honors() -> None:
    """Qt keeps ``dir`` but only lays out on ``align``; both must be present."""
    persian = result_html(Result("a", 0, "سلام دنیا", 1.0, 1, 1, True), "hi")
    assert 'dir="rtl"' in persian
    assert 'align="right"' in persian
    assert "text-align:right" in persian

    english = result_html(Result("a", 0, "plain english", 1.0, 1, 1, True), "hi")
    assert 'dir="ltr"' in english
    assert 'align="left"' in english


def test_result_card_html_shows_collapsed_summary_and_expanded_detail() -> None:
    from ai_tester.history import HistoryRow

    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model-a",
        message="hi",
        proxy="http://127.0.0.1:8080",
    )
    result = Result("model-a", 0, "the body", 42.5, 11, 22, True)
    card = result_card_html(HistoryRow(1, "now", request, result))

    # Collapsed summary.
    assert "Base URL: https://provider.example/v1" in card
    assert "Proxy: http://127.0.0.1:8080" in card
    assert "Model: model-a" in card
    # Expanded detail.
    assert "Latency: 42.5 ms" in card
    assert "Input tokens: 11" in card
    assert "Output tokens: 22" in card
    assert "the body" in card


def test_result_card_html_reports_missing_usage_without_faking_zero() -> None:
    from ai_tester.history import HistoryRow

    request = TestRequest("openai", "https://x/v1", "k", "m", "hi")
    result = Result("m", 0, "body", 1.0, None, None, False)
    card = result_card_html(HistoryRow(1, "now", request, result))

    assert "Input tokens: not reported" in card
    assert "Output tokens: not reported" in card


def test_readable_palette_inverts_text_for_light_backgrounds() -> None:
    dark = readable_palette("#0b1220", "#2563eb")
    light = readable_palette("#ffffff", "#0ea5e9")
    assert dark["text"] == "#f8fafc"
    assert light["text"] == "#0f172a"
    # Surfaces must differ from the background so cards are visible.
    for palette in (dark, light):
        assert palette["surface"] != palette["background"]
        assert palette["border"] != palette["background"]


def test_build_stylesheet_reflects_user_settings() -> None:
    small = build_stylesheet(UiSettings(element_scale=100, font_size=10))
    large = build_stylesheet(UiSettings(element_scale=200, font_size=20))
    assert small != large
    # Larger element scale means larger padding and min-height.
    assert "padding:16px 32px" in large
    assert "font-size:36px" in large  # title = font_size + 16
    # Buttons were deliberately made shorter: 20px per 100% scale, capped.
    assert "min-height:40px" in large
    assert "min-height:20px" in small

    themed = build_stylesheet(UiSettings(background="#ffffff", accent="#ff0000"))
    assert "#ffffff" in themed
    assert "#ff0000" in themed


def test_navbar_is_transparent_and_centered() -> None:
    """Navbar must not paint its own gray background."""
    css = build_stylesheet(UiSettings())
    assert "QTabBar{background:transparent}" in css
    assert "QTabBar::tab{background:transparent" in css
    # No opaque fill behind unselected tabs.
    tab_rule = css.split("QTabBar::tab{")[1].split("}")[0]
    assert "background:transparent" in tab_rule


def test_scrollbar_styling_is_solid_not_transparent() -> None:
    """A transparent groove under a styled handle renders as visual noise."""
    css = build_stylesheet(UiSettings())
    assert "QScrollBar::add-page,QScrollBar::sub-page{background:transparent}" in css
    assert "QScrollBar::handle:vertical" in css
    # The groove itself must be an opaque color, not transparent.
    vertical = css.split("QScrollBar:vertical{")[1].split("}")[0]
    assert "background:" in vertical
    assert "transparent" not in vertical


def test_hint_text_uses_pale_yellow_on_both_themes() -> None:
    dark = readable_palette("#0b1220", "#2563eb")
    light = readable_palette("#ffffff", "#2563eb")
    assert dark["hint"] != dark["text"]
    assert light["hint"] != light["text"]
    for palette in (dark, light):
        hint = palette["hint"].lstrip("#")
        r, g, b = (int(hint[i : i + 2], 16) for i in (0, 2, 4))
        # Pale yellow: red and green clearly above blue.
        assert r > b and g > b
    # Both hint styles must be present in the generated stylesheet.
    css = build_stylesheet(UiSettings())
    assert "QLabel#muted{color:" in css
    assert "QLabel#subtitle{color:" in css


def test_stylesheet_quotes_are_stripped_to_avoid_css_injection() -> None:
    css = build_stylesheet(UiSettings(font_family='Evil";} body{display:none; .x{'))
    assert 'body{display:none' not in css
    assert "Evil" in css
