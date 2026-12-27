"""Persistent UI customization settings for AI Tester.

This module is deliberately free of Qt imports so the defaults, validation and
round-trip behaviour can be unit-tested on headless CI. The widget layer reads
these values and turns them into a Qt stylesheet.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

# A curated, high-legibility palette. Every entry is a real, widely used UI
# color so the presets look deliberate rather than random.
BACKGROUND_PRESETS: dict[str, str] = {
    "Midnight": "#0b1220",
    "Deep Space": "#0f172a",
    "Graphite": "#1f2937",
    "Charcoal": "#242424",
    "Midnight Blue": "#152238",
    "Forest": "#12211c",
    "Paper": "#f8fafc",
    "Slate Light": "#eef2f7",
    "Sand": "#f5f0e6",
    "White": "#ffffff",
}

ACCENT_PRESETS: dict[str, str] = {
    "Azure": "#2563eb",
    "Sky": "#0ea5e9",
    "Cyan": "#06b6d4",
    "Emerald": "#10b981",
    "Violet": "#8b5cf6",
    "Magenta": "#d946ef",
    "Amber": "#f59e0b",
    "Rose": "#f43f5e",
    "Lime": "#84cc16",
    "Slate": "#64748b",
}

FONT_PRESETS: tuple[str, ...] = (
    "Segoe UI",
    "Calibri",
    "Arial",
    "Tahoma",
    "Verdana",
    "Consolas",
    "Cascadia Mono",
    "Cascadia Code",
    "Courier New",
    "Times New Roman",
    "Georgia",
    "Iosevka",
    "JetBrains Mono",
    "Fira Code",
    "Ubuntu Mono",
    "Noto Sans",
    "DejaVu Sans",
    "Vazirmatn",
    "IRANSans",
    "Segoe UI Variable",
)

CUSTOM_FONT_LABEL = "Custom Fonts…"
CUSTOM_COLOR_LABEL = "Custom…"
MIN_FONT_SIZE = 8
MAX_FONT_SIZE = 32
MIN_ELEMENT_SCALE = 80
MAX_ELEMENT_SCALE = 200
MIN_CORNER_RADIUS = 0
MAX_CORNER_RADIUS = 16
MIN_LINE_HEIGHT = 100
MAX_LINE_HEIGHT = 220

# Curated starting points so a user can get a coherent look in one click.
THEME_PRESETS: dict[str, dict[str, str]] = {
    "Midnight (default)": {"background": "#0b1220", "accent": "#2563eb"},
    "Deep Space": {"background": "#0f172a", "accent": "#0ea5e9"},
    "Graphite": {"background": "#1f2937", "accent": "#10b981"},
    "Forest": {"background": "#12211c", "accent": "#84cc16"},
    "Tokyo Night": {"background": "#1a1b26", "accent": "#7aa2f7"},
    "Dracula": {"background": "#282a36", "accent": "#bd93f9"},
    "Solarized Dark": {"background": "#002b36", "accent": "#2aa198"},
    "Nord": {"background": "#2e3440", "accent": "#88c0d0"},
    "Paper": {"background": "#f8fafc", "accent": "#2563eb"},
    "Solar": {"background": "#fdf6e3", "accent": "#268bd2"},
    "Light Grey": {"background": "#eef2f7", "accent": "#0ea5e9"},
    "Pure White": {"background": "#ffffff", "accent": "#0f766e"},
}

CUSTOM_PRESET_LABEL = "Custom…"
TEXT_PRESETS: dict[str, str] = {
    "Auto (contrast)": "",
    "Snow": "#f8fafc",
    "Ink": "#0f172a",
    "Slate": "#cbd5e1",
    "Warm Grey": "#d6d3d1",
}


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


@dataclass(frozen=True)
class UiSettings:
    """User-visible appearance preferences."""

    font_family: str = "Segoe UI"
    font_size: int = 10
    element_scale: int = 100
    background: str = "#0b1220"
    accent: str = "#2563eb"
    results_font_size: int = 11
    # Optional overrides; empty string means "derive it from the background".
    text_color: str = ""
    # 0 = square corners, up to 16 px rounding.
    corner_radius: int = 8
    # Response line height as a percentage (100 = normal, 220 = very airy).
    line_height: int = 155

    def normalized(self) -> "UiSettings":
        """Clamp every numeric field and validate the color syntax."""
        return replace(
            self,
            font_size=_clamp(int(self.font_size), MIN_FONT_SIZE, MAX_FONT_SIZE),
            results_font_size=_clamp(int(self.results_font_size), MIN_FONT_SIZE, MAX_FONT_SIZE + 8),
            element_scale=_clamp(int(self.element_scale), MIN_ELEMENT_SCALE, MAX_ELEMENT_SCALE),
            background=_normalize_color(self.background, "#0b1220"),
            accent=_normalize_color(self.accent, "#2563eb"),
            font_family=str(self.font_family or "Segoe UI"),
            # An empty override is meaningful: it selects auto-contrast.
            text_color=_normalize_color(self.text_color, "") if self.text_color else "",
            corner_radius=_clamp(
                int(self.corner_radius), MIN_CORNER_RADIUS, MAX_CORNER_RADIUS
            ),
            line_height=_clamp(int(self.line_height), MIN_LINE_HEIGHT, MAX_LINE_HEIGHT),
        )


def _safe_int(value: Any, fallback: int) -> int:
    """Coerce arbitrary JSON input to an int without ever raising.

    A hand-edited or corrupted settings file must never crash GUI startup, so
    every numeric field goes through this guard instead of a bare ``int()``.
    """
    if isinstance(value, bool):
        return fallback
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def _normalize_color(value: Any, fallback: str) -> str:
    """Return a ``#rrggbb`` string, falling back for anything malformed."""
    text = str(value or "").strip()
    if not text.startswith("#") or len(text) not in (4, 7):
        return fallback
    body = text[1:]
    if any(character not in "0123456789abcdefABCDEF" for character in body):
        return fallback
    if len(body) == 3:
        body = "".join(character * 2 for character in body)
    return "#" + body.lower()


