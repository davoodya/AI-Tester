"""Unit tests for the pure UI settings module (no Qt required)."""

import json
from pathlib import Path

from ai_tester.settings import (
    ACCENT_PRESETS,
    BACKGROUND_PRESETS,
    CUSTOM_COLOR_LABEL,
    CUSTOM_FONT_LABEL,
    MAX_FONT_SIZE,
    UiSettings,
    accent_choices,
    background_choices,
    font_choices,
    load_settings,
    save_settings,
    settings_path,
)


def test_settings_path_sits_next_to_the_history_database() -> None:
    assert settings_path("C:/app/ai-tester.db") == Path("C:/app/ai-tester-ui.json")
    assert settings_path("/tmp/x/history.db") == Path("/tmp/x/ai-tester-ui.json")


def test_choices_expose_presets_plus_custom_entries() -> None:
    fonts = font_choices()
    assert fonts[-1] == CUSTOM_FONT_LABEL
    assert "Segoe UI" in fonts and "Consolas" in fonts
    backgrounds = background_choices()
    assert backgrounds[-1] == CUSTOM_COLOR_LABEL
    assert set(BACKGROUND_PRESETS).issubset(backgrounds)
    accents = accent_choices()
    assert accents[-1] == CUSTOM_COLOR_LABEL
    assert set(ACCENT_PRESETS).issubset(accents)
    for value in list(BACKGROUND_PRESETS.values()) + list(ACCENT_PRESETS.values()):
        assert len(value) == 7 and value.startswith("#")


def test_normalized_clamps_numbers_and_repairs_colors() -> None:
    settings = UiSettings(
        font_size=999,
        results_font_size=-4,
        element_scale=5,
        background="not-a-color",
        accent="#ABC",
    ).normalized()

    assert settings.font_size == MAX_FONT_SIZE
    assert settings.results_font_size == 8
    assert settings.element_scale == 80
    assert settings.background == "#0b1220"
    assert settings.accent == "#aabbcc"


def test_round_trip_persists_and_reloads(tmp_path: Path) -> None:
    path = tmp_path / "ai-tester-ui.json"
    wanted = UiSettings(
        font_family="Consolas",
        font_size=13,
        element_scale=125,
        background="#152238",
        accent="#06b6d4",
        results_font_size=15,
    )
    written = save_settings(path, wanted)
    assert written == wanted
    assert json.loads(path.read_text(encoding="utf-8"))["font_family"] == "Consolas"
    assert load_settings(path) == wanted


def test_load_settings_survives_missing_empty_and_corrupt_files(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    assert load_settings(missing) == UiSettings()

    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    assert load_settings(empty) == UiSettings()

    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not json", encoding="utf-8")
    assert load_settings(corrupt) == UiSettings()

    wrong_type = tmp_path / "list.json"
    wrong_type.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_settings(wrong_type) == UiSettings()


def test_load_settings_repairs_hostile_values(tmp_path: Path) -> None:
    path = tmp_path / "hostile.json"
    path.write_text(
        json.dumps(
            {
                "font_family": "",
                "font_size": "not-a-number",
                "background": "#12345",
                "accent": 12345,
            }
        ),
        encoding="utf-8",
    )
    # A non-numeric font_size falls back to the default via the ``or`` branch.
    loaded = load_settings(path)
    assert loaded.font_size == 10
    assert loaded.background == "#0b1220"
    assert loaded.accent == "#2563eb"
