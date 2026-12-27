# AI Tester — Cheatsheet & Maintainer Guide

This document is the practical guide for using, reviewing, building, and packaging AI Tester. It can also serve as the basis for a future GitHub README.

## 1. What the application is

AI Tester is a cross-platform OpenAI-compatible and Anthropic-compatible endpoint tester with:

- a terminal CLI for automation and structured output;
- a PySide6 desktop GUI for interactive use;
- SQLite history with exact replay;
- streaming, advanced parameters, reasoning-effort controls, export, and pre-flight model checks;
- Windows single-file executables and a documented portable-folder fallback.

The GUI and CLI intentionally share the same engine, token accounting, error handling, and history module.

## 2. Project layout

| Path | Purpose |
|---|---|
| `ai_tester/engine.py` | Request construction, provider calls, streaming, retry/error handling, matrix execution, result model. |
| `ai_tester/cli.py` | Argument parsing, CLI presentation, JSON/CSV export, models-only, replay, and CLI entry point. |
| `ai_tester/gui.py` | Pure rendering helpers (readable palette, result/card HTML, stylesheet) plus PySide6 widgets, background worker, navbar panes, results, history, and direction-aware fields. |
| `ai_tester/settings.py` | Pure, Qt-free UI settings: `UiSettings`, validation/clamping, palette presets, and JSON persistence. |
| `ai_tester/history.py` | SQLite schema, 0600 credential-bearing store, history serialization, replay, and deletion. |
| `ai_tester/export.py` | JSON/CSV serializers and export helpers. |
| `ai_tester/__main__.py` | Source-mode dispatch: bare invocation opens GUI; arguments use CLI. |
| `launcher.py` | Windows combined executable entry point. |
| `cli_launcher.py` | Windows CLI-only executable entry point. |
| `ai-tester.spec` | Committed PyInstaller spec for both Windows executables. |
| `tests/` | Unit, integration, GUI, packaging, and Windows smoke tests. |
| `docs/WINDOWS_BUILD.md` | Windows build and portable fallback details. |
| `docs/UI-IMPROVEMENTS.md` | Review notes for the latest GUI UX changes. |
| `requirements.txt` | Core pinned runtime dependencies. |
| `requirements-gui.txt` | GUI dependency declaration. |
| `requirements-build.txt` | Pinned PyInstaller build dependency. |
| `build-windows.ps1` | Reproducible Windows build entry point. |
| `icon/brain.ico` | Windows application/taskbar/title-bar icon resource. |
| `icon/blskull_heart_40px.png` | Original artwork retained for design reference. |
| `tools/convert_icon.py` | Optional converter for the original PNG artwork. |

## 3. GUI usage

The window has a **navbar** with four panes, directly under the title bar:
**Main**, **History**, **Results**, and **Customization**. Click a tab to switch panes.

### Main pane

The primary tester page. It fits its controls in the viewport without an outer scrollbar.
1. Launch `ai-tester.exe` (double-click, or run it without arguments).
2. Choose `OpenAI compatible` or `Anthropic compatible`.
3. Enter the base URL, API key, models, and optional proxy.
4. Enter one or more Messages. English/code text is LTR; Persian text automatically becomes RTL.
5. Expand **Advanced** only when temperature, max tokens, top-p, system prompt, or reasoning effort is needed.
6. Enable **Streaming** if the provider supports it.
7. Click **Run test**. The request runs on a background thread; the window remains responsive.
8. Read the Results area below the splitter. Latency, input tokens, and output tokens are colorized.

**Resizing the Results pane:** drag the horizontal splitter handle between the request
controls and the Results area. Dragging it down gives Results more room; dragging it up
gives the request form more room. The request area only becomes scrollable when you
shrink it below its natural height.

### History pane

Every stored request, in a scrollable table. Use **Replay** to return to the Main pane and
re-run the exact stored request, or **Delete** to remove one row. **Close History** (or the
History navbar tab) returns to the Main pane. The right-side History button in the header
is a shortcut to this same pane.

### Results pane

Every response ever received, read from the same SQLite database as History. Each request
is one collapsible card:

- **Collapsed** shows Model, Base URL, Proxy, and status.
- **Expanded** shows colorized Latency, Input tokens, Output tokens, Status, and the full
  response text in a readable monospace font. Persian responses are right-aligned.

The pane is scrollable, so an arbitrarily large history stays navigable. Missing token
usage is shown as `not reported` rather than guessed as `0`.

### Customization pane

Live appearance settings, saved next to the history database in `ai-tester-ui.json`:

| Control | Options |
|---|---|
| **Font** | A list of standard fonts, plus **Custom Fonts…** which opens the system font picker. |
| **Font size** | 8–32 pt base interface size. |
| **Results font size** | 8–32 pt for response text. |
| **Element size** | 80 %–200 % scaling for buttons, padding, and controls. |
| **Background** | A palette of standard backgrounds, plus **Custom…** which opens a color picker. |
| **Accent** | A palette of standard accents, plus **Custom…** which opens a color picker. |