def settings_path(history_path: str | Path = "ai-tester.db") -> Path:
    """Store settings next to the history database they belong to."""
    return Path(history_path).with_name("ai-tester-ui.json")


def load_settings(path: str | Path) -> UiSettings:
    """Load settings, tolerating a missing, empty or corrupted file."""
    file_path = Path(path)
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return UiSettings()
    if not isinstance(raw, dict):
        return UiSettings()
    defaults = UiSettings()
    return UiSettings(
        font_family=str(raw.get("font_family", defaults.font_family) or defaults.font_family),
        font_size=_safe_int(raw.get("font_size", defaults.font_size), defaults.font_size),
        element_scale=_safe_int(raw.get("element_scale", defaults.element_scale), defaults.element_scale),
        background=str(raw.get("background", defaults.background)),
        accent=str(raw.get("accent", defaults.accent)),
        results_font_size=_safe_int(
            raw.get("results_font_size", defaults.results_font_size), defaults.results_font_size
        ),
        text_color=str(raw.get("text_color", defaults.text_color) or ""),
        corner_radius=_safe_int(
            raw.get("corner_radius", defaults.corner_radius), defaults.corner_radius
        ),
        line_height=_safe_int(raw.get("line_height", defaults.line_height), defaults.line_height),
    ).normalized()


def save_settings(path: str | Path, settings: UiSettings) -> UiSettings:
    """Persist normalized settings and return exactly what was written."""
    normalized = settings.normalized()
    file_path = Path(path)
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(
            json.dumps(asdict(normalized), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass
    return normalized


def font_choices() -> list[str]:
    """Preset fonts plus the system-picker entry."""
    return [*FONT_PRESETS, CUSTOM_FONT_LABEL]


def background_choices() -> list[str]:
    return [*BACKGROUND_PRESETS, CUSTOM_COLOR_LABEL]


def accent_choices() -> list[str]:
    return [*ACCENT_PRESETS, CUSTOM_COLOR_LABEL]


def theme_choices() -> list[str]:
    """One-click coherent themes plus a custom entry."""
    return [*THEME_PRESETS, CUSTOM_PRESET_LABEL]


def text_choices() -> list[str]:
    return [*TEXT_PRESETS, CUSTOM_COLOR_LABEL]
