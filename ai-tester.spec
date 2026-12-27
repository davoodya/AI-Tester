# -*- mode: python ; coding: utf-8 -*-
"""Reproducible single-file PyInstaller build for AI Tester.

Build on Windows from the project virtual environment with:
    pyinstaller --clean --noconfirm ai-tester.spec
"""

from PyInstaller.utils.hooks import collect_all

pyside_datas, pyside_binaries, pyside_hiddenimports = collect_all("PySide6")

# Keep the CLI-only target lean: it must never import or collect Qt.
cli_a = Analysis(
    ["cli_launcher.py"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"],
    noarchive=False,
)
cli_pyz = PYZ(cli_a.pure)
cli_exe = EXE(
    cli_pyz,
    cli_a.scripts,
    cli_a.binaries,
    cli_a.datas,
    [],
    name="ai-tester-cli",
    icon="icon/brain.ico",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)

# The combined executable uses launcher.py: no args -> GUI, args -> CLI.
gui_a = Analysis(
    ["launcher.py"],
    pathex=["."],
    binaries=pyside_binaries,
    datas=pyside_datas + [
        ("icon/brain.ico", "icon"),
        # About-pane logo: must ship or the logo silently disappears in the EXE.
        ("icon/YakuzaCyberSecLogo.png", "icon"),
    ],
    hiddenimports=pyside_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
gui_pyz = PYZ(gui_a.pure)
gui_exe = EXE(
    gui_pyz,
    gui_a.scripts,
    gui_a.binaries,
    gui_a.datas,
    [],
    name="ai-tester",
    icon="icon/brain.ico",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
