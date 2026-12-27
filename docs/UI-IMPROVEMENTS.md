# UI improvement report

## Scope

These changes improve the PySide6 GUI without changing the engine, CLI, provider protocol,
or history schema. The only new persisted artifact is `ai-tester-ui.json` (appearance
preferences), stored next to the history database. It holds no credentials.

## Implemented UX changes

1. **Direction-aware Messages fields**
   - Empty and English message editors start LTR and left-aligned.
   - Persian text automatically changes the editor to RTL and right-aligned.
   - English/code-like content remains LTR through the existing `is_persian()` detector.

2. **Results-first workspace with a real resize handle**
   - Results occupy the expanding area below the request controls and run buttons.
   - The vertical splitter now has **two** children (request pane + Results), so dragging
     the handle genuinely resizes the Results pane. Previously it had a single child and
     could not be resized at all.
   - The request pane is wrapped in a scroll area that only activates when the user shrinks
     it below its natural height, so the default window still fits without scrolling.

3. **Readable, non-pixelated result text**
   - Results render into a `QTextBrowser` instead of a `QTextEdit` HTML blob.
   - Response text uses a real monospace face at a `pt` size (default 11 pt) rather than a
     12 px `system-ui` fallback, so glyphs stay vector-crisp and correctly hinted.
   - Line height is 1.55–1.6 and long text wraps instead of clipping.

4. **RTL responses are actually right-aligned**
   - Qt keeps the `dir` attribute but ignores it for layout; it only honors `align`.
   - Response blocks now emit `dir`, `align`, and an explicit `text-align` style, so Persian
     output is genuinely right-aligned in the GUI. Verified via the rendered document's
     `blockFormat().layoutDirection()`.

5. **Navbar with four panes**
   - A `QTabBar` sits directly under the title: **Main**, **History**, **Results**,
     **Customization**.
   - The legacy header History button is kept as a shortcut and stays in sync with the navbar.

6. **Results pane over the full database**
   - Every stored request appears as a collapsible card.
   - Collapsed: Model, Base URL, Proxy, status.
   - Expanded: colorized Latency, Input tokens, Output tokens, Status, and the full response.
   - The pane is scrollable and refreshes on new runs and deletions.
   - Missing usage renders as `not reported`, never as `0`.

7. **Customization pane**
   - Font family (standard presets plus **Custom Fonts…** via the system font dialog).
   - Base font size and a separate results font size.
   - UI element scale, 80 %–200 %.
   - Background and accent colors from curated palettes plus **Custom…** via a color dialog.
   - Live preview, immediate application, and **Reset to defaults**.
   - Settings persist to `ai-tester-ui.json` and reload on next launch.

8. **Derived, contrast-aware palette**
   - `readable_palette()` derives text, muted text, surfaces, and borders from the chosen
     background using relative luminance, so light themes get dark text and dark themes get
     light text.
   - Surface and border shading moves *away* from the background in the readable direction.
     Lightening only would have made cards invisible on a light theme.
   - Metric colors also switch to darker variants on light backgrounds.

9. **Hardening**
   - Settings loading clamps every numeric field and repairs malformed colors, so a
     hand-edited or corrupted `ai-tester-ui.json` can never crash GUI startup.
   - Font family names are reduced to a safe character set before being embedded in the
     stylesheet, preventing CSS rule injection from a crafted settings file.
   - `_complete()` falls back to the tracked request if the worker was already cleared, so a
     finished run is still persisted.

10. **Colorized metrics**
    - Latency, input tokens, and output tokens remain colorized in per-result, aggregate,
      results-pane, and preview renderings.

## Crash and layout follow-up

The Messages editor no longer enters recursive `textChanged` handling when Qt applies
direction/alignment. The direction helper uses a Unicode-safe character check and blocks
editor signals while changing direction state. Stress tests cover repeated navigation,
theme churn on every pane, expanding then deleting cards, adding and removing 16 message
fields, invalid numeric input, and empty history/results.

## Verification

- `154 passed` for the full source suite (excluding Windows executable smoke tests).
- `tests/test_gui_stress.py` exercises navigation, theming, card lifecycle, and message
  add/remove for crash resistance.
- `tests/test_settings.py` covers defaults, clamping, corruption recovery, and round-trips.
- `tests/test_gui_rendering.py` covers alignment, cards, palette derivation, and stylesheet
  generation.
- Windows executable smoke tests cover CLI routing, JSON, models-only, replay, and bare GUI
  launch against the built binaries.

## Non-goals

- No engine behavior was duplicated into the GUI.
- No provider-specific request format was changed.
- No history row format or credential policy was changed.
