"""PySide6 GUI for AI Tester.

The rendering helpers are deliberately pure and importable without Qt so they can be
unit-tested on headless CI. The widget layer starts only when :func:`main` is called.
"""

from __future__ import annotations

import html
import re
import sqlite3
import sys
import threading
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from .engine import Result, TestRequest, parse_items, run_matrix
from .history import HistoryStore
from .settings import (
    ACCENT_PRESETS,
    BACKGROUND_PRESETS,
    CUSTOM_COLOR_LABEL,
    CUSTOM_FONT_LABEL,
    MAX_CORNER_RADIUS,
    MAX_ELEMENT_SCALE,
    MAX_FONT_SIZE,
    MAX_LINE_HEIGHT,
    MIN_CORNER_RADIUS,
    MIN_ELEMENT_SCALE,
    MIN_FONT_SIZE,
    MIN_LINE_HEIGHT,
    TEXT_PRESETS,
    THEME_PRESETS,
    CUSTOM_PRESET_LABEL,
    UiSettings,
    accent_choices,
    background_choices,
    font_choices,
    load_settings,
    save_settings,
    settings_path,
    text_choices,
    theme_choices,
)


_PERSIAN_RE = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]")
_CODE_RE = re.compile(
    r"```.*?```|`[^`]*`|\b(?:print|def|import|return|function|const|let)\s*[\(\{:]",
    re.DOTALL,
)


def is_persian(text: str) -> bool:
    """Return whether a response should render right-to-left."""
    if not text or _CODE_RE.search(text):
        return False
    persian = len(_PERSIAN_RE.findall(text))
    letters = sum(1 for character in text if character.isalnum())
    return bool(letters and persian / letters >= 0.30)


def token_text(value: int | None) -> str:
    return "not reported" if value is None else str(value)


def history_rows(rows: Iterable[Any]) -> list[tuple[int, str, str, str, str, str, str, str]]:
    """Return the history table view model without depending on Qt."""
    return [
        (
            row.id,
            row.created_at,
            row.request.model,
            row.request.base_url,
            row.request.message,
            f"{row.result.latency_ms} ms",
            f"{token_text(row.result.input_tokens if row.result.usage_reported else None)} / "
            f"{token_text(row.result.output_tokens if row.result.usage_reported else None)}",
            "error" if row.result.error is not None else "ok",
        )
        for row in rows
    ]


def aggregate_results(results: Iterable[Result]) -> dict[str, Any]:
    """Build model-level and whole-run aggregates without guessing missing usage."""
    items = list(results)
    grouped: dict[str, list[Result]] = defaultdict(list)
    for result in items:
        grouped[result.model].append(result)

    def metrics(values: list[Result]) -> dict[str, Any]:
        inputs = [r.input_tokens for r in values if r.usage_reported and r.input_tokens is not None]
        outputs = [r.output_tokens for r in values if r.usage_reported and r.output_tokens is not None]
        return {
            "calls": len(values),
            "failed": sum(r.error is not None for r in values),
            "latency_ms": round(sum(r.latency_ms for r in values), 1),
            "input_tokens": sum(inputs) if inputs else None,
            "output_tokens": sum(outputs) if outputs else None,
        }

    return {
        "total_calls": len(items),
        "failed": sum(item.error is not None for item in items),
        "latency_ms": round(sum(item.latency_ms for item in items), 1),
        "total_input_tokens": metrics(items)["input_tokens"],
        "total_output_tokens": metrics(items)["output_tokens"],
        "models": {model: metrics(values) for model, values in grouped.items()},
    }


def _shade(color: str, factor: float) -> str:
    """Lighten (factor > 1) or darken (factor < 1) a ``#rrggbb`` color.

    Kept dependency-free and unit-testable so the readable palette can be
    verified without Qt.
    """
    text = color.lstrip("#")
    if len(text) != 6:
        return color
    try:
        channels = [int(text[index : index + 2], 16) for index in (0, 2, 4)]
    except ValueError:
        return color
    adjusted = [max(0, min(255, round(channel * factor))) for channel in channels]
    return "#" + "".join(f"{channel:02x}" for channel in adjusted)


def readable_palette(background: str, accent: str, text_override: str = "") -> dict[str, str]:
    """Derive a high-contrast, AA-readable palette from two user colors.

    Text sits on ``background`` at >= 7:1 contrast, surfaces are a visible
    step away from the background in whichever direction stays readable, and
    the accent is paired with a legible foreground. Deriving surfaces by
    *lightening only* would make cards invisible on a light theme, so the
    direction is chosen from the background's luminance.

    ``text_override`` lets the user pin an exact text color; when empty the
    color is derived so the theme always stays readable.
    """
    light_theme = _relative_luminance(background) >= 0.45
    text = text_override or ("#0f172a" if light_theme else "#f8fafc")
    muted = "#334155" if light_theme else "#cbd5e1"
    # Move away from the background: darker on light themes, lighter on dark.
    surface = _shade(background, 0.94 if light_theme else 1.35)
    border = _shade(background, 0.82 if light_theme else 1.9)
    accent_text = "#ffffff" if _relative_luminance(accent) < 0.55 else "#0f172a"
    # Hint / helper text is a pale yellow so it stays legible on both themes.
    hint = "#7a6410" if light_theme else "#f3e6a3"
    return {
        "background": background,
        "surface": surface,
        "border": border,
        "text": text,
        "muted": muted,
        "hint": hint,
        "accent": accent,
        "accent_text": accent_text,
        "success": "#047857" if light_theme else "#34d399",
        "warning": "#b45309" if light_theme else "#fbbf24",
        "danger": "#be123c" if light_theme else "#fb7185",
        "info": "#0e7490" if light_theme else "#67e8f9",
        "output": "#047857" if light_theme else "#a7f3d0",
    }


