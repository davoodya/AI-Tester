# 10: Windows packaging — ai-tester.exe and ai-tester-cli.exe

**What to build:** The one-click deliverable. Two Windows executables from the same package:
`ai-tester.exe`, which opens the GUI when launched bare and behaves as the CLI when given arguments,
and `ai-tester-cli.exe`, which is CLI-only and never opens a window. Built from the committed
PyInstaller spec and pinned requirements, on Windows, from the project venv.

**Blocked by:** 08 (GUI), 09 (history panel)

**Status:** ready-for-agent

- [x] `ai-tester.exe` with no arguments opens the GUI; the same file with arguments runs the CLI.
- [x] `ai-tester-cli.exe` runs the CLI only and never opens a window.
- [x] Both exes run on a clean Windows machine with no Python installed: the Qt platform and style
      plugins are collected explicitly so a double-click opens a real window, not a plugin error.
- [x] The build is reproducible: PyInstaller spec committed, requirements pinned, rebuilt from the
      project venv on Windows.
- [x] All project files — sources, docs, builds — remain under `~/projects/ai-tester/`; the exes are
      the copy-off point to other machines.
- [x] Smoke test on Windows passes for: bare launch → GUI; a CLI run → JSON output; `--models-only`;
      `--last`.
- [x] The Linux side still runs directly from source (`python -m ai_tester`) with no packaging step.
- [x] A portable-folder fallback exists as a documented option if the single-file build proves fragile.
- [x] Both Windows executables use `icon/brain.ico` as their application icon.
- [x] Messages typing does not recurse through Qt text/layout signals; English, Persian, and repeated edits remain stable.
- [x] The main tester page fits the initial viewport without an outer scroll area; History is a full-page overlay.
- [x] Replay closes the History page and returns to the tester before starting the replay run.

## Follow-up GUI refinement

The GUI was also refined after manual review: Messages are direction-aware (English LTR, Persian RTL),
Results is the primary resizable workspace, History is a collapsed-by-default bottom section, the full
UI is scrollable, and latency/token metrics are colorized. See `docs/UI-IMPROVEMENTS.md` and
`CHEATSHEET.md` for the review and maintenance guide.
