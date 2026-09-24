"""Static checks for the two packaging entry points and committed spec."""

import ast
from pathlib import Path


ROOT = Path(__file__).parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_entry_points_have_expected_dispatch() -> None:
    launcher = ast.parse(read("launcher.py"))
    functions = {node.name: node for node in launcher.body if isinstance(node, ast.FunctionDef)}
    assert "main" in functions
    source = read("launcher.py")
    assert "if len(sys.argv) == 1" in source
    assert "gui_main" in source
    assert "cli_main" in source

    cli_source = read("cli_launcher.py")
    assert "gui" not in cli_source.lower()
    assert "cli_main(sys.argv[1:])" in cli_source


def test_spec_builds_two_executables_with_correct_console_modes() -> None:
    source = read("ai-tester.spec")
    assert "name=\"ai-tester\"" in source
    assert "name=\"ai-tester-cli\"" in source
    assert "console=False" in source
    assert "console=True" in source
    assert "collect_all(\"PySide6\")" in source
    assert 'excludes=["PySide6"' in source
    assert "upx=False" in source
    assert '["launcher.py"]' in source
    assert '["cli_launcher.py"]' in source


def test_build_inputs_are_pinned_and_documented() -> None:
    assert "pyinstaller==" in read("requirements-build.txt")
    assert "PySide6" in read("requirements-gui.txt")
    windows_docs = read("docs/WINDOWS_BUILD.md")
    assert "ai-tester.exe" in windows_docs
    assert "ai-tester-cli.exe" in windows_docs
    assert "portable-folder" in windows_docs
    assert "build-windows.ps1" in windows_docs


def test_source_module_keeps_bare_gui_and_argument_cli_dispatch() -> None:
    source = read("ai_tester/__main__.py")
    assert "if len(sys.argv) == 1" in source
    assert "gui_main" in source
    assert "cli_main(sys.argv[1:])" in source