def _relative_luminance(color: str) -> float:
    text = color.lstrip("#")
    if len(text) != 6:
        return 0.0
    try:
        channels = [int(text[index : index + 2], 16) / 255 for index in (0, 2, 4)]
    except ValueError:
        return 0.0
    linear = [
        channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def response_css(settings: Any | None = None) -> str:
    """Readable, DPI-crisp document CSS for rendered responses.

    Uses ``pt`` (not ``px``) so text scales with the user's DPI, and derives the
    line height from the user's ``line_height`` preference (a percentage).
    """
    size = getattr(settings, "results_font_size", 11) or 11
    # line_height is a percentage; 155 -> 1.55.
    raw_height = getattr(settings, "line_height", 155) or 155
    try:
        line_height = max(1.0, min(2.5, round(int(raw_height) / 100.0, 2)))
    except (TypeError, ValueError):
        line_height = 1.55
    palette = readable_palette(
        getattr(settings, "background", "#0b1220") or "#0b1220",
        getattr(settings, "accent", "#2563eb") or "#2563eb",
        getattr(settings, "text_color", "") or "",
    )
    return (
        f"body{{font-family:'Segoe UI','Noto Sans',sans-serif;font-size:{size}pt;"
        f"line-height:{line_height};color:{palette['text']}}}"
        f".response{{font-family:'Cascadia Mono','Consolas',monospace;"
        f"font-size:{size}pt;line-height:{line_height};white-space:pre-wrap;"
        f"color:{palette['text']}}}"
    )


# Qt's rich-text engine silently drops ``display:flex``, ``gap``, and
# margin/padding on inline spans. Only literal characters create separation, so
# metric chips are joined with real separator glyphs instead of relying on CSS.
METRIC_SEPARATOR = "&nbsp;&nbsp;•&nbsp;&nbsp;"


def _metric_chips(chips: Iterable[tuple[str, str]]) -> str:
    """Join colorized metric chips with a rendered separator.

    ``chips`` is an iterable of ``(css_class, text)`` pairs. A non-breaking-space
    bullet is used because Qt keeps those as real content, unlike CSS gaps.
    """
    parts: list[str] = []
    for css_class, text in chips:
        parts.append(f'<span class="metric {css_class}">{html.escape(str(text))}</span>')
    return METRIC_SEPARATOR.join(parts)


def _direction_attrs(text: str) -> tuple[str, str, str]:
    """Return ``(dir, align, extra_style)`` for a response block.

    Qt's rich-text engine keeps the ``dir`` attribute but does not use it to
    lay text out; it only honors ``align``/``text-align``. Emitting both keeps
    the markup semantically correct for other consumers while actually
    right-aligning Persian text in the GUI.
    """
    if is_persian(text):
        return "rtl", "right", "direction:rtl;text-align:right;"
    return "ltr", "left", "direction:ltr;text-align:left;"


def result_html(result: Result, message_preview: str) -> str:
    direction, align, style = _direction_attrs(result.response_text)
    response = html.escape(result.response_text)
    status = "error" if result.error is not None else "ok"
    metrics = _metric_chips(
        [
            ("metric-latency", f"Latency: {result.latency_ms} ms"),
            (
                "metric-input",
                f"Input: {token_text(result.input_tokens if result.usage_reported else None)}",
            ),
            (
                "metric-output",
                f"Output: {token_text(result.output_tokens if result.usage_reported else None)}",
            ),
        ]
    )
    parts = [
        f'<article class="result-card {status}" data-model="{html.escape(result.model)}">',
        f'<div class="result-head"><strong>{html.escape(result.model)}</strong>',
        f'<span>Turn {result.message_index + 1}</span></div>',
        f'<div class="message-preview">Prompt: {html.escape(message_preview)}</div>',
        f'<pre class="response" dir="{direction}" align="{align}" '
        f'style="{style}">{response}</pre>',
        f'<div class="metrics">{metrics}</div>',
    ]
    if result.warning:
        parts.append(f'<div class="warning">Warning: {html.escape(result.warning)}</div>')
    if result.error is not None:
        parts.append(
            f'<div class="error">Error ({html.escape(result.error_kind or "unknown")}): '
            f'{html.escape(result.error)}</div>'
        )
        if result.error_explanation:
            parts.append(f'<div class="explanation">Why: {html.escape(result.error_explanation)}</div>')
        if result.raw_error_body is not None:
            parts.append(f'<pre class="provider-error">{html.escape(result.raw_error_body)}</pre>')
    parts.append("</article>")
    return "".join(parts)


_FONT_FAMILY_SAFE = re.compile(r"[^A-Za-z0-9 _\-.]")


APP_VERSION = "v1.4"
REPO_URL = "https://github.com/davoodya/AI-Tester"
AUTHOR_NAME = "Davood Yahay"
AUTHOR_ROLE = "Cyber Security Consultant, Red Team Tools Developer"
ABOUT_LOGO_NAME = "YakuzaCyberSecLogo.png"

ABOUT_SUMMARY = (
    "AI Tester is a provider-agnostic endpoint testing tool for OpenAI-compatible and "
    "Anthropic-compatible APIs. It sends the same conversation to several models at once, "
    "measures latency and token usage, and keeps every request in a local SQLite database "
    "so any past run can be replayed exactly as it was."
)
ABOUT_FEATURES = (
    ("Multi-model matrix", "Run one conversation across many models in a single pass."),
    ("Provider agnostic", "OpenAI-compatible and Anthropic-compatible request formats."),
    ("Exact replay", "Every run is stored with the full request snapshot, including credentials."),
    ("Streaming", "Optional streamed responses with per-result accounting."),
    ("Thinking control", "Reasoning-effort selection, including custom literal values."),
    ("Local-first", "No telemetry; the history database stays on your machine."),
)


def safe_font_family(name: str) -> str:
    """Reduce a font family to characters that cannot break out of a CSS rule.

    Font names come from the settings file, which a user can hand-edit, so the
    value is embedded in a stylesheet. Allowing only letters, digits, spaces,
    hyphens, underscores and dots makes it impossible to terminate the
    ``font-family:'…'`` declaration and inject arbitrary rules.
    """
    cleaned = _FONT_FAMILY_SAFE.sub("", str(name or "")).strip()
    return cleaned or "Segoe UI"


def _clamp_radius(value: Any, scale: float) -> int:
    """Clamp a corner radius and scale it with the element scale.

    ``corner_radius`` is a user preference in logical pixels; the element scale
    multiplies it so a larger UI also gets proportionally rounder corners.
    """
    try:
        radius = int(value)
    except (TypeError, ValueError):
        radius = 8
    return max(0, min(16, round(radius * scale)))


def build_stylesheet(settings: UiSettings | None = None) -> str:
    """Build the full Qt stylesheet from the user's settings.

    Kept as a module-level pure function so the generated CSS can be asserted
    in tests without instantiating a window.
    """
    settings = settings or UiSettings()
    palette = readable_palette(
        settings.background, settings.accent, getattr(settings, "text_color", "")
    )
    scale = settings.element_scale / 100.0
    pad = max(4, round(8 * scale))
    radius = _clamp_radius(getattr(settings, "corner_radius", 8), scale)
    family = safe_font_family(settings.font_family)
    accent_hover = _shade(palette["accent"], 1.18)
    return "".join(
        (
            f"QMainWindow{{background:{palette['background']};color:{palette['text']}}}",
            f"QWidget{{color:{palette['text']}}}",
            f"QGroupBox{{border:1px solid {palette['border']};border-radius:{radius}px;"
            f"margin-top:12px;padding:12px}}",
            f"QGroupBox:title{{color:{palette['muted']};font-weight:600}}",
            f"QLineEdit,QTextEdit,QTextBrowser,QSpinBox,QComboBox{{background:{palette['surface']};"
            f"color:{palette['text']};border:1px solid {palette['border']};"
            f"border-radius:{radius}px;padding:{pad}px}}",
            f"QLineEdit:focus,QTextEdit:focus,QTextBrowser:focus,QSpinBox:focus,"
            f"QComboBox:focus{{border:1px solid {palette['accent']}}}",
            f"QPushButton{{background:{palette['accent']};color:{palette['accent_text']};border:0;"
            f"border-radius:{radius}px;padding:{pad - 2}px {pad * 2}px;"
            f"min-height:{max(14, round(20 * scale))}px}}",
            f"QPushButton:hover{{background:{accent_hover}}}",
            f"QPushButton:disabled{{background:{palette['border']};color:{palette['muted']}}}",
            f"QToolButton{{background:{palette['surface']};border:1px solid {palette['border']};"
            f"border-radius:{radius}px;padding:{pad - 2}px;min-height:{max(14, round(20 * scale))}px;"
            f"text-align:left}}",
            f"QToolButton:hover{{border-color:{palette['accent']}}}",
            f"QToolButton:checked{{border-color:{palette['accent']};color:{palette['accent']}}}",
            # Navbar: transparent, centered, and themed only via the accent.
            f"QTabBar{{background:transparent}}",
            f"QTabBar::tab{{background:transparent;color:{palette['muted']};"
            f"padding:{pad}px {pad * 2}px;margin:0 3px;border:0;"
            f"border-bottom:2px solid transparent}}",
            f"QTabBar::tab:selected{{background:transparent;color:{palette['accent']};"
            f"font-weight:700;border-bottom:2px solid {palette['accent']}}}",
            f"QTabBar::tab:hover:!selected{{color:{palette['text']}}}",
            f"QLabel#title{{font-size:{settings.font_size + 16}px;font-weight:700}}",
            f"QLabel#subtitle{{color:{palette['hint']};font-size:{settings.font_size}px}}",
            f"QLabel#sectionTitle{{font-size:{settings.font_size + 6}px;font-weight:700;"
            f"color:{palette['text']}}}",
            f"QLabel#muted{{color:{palette['hint']};font-size:{settings.font_size}px}}",
            f"QLabel#warning{{color:{palette['warning']};font-size:{settings.font_size}px}}",
            f"QLabel#status{{color:{palette['hint']};padding:2px 0;"
            f"font-size:{settings.font_size}px}}",
            f"QFrame#resultCard{{background:{palette['surface']};border:1px solid {palette['border']};"
            f"border-radius:{radius}px}}",
            f"QLabel#fieldLabel{{color:{palette['text']}}}",
            f"QLabel#versionBadge{{background:{palette['accent']};color:{palette['accent_text']};"
            f"border-radius:{radius}px;padding:3px {pad * 2}px;font-weight:700;"
            f"font-size:{settings.font_size + 1}px}}",
            f"QLabel#aboutBody{{color:{palette['text']};font-size:{settings.font_size + 1}px;"
            f"line-height:1.5}}",
            f"QLabel#featureName{{color:{palette['accent']};font-weight:600;"
            f"font-size:{settings.font_size + 1}px}}",
            f"QLabel#aboutLink{{color:{palette['accent']};font-size:{settings.font_size + 1}px}}",
            f"QLabel#aboutLogo{{background:transparent}}",
            f"QScrollArea{{background:transparent;border:0}}",
            f"QScrollArea>QWidget>QWidget{{background:transparent}}",
            f"QSplitter::handle{{background:{palette['border']};height:6px}}",
            f"QSplitter::handle:hover{{background:{palette['accent']}}}",
            f"QTableWidget{{background:{palette['surface']};"
            f"alternate-background-color:{palette['background']};gridline-color:{palette['border']}}}",
            f"QHeaderView::section{{background:{palette['surface']};color:{palette['text']};"
            f"padding:{pad}px;border:0;border-right:1px solid {palette['border']}}}",
            f"QHeaderView::section:hover{{background:{palette['border']}}}",
            # Scrollbars: solid, flat and high-contrast. A styled ::handle over a
            # transparent groove produces a noisy dithered look on some drivers,
            # so both groove and handle get opaque colors and no rounding.
            f"QScrollBar:vertical{{background:{palette['background']};width:12px;"
            f"margin:0;border:0}}",
            f"QScrollBar::handle:vertical{{background:{palette['muted']};min-height:36px;"
            f"border-radius:5px;margin:2px}}",
            f"QScrollBar::handle:vertical:hover{{background:{palette['accent']}}}",
            f"QScrollBar:horizontal{{background:{palette['background']};height:12px;"
            f"margin:0;border:0}}",
            f"QScrollBar::handle:horizontal{{background:{palette['muted']};min-width:36px;"
            f"border-radius:5px;margin:2px}}",
            f"QScrollBar::handle:horizontal:hover{{background:{palette['accent']}}}",
            f"QScrollBar::add-line,QScrollBar::sub-line{{width:0;height:0;"
            f"background:transparent;border:0}}",
            f"QScrollBar::add-page,QScrollBar::sub-page{{background:transparent}}",
            f"QToolTip{{background:{palette['surface']};color:{palette['text']};"
            f"border:1px solid {palette['accent']}}}",
            f"* {{ font-family:'{family}'; }}",
        )
    )


def result_card_css(palette: dict[str, str]) -> str:
    """Shared card stylesheet derived from a :func:`readable_palette`.

    Only the CSS subset Qt actually honors is emitted here; layout that Qt
    ignores (flexbox, gap) is deliberately avoided.
    """
    return (
        f".result-card{{background:{palette['surface']};border:1px solid {palette['border']};"
        f"border-radius:10px;padding:10px}}"
        f".result-summary{{margin-bottom:8px}}"
        f".metrics{{margin-top:8px}}"
        f".metric{{padding:4px 9px;border-radius:999px;font-size:9pt;font-weight:600;"
        f"background:{palette['surface']}}}"
        f".metric-latency{{color:{palette['warning']}}}"
        f".metric-input{{color:{palette['info']}}}"
        f".metric-output{{color:{palette['output']}}}"
        f".metric-status{{color:{palette['success']}}}"
        f".metric-model{{color:{palette['accent']}}}"
        f".metric-endpoint{{color:{palette['muted']}}}"
        f".metric-proxy{{color:{palette['muted']}}}"
        f".message-preview{{color:{palette['muted']};font-size:9pt}}"
        f".response{{background:{palette['background']};border:1px solid {palette['border']};"
        f"padding:10px;border-radius:8px}}"
        f".error{{color:{palette['danger']}}}.warning{{color:{palette['warning']}}}"
        f".explanation{{color:{palette['muted']}}}"
        f".provider-error{{white-space:pre-wrap;color:{palette['danger']}}}"
    )


def render_results(request: TestRequest, results: Iterable[Result], settings: Any | None = None) -> str:
    """Render the shared result model as safe HTML for the GUI results pane.

    ``settings`` is optional so the pure-function tests keep working; the GUI
    always passes the live :class:`UiSettings` so results honor the user's
    chosen font size, background and accent.
    """
    items = list(results)
    messages = [item.strip() for item in request.message.split(",") if item.strip()]
    summary = aggregate_results(items)
    palette = readable_palette(
        getattr(settings, "background", "#0b1220") or "#0b1220",
        getattr(settings, "accent", "#2563eb") or "#2563eb",
    )
    model_cards = []
    for model, model_results in _grouped(items).items():
        model_cards.append(
            f'<section class="model-group"><h2>{html.escape(model)}</h2>'
            + "".join(
                result_html(
                    result,
                    messages[result.message_index]
                    if result.message_index < len(messages)
                    else request.message,
                )
                for result in model_results
            )
            + "</section>"
        )
    summary_chips = _metric_chips(
        [
            (
                "metric-latency",
                f"{summary['total_calls']} calls · {summary['failed']} failed · "
                f"latency {summary['latency_ms']} ms",
            ),
            ("metric-input", f"input {token_text(summary['total_input_tokens'])}"),
            ("metric-output", f"output {token_text(summary['total_output_tokens'])}"),
        ]
    )
    return (
        "<style>"
        + response_css(settings)
        + result_card_css(palette)
        + f".results{{color:{palette['text']}}}"
        f".model-group{{margin:18px 0}}"
        f".result-head{{display:flex;justify-content:space-between}}"
        f".summary{{color:{palette['muted']};margin-bottom:10px}}"
        "</style>"
        f'<div class="results"><div class="summary">{summary_chips}</div>'
        + "".join(model_cards)
        + "</div>"
    )


def result_card_html(record: Any) -> str:
    """Render one stored history row as a collapsible card for the Results pane.

    The collapsed header shows Base URL / Models / Proxy. Expanding reveals
    colorized latency + token metrics and the full response text. Returns safe
    HTML; callers wrap it in the click-to-expand container widget.
    """
    request = record.request
    result = record.result
    status = "error" if result.error is not None else "ok"
    model_label = html.escape(request.model)
    endpoint = html.escape(request.base_url)
    proxy = html.escape(request.proxy or "none")
    latency = f"{result.latency_ms} ms"
    input_tokens = token_text(result.input_tokens if result.usage_reported else None)
    output_tokens = token_text(result.output_tokens if result.usage_reported else None)
    direction, align, style = _direction_attrs(result.response_text)
    detail = [
        f'<div class="metrics">'
        + _metric_chips(
            [
                ("metric-latency", f"Latency: {latency}"),
                ("metric-input", f"Input tokens: {input_tokens}"),
                ("metric-output", f"Output tokens: {output_tokens}"),
                ("metric-status", f"Status: {status}"),
            ]
        )
        + "</div>",
        f'<pre class="response" dir="{direction}" align="{align}" '
        f'style="{style}">{html.escape(result.response_text)}</pre>',
    ]
    if result.error is not None:
        detail.append(
            f'<div class="error">Error ({html.escape(result.error_kind or "unknown")}): '
            f'{html.escape(result.error)}</div>'
        )
    if result.warning:
        detail.append(f'<div class="warning">Warning: {html.escape(result.warning)}</div>')
    return (
        f'<div class="result-card {status}">'
        f'<div class="result-summary">'
        + _metric_chips(
            [
                ("metric-model", f"Model: {model_label}"),
                ("metric-endpoint", f"Base URL: {endpoint}"),
                ("metric-proxy", f"Proxy: {proxy}"),
            ]
        )
        + "</div>"
        f'<div class="result-detail">{"".join(detail)}</div>'
        f"</div>"
    )


def _grouped(results: Iterable[Result]) -> dict[str, list[Result]]:
    grouped: dict[str, list[Result]] = defaultdict(list)
    for result in results:
        grouped[result.model].append(result)
    return grouped


def _create_window_class(*, history_path="ai-tester.db"):
    try:
        from PySide6 import QtCore, QtGui
        from PySide6.QtCore import QThread, Signal
        from PySide6.QtWidgets import (
            QApplication,
            QCheckBox,
            QColorDialog,
            QComboBox,
            QDialog,
            QDialogButtonBox,
            QFormLayout,
            QFontDialog,
            QFrame,
            QGridLayout,
            QGroupBox,
            QHBoxLayout,
            QHeaderView,
            QLabel,
            QLineEdit,
            QListWidget,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QRadioButton,
            QScrollArea,
            QSizePolicy,
            QSlider,
            QSplitter,
            QStackedWidget,
            QTabBar,
            QTabWidget,
            QSpinBox,
            QTableWidget,
            QTableWidgetItem,
            QTextBrowser,
            QTextEdit,
            QToolButton,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is required for the GUI. Install the GUI dependency with "
            "`uv pip install PySide6` in the project virtual environment."
        ) from exc

    class RunWorker(QThread):
        completed = Signal(object)
        failed = Signal(str)
        stopped = Signal()

        def __init__(self, request: TestRequest, parent=None):
            super().__init__(parent)
            self.request = request
            self._stop = threading.Event()

        def stop(self) -> None:
            self._stop.set()

        def run(self) -> None:
            try:
                if self._stop.is_set():
                    self.stopped.emit()
                    return
                results = run_matrix(self.request)
                if self._stop.is_set():
                    self.stopped.emit()
                else:
                    self.completed.emit(results)
            except Exception as exc:
                self.failed.emit(str(exc))

    class MainWindow(QMainWindow):
        PAGE_MAIN = 0
        PAGE_HISTORY = 1
        PAGE_RESULTS = 2
        PAGE_CUSTOMIZATION = 3
        PAGE_ABOUT = 4

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("AI Tester")
            self.resize(1280, 1000)
            self.setMinimumSize(980, 680)
            self.worker: RunWorker | None = None
            self.history_store = HistoryStore(history_path)
            self.settings_file = settings_path(history_path)
            self.settings = load_settings(self.settings_file)
            # Keep the last completed run so a theme change can re-render it.
            self._last_request: TestRequest | None = None
            self._last_results: list[Result] = []
            self._build_ui()
            self._apply_theme()

        def _build_ui(self) -> None:
            self.stack = QStackedWidget()
            root = QWidget()
            layout = QVBoxLayout(root)
            layout.setContentsMargins(22, 18, 22, 18)
            layout.setSpacing(10)
            self.root_layout = layout

            header = QHBoxLayout()
            title = QLabel("AI Tester")
            title.setObjectName("title")
            subtitle = QLabel("Fast, provider-agnostic endpoint checks")
            subtitle.setObjectName("subtitle")
            title_block = QVBoxLayout()
            title_block.setSpacing(0)
            title_block.addWidget(title)
            title_block.addWidget(subtitle)
            header.addLayout(title_block, 1)
            self.history_open_button = QToolButton()
            self.history_open_button.setText("History")
            self.history_open_button.setCheckable(True)
            self.history_open_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.history_open_button.setArrowType(QtCore.Qt.ArrowType.RightArrow)
            self.history_open_button.setMinimumWidth(130)
            self.history_open_button.setToolTip("Open History")
            header.addWidget(self.history_open_button, 0, QtCore.Qt.AlignmentFlag.AlignTop)
            layout.addLayout(header)

            # Navbar sits directly under the title, above every pane. The bar is
            # transparent so it inherits the window background from
            # Customization. Tabs hug their labels (``setExpanding(False)``) and
            # the group is centered by the two stretches below, which centers
            # each tab's own label too. Expanding tabs would stretch every
            # button to a fixed width and leave the text hugging one edge.
            self.navbar = QTabBar()
            self.navbar.setDrawBase(False)
            self.navbar.setExpanding(False)
            self.navbar.setUsesScrollButtons(False)
            try:
                self.navbar.setShape(QTabBar.Shape.RoundedNorth)
            except (TypeError, ValueError):
                pass
            for label in ("Main", "History", "Results", "Customization", "About"):
                self.navbar.addTab(label)
            self.navbar.setToolTip(
                "Switch between Main, History, Results, Customization and About"
            )
            # Padding gives each label breathing room; the text stays centered
            # because the button is only as wide as the label plus this padding.
            self.navbar.setStyleSheet(
                "QTabBar::tab{padding:7px 18px;margin:0 2px;}"
            )
            navbar_row = QHBoxLayout()
            navbar_row.setContentsMargins(0, 0, 0, 0)
            navbar_row.addStretch(1)
            navbar_row.addWidget(self.navbar, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
            navbar_row.addStretch(1)
            layout.addLayout(navbar_row)

            # The whole Main pane scrolls, so every input stays reachable even on
            # a short window. At the default size the content already fits, so
            # the scrollbar only appears when the user shrinks the window or
            # expands Advanced. The Results view keeps its own inner scroll.
            main_scroll = QScrollArea()
            main_scroll.setWidgetResizable(True)
            main_scroll.setFrameShape(QFrame.Shape.NoFrame)
            main_scroll.setObjectName("mainScrollArea")
            main_scroll.setHorizontalScrollBarPolicy(
                QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
            self.main_scroll = main_scroll

            main_page = QWidget()
            self.main_page = main_page
            self.content = main_page
            main_layout = QVBoxLayout(main_page)
            main_layout.setContentsMargins(0, 0, 0, 0)
            main_layout.setSpacing(10)

            form_group = QGroupBox("Request")
            form = QFormLayout(form_group)
            self.openai_radio = QRadioButton("OpenAI compatible")
            self.anthropic_radio = QRadioButton("Anthropic compatible")
            self.openai_radio.setChecked(True)
            type_row = QHBoxLayout()
            type_row.addWidget(self.openai_radio)
            type_row.addWidget(self.anthropic_radio)
            type_row.addStretch()
            form.addRow("API type", type_row)
            self.base_url = QLineEdit("https://provider.example/v1")
            self.api_key = QLineEdit()
            self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
            self.api_key.setPlaceholderText("API key")
            self.model = QLineEdit()
            self.model.setPlaceholderText("model-a, model-b")
            self.proxy = QLineEdit()
            self.proxy.setPlaceholderText("Optional: http://host:port")
            form.addRow("Base URL", self.base_url)
            form.addRow("API key", self.api_key)
            form.addRow("Models", self.model)
            form.addRow("Proxy", self.proxy)
            # form_group is added to request_pane_layout further below.

            messages_group = QGroupBox("Messages")
            messages_layout = QVBoxLayout(messages_group)
            self.messages: list[QTextEdit] = []
            self._add_message_widget(messages_layout)
            add_message = QPushButton("+ Add message")
            add_message.clicked.connect(lambda: self._add_message_widget(messages_layout))
            messages_layout.addWidget(add_message)
            # messages_group is added to request_pane_layout further below.

            advanced = QToolButton()
            advanced.setText("Advanced")
            advanced.setCheckable(True)
            advanced.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            advanced.setArrowType(QtCore.Qt.ArrowType.RightArrow)
            advanced.setToolTip("Show advanced request parameters")
            self.advanced_toggle = advanced
            advanced_box = QGroupBox("Advanced parameters")
            advanced_box.setVisible(False)
            advanced.toggled.connect(advanced_box.setVisible)
            advanced.toggled.connect(
                lambda checked: advanced.setArrowType(
                    QtCore.Qt.ArrowType.DownArrow if checked else QtCore.Qt.ArrowType.RightArrow
                )
            )
            advanced_form = QFormLayout(advanced_box)
            self.temperature = QLineEdit("0.3")
            self.max_tokens = QSpinBox()
            self.max_tokens.setRange(1, 10_000_000)
            self.max_tokens.setValue(1024)
            self.top_p = QLineEdit()
            self.system_prompt = QLineEdit()
            advanced_form.addRow("Temperature", self.temperature)
            advanced_form.addRow("Max tokens", self.max_tokens)
            advanced_form.addRow("Top-p", self.top_p)
            advanced_form.addRow("System prompt", self.system_prompt)
            # Reasoning effort lives in the main controls row, not under
            # Advanced, because it is a commonly used per-request setting.
            # advanced_box is added to request_pane_layout further below.
            self.advanced_box = advanced_box

            controls = QHBoxLayout()
            controls.setSpacing(8)
            self.stream = QCheckBox("Streaming")
            self.stream.setToolTip("Request a streamed response when supported")
            self.effort = QComboBox()
            self.effort.setToolTip("Reasoning / thinking effort for this request")
            self.effort.addItems(
                ["Unset", "High", "Medium", "Low", "Extra High", "XHigh", "MAX", "Ultra", "Custom"]
            )
            self.custom_effort = QLineEdit()
            self.custom_effort.setPlaceholderText("Custom literal value")
            self.custom_effort.setToolTip("Type any custom reasoning-effort value")
            self.custom_effort.setVisible(False)
            self.custom_effort.setMaximumWidth(160)
            self.effort.currentTextChanged.connect(
                lambda value: self.custom_effort.setVisible(value == "Custom")
            )
            self.run_button = QPushButton("Run test")
            self.run_button.setObjectName("runButton")
            self.stop_button = QPushButton("Stop")
            self.stop_button.setEnabled(False)
            controls.addWidget(self.stream)
            controls.addSpacing(6)
            effort_label = QLabel("Reasoning effort")
            effort_label.setObjectName("fieldLabel")
            controls.addWidget(effort_label)
            controls.addWidget(self.effort)
            controls.addWidget(self.custom_effort)
            controls.addStretch()
            controls.addWidget(self.stop_button)
            controls.addWidget(self.run_button)
            # controls layout is added to request_pane_layout further below.
            self.status = QLabel("Ready")
            self.status.setObjectName("status")
            self.status.setWordWrap(True)
            # status is added to request_pane_layout further below.

            # Top pane holds the request controls; the user drags the splitter
            # handle to give the Results pane more or less room. Each widget is
            # added to exactly one layout: the request pane owns the controls.
            request_pane = QWidget()
            request_pane_layout = QVBoxLayout(request_pane)
            request_pane_layout.setContentsMargins(0, 0, 0, 0)
            request_pane_layout.setSpacing(10)
            request_pane_layout.addWidget(form_group)
            request_pane_layout.addWidget(messages_group)
            request_pane_layout.addWidget(advanced)
            request_pane_layout.addWidget(advanced_box)
            request_pane_layout.addLayout(controls)
            request_pane_layout.addWidget(self.status)
            self.request_pane = request_pane

            # The request pane lives inside the whole-pane scroll area, so it may
            # shrink far below its natural height; the scroll area reveals the
            # overflow. Without this the layout's minimumSizeHint (~547px) would
            # pin the splitter and the user could never grow the Results pane.
            request_pane.setSizePolicy(
                QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored
            )
            request_pane.setMinimumHeight(120)

            results_panel = QWidget()
            results_panel.setObjectName("resultsPanel")
            results_layout = QVBoxLayout(results_panel)
            results_layout.setContentsMargins(0, 0, 0, 0)
            results_layout.setSpacing(6)
            results_header_row = QHBoxLayout()
            results_header = QLabel("Results")
            results_header.setObjectName("sectionTitle")
            results_header_row.addWidget(results_header)
            results_header_row.addStretch()
            self.results_hint = QLabel("Drag the splitter to resize this pane")
            self.results_hint.setObjectName("muted")
            self.results_hint.setToolTip("Drag the handle between the two panes to resize")
            results_header_row.addWidget(self.results_hint)
            results_layout.addLayout(results_header_row)
            # QTextBrowser renders the response as real vector text with proper
            # font metrics, so long output stays crisp instead of pixelated.
            self.results = QTextBrowser()
            self.results.setReadOnly(True)
            self.results.setOpenExternalLinks(False)
            self.results.setMinimumHeight(180)
            self.results.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            results_layout.addWidget(self.results, 1)
            self.results_panel = results_panel

            results_splitter = QSplitter(QtCore.Qt.Orientation.Vertical)
            results_splitter.addWidget(request_pane)
            results_splitter.addWidget(results_panel)
            results_splitter.setStretchFactor(0, 4)
            results_splitter.setStretchFactor(1, 2)
            # The request pane keeps its natural height so every input field is
            # visible on open; Results starts smaller and grows when dragged.
            results_panel.setMinimumHeight(120)
            results_splitter.setSizes([620, 240])
            self.results_splitter = results_splitter
            main_layout.addWidget(results_splitter, 1)
            # The splitter lives inside the whole-pane scroll area.
            main_scroll.setWidget(main_page)

            history_panel = QWidget()
            history_panel.setObjectName("historyPanel")
            history_layout = QVBoxLayout(history_panel)
            history_layout.setContentsMargins(22, 18, 22, 18)
            history_layout.setSpacing(10)
            history_header_row = QHBoxLayout()
            history_title = QLabel("History")
            history_title.setObjectName("title")
            history_header_row.addWidget(history_title)
            history_header_row.addStretch()
            self.history_close_button = QToolButton()
            self.history_close_button.setText("Back to Main Pane")
            self.history_close_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.history_close_button.setArrowType(QtCore.Qt.ArrowType.LeftArrow)
            self.history_close_button.setMinimumWidth(190)
            self.history_close_button.setToolTip("Return to the main tester")
            self.history_close_button.clicked.connect(self._close_history)
            history_header_row.addWidget(self.history_close_button)
            history_layout.addLayout(history_header_row)
            self.history_content = QWidget()
            self.history_content_layout = QVBoxLayout(self.history_content)
            self.history_content_layout.setContentsMargins(0, 0, 0, 0)
            self.history_content_layout.setSpacing(6)
            self.history_notice = QLabel(
                f"Credential-bearing history file: {self.history_store.path}. "
                "Keep it private; it contains API keys for exact replay."
            )
            self.history_notice.setWordWrap(True)
            self.history_notice.setObjectName("warning")
            self.history_content_layout.addWidget(self.history_notice)
            self.history_table = QTableWidget(0, 8)
            self.history_table.setHorizontalHeaderLabels(
                ["Timestamp", "Endpoint", "Model", "Message", "Latency", "Tokens", "Status", "Actions"]
            )
            self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            self.history_table.horizontalHeader().setStretchLastSection(False)
            self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            self.history_table.setMinimumHeight(220)
            self.history_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            # Keep the Actions column readable and the rest scrollable.
            self.history_table.horizontalHeader().setSectionResizeMode(
                7, QHeaderView.ResizeMode.Fixed
            )
            self.history_table.setColumnWidth(7, 168)
            # Default row height must fit the Replay/Delete buttons. With
            # ResizeToContents the row collapses to text height and the action
            # buttons get clipped, so a fixed minimum section size is applied
            # and the actions column is centered.
            vertical_header = self.history_table.verticalHeader()
            vertical_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            vertical_header.setDefaultSectionSize(44)
            vertical_header.setMinimumSectionSize(44)
            self.history_row_height = 44
            action_header_item = self.history_table.horizontalHeaderItem(7)
            if action_header_item is not None:
                action_header_item.setTextAlignment(
                    QtCore.Qt.AlignmentFlag.AlignCenter
                )
            self.history_content_layout.addWidget(self.history_table)
            history_layout.addWidget(self.history_content, 1)
            self.history_panel = history_panel

            results_page = self._build_results_page()
            self.results_page = results_page
            customization_page = self._build_customization_page()
            self.customization_page = customization_page
            about_page = self._build_about_page()
            self.about_page = about_page

            for page in (
                main_scroll,
                self.history_panel,
                results_page,
                customization_page,
                about_page,
            ):
                self.stack.addWidget(page)
            layout.addWidget(self.stack, 1)
            self.setCentralWidget(root)

            self._refresh_history()
            self.run_button.clicked.connect(self._run)
            self.stop_button.clicked.connect(self._stop)
            self.history_table.cellDoubleClicked.connect(self._replay_selected)
            # The navbar is the single source of truth for the visible pane.
            self.navbar.currentChanged.connect(self._on_nav_changed)
            self.history_open_button.toggled.connect(self._set_history_visible)
            self.stack.setCurrentIndex(self.PAGE_MAIN)
            self.navbar.setCurrentIndex(self.PAGE_MAIN)

        # ------------------------------------------------------------------
        # Results pane: every stored request as a collapsible, colorized card
        # ------------------------------------------------------------------
        def _build_results_page(self) -> QWidget:
            page = QWidget()
            page.setObjectName("resultsPage")
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
            header = QHBoxLayout()
            title = QLabel("Results")
            title.setObjectName("sectionTitle")
            header.addWidget(title)
            header.addStretch()
            self.results_count_label = QLabel("")
            self.results_count_label.setObjectName("muted")
            header.addWidget(self.results_count_label)
            layout.addLayout(header)
            hint = QLabel(
                "Every stored request. Expand a row to see latency, tokens and the full response."
            )
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            layout.addWidget(hint)
            self.results_scroll = QScrollArea()
            self.results_scroll.setWidgetResizable(True)
            self.results_scroll.setObjectName("resultsScroll")
            container = QWidget()
            self.results_cards_layout = QVBoxLayout(container)
            self.results_cards_layout.setContentsMargins(0, 0, 6, 0)
            self.results_cards_layout.setSpacing(8)
            self.results_cards_layout.addStretch(1)
            self.results_scroll.setWidget(container)
            layout.addWidget(self.results_scroll, 1)
            return page

        # ------------------------------------------------------------------
        # About pane: product summary, author, version, repo and logo
        # ------------------------------------------------------------------
        def _logo_path(self) -> Any:
            """Resolve the About logo for both source and frozen runs."""
            from pathlib import Path

            candidate = Path(__file__).resolve().parent.parent / "icon" / ABOUT_LOGO_NAME
            if getattr(sys, "frozen", False):
                candidate = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "icon" / ABOUT_LOGO_NAME
            return candidate

        def _build_about_page(self) -> QWidget:
            page = QWidget()
            page.setObjectName("aboutPage")
            outer = QVBoxLayout(page)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(10)

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setObjectName("aboutScroll")
            container = QWidget()
            layout = QVBoxLayout(container)
            layout.setContentsMargins(12, 12, 12, 12)
            layout.setSpacing(14)

            # Hero: logo on the left, product identity on the right.
            hero = QHBoxLayout()
            hero.setSpacing(20)
            logo_label = QLabel()
            logo_label.setObjectName("aboutLogo")
            logo_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            logo_path = self._logo_path()
            if logo_path.exists():
                pixmap = QtGui.QPixmap(str(logo_path))
                if not pixmap.isNull():
                    # Scale to a sensible display size while keeping aspect.
                    scaled = pixmap.scaled(
                        150,
                        150,
                        QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                        QtCore.Qt.TransformationMode.SmoothTransformation,
                    )
                    logo_label.setPixmap(scaled)
                    logo_label.setToolTip(str(logo_path))
            hero.addWidget(logo_label, 0, QtCore.Qt.AlignmentFlag.AlignTop)

            identity = QVBoxLayout()
            identity.setSpacing(6)
            app_title = QLabel("AI Tester")
            app_title.setObjectName("title")
            version = QLabel(APP_VERSION)
            version.setObjectName("versionBadge")
            version.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            tagline = QLabel("Provider-agnostic AI endpoint testing and replay")
            tagline.setObjectName("muted")
            tagline.setWordWrap(True)
            identity.addWidget(app_title)
            identity.addWidget(version)
            identity.addWidget(tagline)
            identity.addStretch()
            hero.addLayout(identity, 1)
            layout.addLayout(hero)

            summary_title = QLabel("What it does")
            summary_title.setObjectName("sectionTitle")
            layout.addWidget(summary_title)
            summary = QLabel(ABOUT_SUMMARY)
            summary.setObjectName("aboutBody")
            summary.setWordWrap(True)
            summary.setTextInteractionFlags(
                QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
            )
            layout.addWidget(summary)

            features_title = QLabel("Capabilities")
            features_title.setObjectName("sectionTitle")
            layout.addWidget(features_title)
            features = QGridLayout()
            features.setHorizontalSpacing(18)
            features.setVerticalSpacing(8)
            for index, (name, description) in enumerate(ABOUT_FEATURES):
                column = index % 2
                row = index // 2
                cell = QWidget()
                cell_layout = QVBoxLayout(cell)
                cell_layout.setContentsMargins(0, 0, 0, 0)
                cell_layout.setSpacing(2)
                name_label = QLabel(f"• {name}")
                name_label.setObjectName("featureName")
                description_label = QLabel(description)
                description_label.setObjectName("muted")
                description_label.setWordWrap(True)
                cell_layout.addWidget(name_label)
                cell_layout.addWidget(description_label)
                features.addWidget(cell, row, column)
            layout.addLayout(features)

            author_title = QLabel("Developer")
            author_title.setObjectName("sectionTitle")
            layout.addWidget(author_title)
            author = QLabel(f"{AUTHOR_NAME} — {AUTHOR_ROLE}")
            author.setObjectName("aboutBody")
            author.setWordWrap(True)
            layout.addWidget(author)

            repo_title = QLabel("Source code")
            repo_title.setObjectName("sectionTitle")
            layout.addWidget(repo_title)
            repo_row = QHBoxLayout()
            repo_link = QLabel(f'<a href="{REPO_URL}" style="color:{self.settings.accent};">{REPO_URL}</a>')
            repo_link.setObjectName("aboutLink")
            repo_link.setOpenExternalLinks(True)
            repo_link.setTextInteractionFlags(
                QtCore.Qt.TextInteractionFlag.TextBrowserInteraction
            )
            repo_row.addWidget(repo_link)
            repo_row.addStretch()
            copy_button = QPushButton("Copy repo URL")
            copy_button.setToolTip("Copy the repository address to the clipboard")
            copy_button.clicked.connect(
                lambda: QApplication.clipboard().setText(REPO_URL)
            )
            repo_row.addWidget(copy_button)
            layout.addLayout(repo_row)

            security_note = QLabel(
                "Security note: the history database stores API keys so that replay is exact. "
                "Keep that file private."
            )
            security_note.setObjectName("warning")
            security_note.setWordWrap(True)
            layout.addWidget(security_note)
            layout.addStretch(1)

            scroll.setWidget(container)
            outer.addWidget(scroll, 1)
            return page

        def _refresh_results_pane(self) -> None:
            """Rebuild the collapsible cards from the persisted history."""
            while self.results_cards_layout.count() > 1:
                item = self.results_cards_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
            rows = self.history_store.rows()
            self.results_count_label.setText(f"{len(rows)} stored result(s)")
            for record in rows:
                self.results_cards_layout.insertWidget(
                    self.results_cards_layout.count() - 1,
                    self._build_result_card(record),
                )

        def _build_result_card(self, record) -> QWidget:
            """One collapsible card: header always visible, detail on expand."""
            result = record.result
            status = "error" if result.error is not None else "ok"
            card = QFrame()
            card.setObjectName("resultCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            card_layout.setSpacing(6)

            toggle = QToolButton()
            toggle.setCheckable(True)
            toggle.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            toggle.setArrowType(QtCore.Qt.ArrowType.RightArrow)
            toggle.setText(
                f"{record.request.model}  ·  {record.request.base_url}  ·  "
                f"proxy: {record.request.proxy or 'none'}  [{status}]"
            )
            toggle.setToolTip("Show latency, tokens and the full response")
            toggle.setStyleSheet("QToolButton{border:0;text-align:left;font-weight:600}")
            card_layout.addWidget(toggle)

            detail = QTextBrowser()
            detail.setOpenExternalLinks(False)
            detail.setReadOnly(True)
            detail.setVisible(False)
            detail.setMinimumHeight(120)
            detail.setHtml(self._card_document(record))
            card_layout.addWidget(detail)

            # Every stored request can be replayed from the Results pane too.
            actions = QHBoxLayout()
            actions.setContentsMargins(0, 4, 0, 0)
            actions.addStretch()
            replay = QPushButton("Replay request")
            replay.setToolTip("Re-send this exact stored request")
            replay.clicked.connect(
                lambda _checked=False, rid=record.id: self._start_replay(rid)
            )
            actions.addWidget(replay)
            card_layout.addLayout(actions)

            def toggle_detail(checked: bool) -> None:
                detail.setVisible(checked)
                toggle.setArrowType(
                    QtCore.Qt.ArrowType.DownArrow
                    if checked
                    else QtCore.Qt.ArrowType.RightArrow
                )

            toggle.toggled.connect(toggle_detail)
            return card

        def _card_document(self, record) -> str:
            palette = readable_palette(
                self.settings.background, self.settings.accent, self.settings.text_color
            )
            return (
                "<style>"
                + response_css(self.settings)
                + result_card_css(palette)
                + "</style>"
                + result_card_html(record)
            )

        # ------------------------------------------------------------------
        # Navigation
        # ------------------------------------------------------------------
        def _on_nav_changed(self, index: int) -> None:
            if index == self.PAGE_HISTORY:
                self._refresh_history()
            elif index == self.PAGE_RESULTS:
                self._refresh_results_pane()
            self.stack.setCurrentIndex(index)
            # Keep the legacy header button in sync without re-entering here.
            expected = index == self.PAGE_HISTORY
            if self.history_open_button.isChecked() != expected:
                self.history_open_button.blockSignals(True)
                self.history_open_button.setChecked(expected)
                self.history_open_button.blockSignals(False)

        def _goto(self, page: int) -> None:
            """Navigate via the navbar so both widgets stay consistent."""
            if self.navbar.currentIndex() != page:
                self.navbar.setCurrentIndex(page)
            else:
                self._on_nav_changed(page)

        def _open_history(self) -> None:
            self._refresh_history()
            self._goto(self.PAGE_HISTORY)

        def _close_history(self) -> None:
            self._goto(self.PAGE_MAIN)

        def _set_history_visible(self, visible: bool) -> None:
            if visible:
                self._open_history()
            else:
                self._close_history()

        def _update_message_direction(self, field) -> None:
            text = field.toPlainText()
            rtl = is_persian(text)
            direction = (
                QtCore.Qt.LayoutDirection.RightToLeft
                if rtl
                else QtCore.Qt.LayoutDirection.LeftToRight
            )
            alignment = (
                (QtCore.Qt.AlignmentFlag.AlignRight if rtl else QtCore.Qt.AlignmentFlag.AlignLeft)
                | QtCore.Qt.AlignmentFlag.AlignTop
            )
            # Changing layout direction/alignment emits textChanged again in Qt.
            # Block signals while applying the direction to prevent recursive signal storms.
            previous = field.blockSignals(True)
            try:
                if field.layoutDirection() != direction:
                    field.setLayoutDirection(direction)
                if field.alignment() != alignment:
                    field.setAlignment(alignment)
            finally:
                field.blockSignals(previous)

        def _refresh_history(self) -> None:
            rows = history_rows(self.history_store.rows())
            self.history_table.setRowCount(len(rows))
            for row_index, (row_id, timestamp, model, endpoint, message, latency, tokens, status) in enumerate(rows):
                values = [timestamp, endpoint, model, message, latency, tokens, status]
                for column, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if column == 0:
                        item.setData(QtCore.Qt.ItemDataRole.UserRole, row_id)
                    self.history_table.setItem(row_index, column, item)
                action_widget = QWidget()
                action_layout = QHBoxLayout(action_widget)
                action_layout.setContentsMargins(4, 4, 4, 4)
                action_layout.setSpacing(6)
                replay = QPushButton("Replay")
                replay.setMinimumWidth(72)
                replay.setToolTip("Re-send this exact request")
                replay.clicked.connect(lambda _checked=False, rid=row_id: self._start_replay(rid))
                delete = QPushButton("Delete")
                delete.setMinimumWidth(72)
                delete.setToolTip("Delete this history row")
                delete.clicked.connect(lambda _checked=False, rid=row_id: self._delete_history_row(rid))
                action_layout.addWidget(replay)
                action_layout.addWidget(delete)
                self.history_table.setCellWidget(row_index, 7, action_widget)
                # Fixed rows would otherwise clip the action buttons.
                self.history_table.setRowHeight(row_index, self.history_row_height)

        def _replay_selected(self, row: int, _column: int) -> None:
            item = self.history_table.item(row, 0)
            if item is not None:
                self._start_replay(int(item.data(QtCore.Qt.ItemDataRole.UserRole) or 0))

        def _delete_history_row(self, row_id: int) -> None:
            if self.history_store.delete(row_id):
                self._refresh_history()
                self._refresh_results_pane()
                self.status.setText(f"Deleted history row {row_id}")

        def _start_replay(self, row_id: int, run_callback=None) -> None:
            request = self.history_store.replay_request(row_id)
            if request is None:
                self.status.setText("History row not found")
                return
            # Replay always returns the user to the Main pane first.
            self._close_history()
            if run_callback is not None:
                run_callback(request)
                return
            if self.worker is not None:
                self.status.setText("A run is already in progress")
                return
            self.worker = RunWorker(request, self)
            self.worker.completed.connect(self._complete)
            self.worker.failed.connect(self._failed)
            self.worker.stopped.connect(self._stopped)
            self.run_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.status.setText(f"Replaying history row {row_id}…")
            self.worker.start()

        def _add_message_widget(self, layout) -> None:
            field = QTextEdit()
            field.setPlaceholderText("Enter a message…")
            # Trimmed so the whole request form fits the default viewport
            # without scrolling; the user can still enlarge or add messages.
            field.setMinimumHeight(72)
            field.setMaximumHeight(190)
            field.setLayoutDirection(QtCore.Qt.LayoutDirection.LeftToRight)
            field.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop)
            field.textChanged.connect(lambda: self._update_message_direction(field))
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(field, 1)
            remove = QPushButton("Remove")
            remove.setEnabled(len(self.messages) > 0)
            remove.clicked.connect(lambda: self._remove_message(field, row, remove, layout))
            row_layout.addWidget(remove)
            self.messages.append(field)
            layout.insertWidget(layout.count() - 1, row)

        def _remove_message(self, field, row, button, layout) -> None:
            if field not in self.messages:
                return
            self.messages.remove(field)
            row.setParent(None)
            row.deleteLater()
            for index, item in enumerate(self.messages):
                item.parentWidget().findChildren(QPushButton)[-1].setEnabled(index > 0 or len(self.messages) > 1)

        def _request(self) -> TestRequest:
            messages = [field.toPlainText().strip() for field in self.messages if field.toPlainText().strip()]
            effort = None if self.effort.currentText() in {"Unset", "Custom"} else self.effort.currentText()
            if self.effort.currentText() == "Custom":
                effort = self.custom_effort.text().strip() or None
            top_p = float(self.top_p.text()) if self.top_p.text().strip() else None
            return TestRequest(
                compatibility="anthropic" if self.anthropic_radio.isChecked() else "openai",
                base_url=self.base_url.text().strip(),
                api_key=self.api_key.text(),
                model=self.model.text().strip(),
                message=",".join(messages),
                stream=self.stream.isChecked(),
                temperature=float(self.temperature.text()),
                max_tokens=self.max_tokens.value(),
                top_p=top_p,
                system_prompt=self.system_prompt.text().strip() or None,
                reasoning_effort=effort,
                proxy=self.proxy.text().strip() or None,
            )

        def _run(self) -> None:
            if self.worker is not None:
                return
            try:
                request = self._request()
            except Exception as exc:
                self.status.setText(f"Input error: {exc}")
                return
            self.worker = RunWorker(request, self)
            self.worker.completed.connect(self._complete)
            self.worker.failed.connect(self._failed)
            self.worker.stopped.connect(self._stopped)
            self.run_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.status.setText("Running in background…")
            self.worker.start()

        def _stop(self) -> None:
            if self.worker is not None:
                self.worker.stop()
                self.status.setText("Stopping…")

        def _complete(self, results: list[Result]) -> None:
            # Prefer the live worker's request; fall back to the tracked one so
            # a completed run is still persisted if the worker was cleared.
            request = None
            if self.worker is not None:
                request = self.worker.request
            if request is None:
                request = self._last_request
            save_warning = ""
            if request is not None:
                try:
                    self.history_store.save_run(request, results)
                except (sqlite3.Error, OSError) as exc:
                    # Results are already computed; a storage problem must not
                    # discard them or crash the window.
                    save_warning = f"History could not be saved: {exc}"
                self._refresh_history()
            self._last_request = request
            self._last_results = list(results)
            self.results.setHtml(
                render_results(request, results, self.settings) if request else ""
            )
            self._refresh_results_pane()
            # The storage warning must survive the summary line.
            self.status.setText(
                f"{save_warning} — Finished: {len(results)} result(s)"
                if save_warning
                else f"Finished: {len(results)} result(s)"
            )
            self._reset_worker()

        def _failed(self, message: str) -> None:
            self.status.setText(f"Run failed: {message}")
            self._reset_worker()

        def _stopped(self) -> None:
            self.status.setText("Stopped")
            self._reset_worker()

        def _reset_worker(self) -> None:
            self.run_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            if self.worker is not None:
                self.worker.deleteLater()
            self.worker = None

        # ------------------------------------------------------------------
        # Customization pane + theming
        # ------------------------------------------------------------------
        def _build_customization_page(self) -> QWidget:
            page = QWidget()
            page.setObjectName("customizationPage")
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(10)
            title = QLabel("Customization")
            title.setObjectName("sectionTitle")
            layout.addWidget(title)
            hint = QLabel(
                "Changes apply immediately and are saved next to the history database."
            )
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            layout.addWidget(hint)

            form_group = QGroupBox("Appearance")
            form = QFormLayout(form_group)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

            self.theme_combo = QComboBox()
            self.theme_combo.addItems(theme_choices())
            self.theme_combo.setToolTip("Apply a complete, pre-matched color theme")
            self.theme_combo.currentTextChanged.connect(self._on_theme_selected)
            form.addRow("Theme preset", self.theme_combo)

            self.font_combo = QComboBox()
            self.font_combo.setEditable(False)
            self.font_combo.addItems(font_choices())
            self.font_combo.setToolTip("Pick a standard font, or choose one from your system")
            self.font_combo.currentTextChanged.connect(self._on_font_selected)
            form.addRow("Font", self.font_combo)

            self.font_size_spin = QSpinBox()
            self.font_size_spin.setRange(MIN_FONT_SIZE, MAX_FONT_SIZE)
            self.font_size_spin.setSuffix(" pt")
            self.font_size_spin.setToolTip("Base interface font size")
            self.font_size_spin.valueChanged.connect(self._on_settings_changed)
            form.addRow("Font size", self.font_size_spin)

            self.results_font_size_spin = QSpinBox()
            self.results_font_size_spin.setRange(MIN_FONT_SIZE, MAX_FONT_SIZE)
            self.results_font_size_spin.setSuffix(" pt")
            self.results_font_size_spin.setToolTip("Font size used for response text")
            self.results_font_size_spin.valueChanged.connect(self._on_settings_changed)
            form.addRow("Results font size", self.results_font_size_spin)

            self.element_scale_slider = QSlider(QtCore.Qt.Orientation.Horizontal)
            self.element_scale_slider.setRange(MIN_ELEMENT_SCALE, MAX_ELEMENT_SCALE)
            self.element_scale_slider.setToolTip("Scale the size of UI elements")
            self.element_scale_slider.valueChanged.connect(self._on_settings_changed)
            self.element_scale_spin = QSpinBox()
            self.element_scale_spin.setRange(MIN_ELEMENT_SCALE, MAX_ELEMENT_SCALE)
            self.element_scale_spin.setSuffix(" %")
            self.element_scale_spin.setToolTip("Scale the size of UI elements")
            self.element_scale_spin.valueChanged.connect(self._on_element_scale_spin)
            scale_row = QWidget()
            scale_layout = QHBoxLayout(scale_row)
            scale_layout.setContentsMargins(0, 0, 0, 0)
            scale_layout.addWidget(self.element_scale_slider, 1)
            scale_layout.addWidget(self.element_scale_spin)
            form.addRow("Element size", scale_row)

            self.background_combo = QComboBox()
            self.background_combo.addItems(background_choices())
            self.background_combo.setToolTip("Window background color")
            self.background_combo.currentTextChanged.connect(self._on_background_selected)
            form.addRow("Background", self.background_combo)

            self.accent_combo = QComboBox()
            self.accent_combo.addItems(accent_choices())
            self.accent_combo.setToolTip("Accent color for buttons and highlights")
            self.accent_combo.currentTextChanged.connect(self._on_accent_selected)
            form.addRow("Accent", self.accent_combo)

            text_choices_list = [CUSTOM_COLOR_LABEL, *text_choices()]
            self.text_color_combo = QComboBox()
            self.text_color_combo.addItems(text_choices_list)
            self.text_color_combo.setToolTip(
                "Interface text color. 'Auto (contrast)' derives a readable color "
                "from the background."
            )
            self.text_color_combo.currentTextChanged.connect(self._on_text_color_selected)
            form.addRow("Text color", self.text_color_combo)

            self.corner_radius_spin = QSpinBox()
            self.corner_radius_spin.setRange(MIN_CORNER_RADIUS, MAX_CORNER_RADIUS)
            self.corner_radius_spin.setSuffix(" px")
            self.corner_radius_spin.setToolTip("Corner rounding; 0 gives square corners")
            self.corner_radius_spin.valueChanged.connect(self._on_simple_setting_changed)
            form.addRow("Corner radius", self.corner_radius_spin)

            self.line_height_spin = QSpinBox()
            self.line_height_spin.setRange(MIN_LINE_HEIGHT, MAX_LINE_HEIGHT)
            self.line_height_spin.setSuffix(" %")
            self.line_height_spin.setToolTip(
                "Response line spacing; 100% is normal, higher is more airy"
            )
            self.line_height_spin.valueChanged.connect(self._on_simple_setting_changed)
            form.addRow("Line spacing", self.line_height_spin)
            layout.addWidget(form_group)

            self.preview = QTextBrowser()
            self.preview.setOpenExternalLinks(False)
            self.preview.setMinimumHeight(140)
            self.preview.setToolTip("Live preview of your typography and colors")
            layout.addWidget(self.preview, 1)

            buttons = QHBoxLayout()
            reset = QPushButton("Reset to defaults")
            reset.setToolTip("Restore the default theme")
            reset.clicked.connect(self._reset_theme)
            buttons.addWidget(reset)
            buttons.addStretch()
            layout.addLayout(buttons)
            return page

        def _sync_settings_controls(self) -> None:
            """Push ``self.settings`` into the widgets without re-firing signals."""
            settings = self.settings
            for combo, value in (
                (self.font_combo, settings.font_family),
                (self.background_combo, self._color_label(BACKGROUND_PRESETS, settings.background)),
                (self.accent_combo, self._color_label(ACCENT_PRESETS, settings.accent)),
            ):
                combo.blockSignals(True)
                index = combo.findText(value)
                combo.setCurrentIndex(index if index >= 0 else combo.count() - 1)
                combo.blockSignals(False)
            # Text color: "" means auto-contrast.
            self.text_color_combo.blockSignals(True)
            text_label = self._color_label(TEXT_PRESETS, settings.text_color) if settings.text_color else "Auto (contrast)"
            text_index = self.text_color_combo.findText(text_label)
            self.text_color_combo.setCurrentIndex(
                text_index if text_index >= 0 else 0
            )
            self.text_color_combo.blockSignals(False)
            # Theme preset is a shortcut, so it never needs to match settings.
            self.theme_combo.blockSignals(True)
            theme_index = self.theme_combo.findText(self._theme_label(settings))
            self.theme_combo.setCurrentIndex(0 if theme_index < 0 else theme_index)
            self.theme_combo.blockSignals(False)
            for spin, value in (
                (self.font_size_spin, settings.font_size),
                (self.results_font_size_spin, settings.results_font_size),
                (self.element_scale_spin, settings.element_scale),
                (self.corner_radius_spin, settings.corner_radius),
                (self.line_height_spin, settings.line_height),
            ):
                spin.blockSignals(True)
                spin.setValue(int(value))
                spin.blockSignals(False)
            self.element_scale_slider.blockSignals(True)
            self.element_scale_slider.setValue(int(settings.element_scale))
            self.element_scale_slider.blockSignals(False)

        @staticmethod
        def _color_label(presets: dict[str, str], value: str) -> str:
            for name, color in presets.items():
                if color.lower() == value.lower():
                    return name
            return value

        @staticmethod
        def _theme_label(settings) -> str:
            """Name the theme preset matching the current colors, if any."""
            for name, preset in THEME_PRESETS.items():
                if (
                    preset["background"].lower() == settings.background.lower()
                    and preset["accent"].lower() == settings.accent.lower()
                ):
                    return name
            return CUSTOM_PRESET_LABEL

        def _on_theme_selected(self, label: str) -> None:
            """Apply a complete preset so background and accent stay matched."""
            preset = THEME_PRESETS.get(label)
            if preset is None:
                # "Custom…" simply leaves the individual controls in charge.
                return
            self.settings = self._replace(
                background=preset["background"],
                accent=preset["accent"],
                # Reset the override so auto-contrast follows the new background.
                text_color="",
            )
            self._apply_theme()

        def _on_text_color_selected(self, label: str) -> None:
            if label == CUSTOM_COLOR_LABEL:
                color = QColorDialog.getColor(
                    QtGui.QColor(self.settings.text_color or "#f8fafc"),
                    self,
                    "Choose text color",
                )
                if color.isValid():
                    self._set_color("text_color", color.name())
                else:
                    self._sync_settings_controls()
                return
            if label in TEXT_PRESETS:
                self._set_color("text_color", TEXT_PRESETS[label])

        def _on_simple_setting_changed(self, *_args) -> None:
            """Apply the corner-radius and line-height spinners together."""
            self.settings = self._replace(
                corner_radius=self.corner_radius_spin.value(),
                line_height=self.line_height_spin.value(),
            )
            self._apply_theme()

        def _on_font_selected(self, label: str) -> None:
            if label == CUSTOM_FONT_LABEL:
                font, ok = QFontDialog.getFont(self)
                if ok and font.family():
                    self._set_font(font.family())
                else:
                    self._sync_settings_controls()
                return
            self._set_font(label)

        def _set_font(self, family: str) -> None:
            self.settings = self._replace(font_family=family)
            self._apply_theme()

        def _on_background_selected(self, label: str) -> None:
            if label == CUSTOM_COLOR_LABEL:
                color = QColorDialog.getColor(
                    QtGui.QColor(self.settings.background), self, "Choose background color"
                )
                if color.isValid():
                    self._set_color("background", color.name())
                else:
                    self._sync_settings_controls()
                return
            self._set_color("background", BACKGROUND_PRESETS[label])

        def _on_accent_selected(self, label: str) -> None:
            if label == CUSTOM_COLOR_LABEL:
                color = QColorDialog.getColor(
                    QtGui.QColor(self.settings.accent), self, "Choose accent color"
                )
                if color.isValid():
                    self._set_color("accent", color.name())
                else:
                    self._sync_settings_controls()
                return
            self._set_color("accent", ACCENT_PRESETS[label])

        def _set_color(self, field: str, value: str) -> None:
            self.settings = self._replace(**{field: value})
            self._apply_theme()

        def _on_element_scale_spin(self, value: int) -> None:
            self.element_scale_slider.blockSignals(True)
            self.element_scale_slider.setValue(int(value))
            self.element_scale_slider.blockSignals(False)
            self._on_settings_changed()

        def _on_settings_changed(self, *_args) -> None:
            self.settings = self._replace(
                font_size=self.font_size_spin.value(),
                results_font_size=self.results_font_size_spin.value(),
                element_scale=self.element_scale_slider.value(),
            )
            self._apply_theme()

        def _replace(self, **changes) -> UiSettings:
            from dataclasses import replace as dataclass_replace

            self.settings = dataclass_replace(self.settings, **changes).normalized()
            self.settings = save_settings(self.settings_file, self.settings)
            return self.settings

        def _reset_theme(self) -> None:
            self.settings = save_settings(self.settings_file, UiSettings())
            self._apply_theme()

        def _apply_theme(self) -> None:
            """Rebuild the stylesheet and re-render every result view."""
            settings = self.settings
            self.setFont(QtGui.QFont(settings.font_family, settings.font_size))
            self.setStyleSheet(build_stylesheet(settings))
            self._render_preview()
            self._rerender_results()
            self._sync_settings_controls()

        def _rerender_results(self) -> None:
            """Re-apply the current theme to the Main pane and the Results pane."""
            request = self._last_request
            if request is not None:
                self.results.setHtml(
                    render_results(request, self._last_results or [], self.settings)
                )
            self._refresh_results_pane()

        def _render_preview(self) -> None:
            palette = readable_palette(
                self.settings.background, self.settings.accent, self.settings.text_color
            )
            sample = (
                "The quick brown fox jumps over the lazy dog. 0123456789\n"
                "Persian sample: این یک متن آزمایشی است.\n"
                "Latency 128 ms · input 42 · output 87"
            )
            direction, align, style = _direction_attrs(sample)
            chips = _metric_chips(
                [
                    ("metric-latency", "Latency 128 ms"),
                    ("metric-input", "input 42"),
                    ("metric-output", "output 87"),
                ]
            )
            self.preview.setHtml(
                "<style>"
                + response_css(self.settings)
                + result_card_css(palette)
                + "</style>"
                f'<div class="result-card"><div class="metrics">'
                f"{chips}"
                f'</div><pre class="response" dir="{direction}" align="{align}" '
                f'style="{style}">'
                f"{html.escape(sample)}</pre></div>"
            )

        def closeEvent(self, event) -> None:
            if self.worker is not None:
                self.worker.stop()
                self.worker.wait(1500)
            super().closeEvent(event)

    return MainWindow


def main() -> int:
    """Launch the desktop GUI without touching Windows-only APIs."""
    try:
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is required for the GUI. Install the GUI dependency with "
            "`uv pip install PySide6` in the project virtual environment."
        ) from exc
    app = QApplication.instance() or QApplication([])
    if not isinstance(app, QApplication):
        raise RuntimeError("AI Tester requires a QApplication GUI instance")
    from pathlib import Path
    icon_path = Path(__file__).resolve().parent.parent / "icon" / "brain.ico"
    if getattr(sys, "frozen", False):
        icon_path = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "icon" / "brain.ico"
    app_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)
    window = _create_window_class()()
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    window.show()
    return int(app.exec())
