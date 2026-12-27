# Windows build

Build both executables on Windows from the project virtual environment:

```powershell
.\build-windows.ps1
```

The script installs the pinned runtime/build requirements and runs the committed
`ai-tester.spec`. The output is written under `dist/`:

- `ai-tester.exe` — GUI when launched with no arguments; CLI when arguments are supplied.
- `ai-tester-cli.exe` — CLI only; it never opens a GUI window.

The committed `icon/brain.ico` is the canonical Windows application icon. It is applied to both
executables and bundled into the GUI executable so Qt can use it for the application icon, taskbar,
and title bar. `icon/blskull_heart_40px.png` is retained as the original artwork reference; the
optional `tools/convert_icon.py` converter is not required for the Windows build.

The GUI executable explicitly collects PySide6/Qt platform and style plugins. The CLI
entry point excludes PySide6 and Qt modules.

## Portable-folder fallback

If a single-file executable has AV, antivirus, or Qt extraction issues on a target machine,
build the portable-folder form instead:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm --onedir --windowed --name ai-tester-portable launcher.py
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm --onedir --console --name ai-tester-cli-portable cli_launcher.py
```

Copy the complete `dist/ai-tester-portable/` and `dist/ai-tester-cli-portable/` folders,
not only the executable files. The folders keep Qt plugins and runtime dependencies together.

## Windows smoke checklist

Run these on a clean Windows machine without Python installed:

```text
ai-tester.exe
ai-tester.exe --help
ai-tester.exe -t 1 -u https://provider.example/v1 -k SECRET -m model -M hello --json
ai-tester.exe -t 1 -u https://provider.example/v1 -k SECRET --models-only
ai-tester.exe --last
ai-tester-cli.exe --help
ai-tester-cli.exe -t 1 -u https://provider.example/v1 -k SECRET -m model -M hello --json
```

The Windows build must be performed on Windows because the produced executables are Windows
binaries. The Linux source workflow remains available with `python -m ai_tester`.
