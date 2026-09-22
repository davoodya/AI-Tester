# 10: Windows packaging — ai-tester.exe and ai-tester-cli.exe

**What to build:** The one-click deliverable. Two Windows executables from the same package:
`ai-tester.exe`, which opens the GUI when launched bare and behaves as the CLI when given arguments,
and `ai-tester-cli.exe`, which is CLI-only and never opens a window. Built from the committed
PyInstaller spec and pinned requirements, on Windows, from the project venv.

**Blocked by:** 08 (GUI), 09 (history panel)

**Status:** ready-for-agent

- [ ] `ai-tester.exe` with no arguments opens the GUI; the same file with arguments runs the CLI.
- [ ] `ai-tester-cli.exe` runs the CLI only and never opens a window.
- [ ] Both exes run on a clean Windows machine with no Python installed: the Qt platform and style
      plugins are collected explicitly so a double-click opens a real window, not a plugin error.
- [ ] The build is reproducible: PyInstaller spec committed, requirements pinned, rebuilt from the
      project venv on Windows.
- [ ] All project files — sources, docs, builds — remain under `~/projects/ai-tester/`; the exes are
      the copy-off point to other machines.
- [ ] Smoke test on Windows passes for: bare launch → GUI; a CLI run → JSON output; `--models-only`;
      `--last`.
- [ ] The Linux side still runs directly from source (`python -m ai_tester`) with no packaging step.
- [ ] A portable-folder fallback exists as a documented option if the single-file build proves fragile.