A live preview shows your typography and colors. **Reset to defaults** restores the shipped
theme. Text color, card surfaces, and metric colors are derived automatically from the
background so light and dark themes both stay readable.

### GUI security note

The SQLite history file contains the API key so that replay can be exact. Treat it as a credential file. The GUI displays the exact path in the History panel; keep the file private and do not commit it.

The appearance file `ai-tester-ui.json` sits next to the history database. It contains no
credentials — only font, size, and color choices. Font names are sanitized to a safe
character set before being embedded in the generated stylesheet.

## 4. CLI usage

Run the combined executable with arguments:

```powershell
ai-tester.exe --help
```

Run the CLI-only executable:

```powershell
ai-tester-cli.exe --help
```

The main flags are:

| Flag | Meaning |
|---|---|
| `-t, --type TYPE` | Provider type: `1` for OpenAI-compatible, `2` for Anthropic-compatible. |
| `-u, --url URL` | Provider base URL, for example `https://provider.example/v1`. |
| `-k, --key KEY` | API key. Prefer a shell environment/secret manager rather than command history where possible. |
| `-m, --model MODEL` | Comma-separated model list or a file containing the list. |
| `-M, --message MESSAGE` | Comma-separated messages or a file containing messages. |
| `--concurrency N` | Maximum concurrent model conversations. |
| `--proxy SCHEMA://IP:PORT` | HTTP/HTTPS proxy; blank means direct. |
| `--stream` | Render streamed response text. |
| `--temperature N` | Sampling temperature. |
| `--max-tokens N` | Maximum output tokens. |
| `--top-p N` | Nucleus sampling value. |
| `--system-prompt TEXT` | Optional system prompt. |
| `--reasoning-effort VALUE` | Provider reasoning effort, including custom literals. |
| `--models-only` | List provider models without sending a chat request. |
| `--last`, `-l` | Replay the most recent stored request. |
| `--json` | Emit one structured JSON document. |
| `--export-json PATH` | Write the run to JSON. |
| `--export-csv PATH` | Write one result per CSV row. |
| `--history-db PATH` | Select the SQLite history file. |

### Examples

```powershell
ai-tester-cli.exe -t 1 -u https://provider.example/v1 -k $env:AI_TESTER_KEY `
  -m model-a,model-b -M "hello" --json
```

```powershell
ai-tester-cli.exe -t 1 -u https://provider.example/v1 -k $env:AI_TESTER_KEY --models-only
```

```powershell
ai-tester-cli.exe --last --json
```

## 5. Run from source on Linux/WSL

Create/use a virtual environment and install the project plus GUI dependencies:

```bash
cd ~/projects/ai-tester
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-gui.txt
.venv/bin/python -m ai_tester
```

For a CLI call from source:

```bash
.venv/bin/python -m ai_tester --help
```

Run tests:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

## 6. Build Windows EXEs

Windows binaries must be built on Windows. The committed build uses a Windows Python virtual environment and the committed spec.

From the project directory in PowerShell:

```powershell
.\build-windows.ps1
```

Manual equivalent:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-gui.txt -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm .\ai-tester.spec
```

Outputs:

```text
dist\ai-tester.exe
dist\ai-tester-cli.exe
```

- `ai-tester.exe` with no arguments opens the GUI.
- `ai-tester.exe` with arguments runs the CLI.
- `ai-tester-cli.exe` always runs the CLI and never opens a window.

The PyInstaller spec collects PySide6 Qt platform/style plugins for the combined GUI executable, excludes Qt from the CLI target, uses `upx=False`, and applies `icon/brain.ico` to the executables and bundles the icon for the GUI's application/taskbar/title-bar icon.

## 7. Portable fallback

If antivirus or one-file extraction causes problems:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm --onedir --windowed --name ai-tester-portable launcher.py
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm --onedir --console --name ai-tester-cli-portable cli_launcher.py
```

Copy the entire generated folders, including Qt plugins and runtime files.

## 8. Manual Windows smoke checklist

```text
ai-tester.exe
ai-tester.exe --help
ai-tester.exe -t 1 -u https://provider.example/v1 -k SECRET -m model -M hello --json
ai-tester.exe -t 1 -u https://provider.example/v1 -k SECRET --models-only
ai-tester.exe --last
ai-tester-cli.exe --help
ai-tester-cli.exe -t 1 -u https://provider.example/v1 -k SECRET -m model -M hello --json
```

For a clean machine, test both executables from a directory that is not the source checkout and confirm the GUI has no Qt platform plugin error.

## 9. Review checklist

Before merging a GUI or packaging change:

- run the full pytest suite headlessly;
- run GUI widget tests with `QT_QPA_PLATFORM=offscreen`;
- test English and Persian Messages direction;
- test Results/History splitter resizing and History collapse/expand;
- test Replay and Delete with multiple history rows;
- run the Windows build from the Windows venv;
- run the Windows executable smoke tests;
- inspect the generated executable paths and hashes;
- keep history/database files out of git.
