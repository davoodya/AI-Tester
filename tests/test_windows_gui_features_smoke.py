"""Verify the new GUI features are present in the packaged Windows build.

The bare-launch smoke test in ``test_windows_exe_smoke.py`` only proves the
window opens. These checks confirm that the modules and panes added for the
navbar / Results / Customization work are actually inside the frozen
executables, so a packaging regression is caught here rather than by the user.
"""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.windows_exe_smoke_support import exe_path


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Windows executable smoke test from WSL")

BUILD_DIR = Path("/mnt/h/Repo/Drafts/AI-Tester/build/ai-tester")


def test_settings_module_is_bundled_into_both_executables() -> None:
    """The frozen builds must contain ``ai_tester.settings``.

    ``PYZ-00.toc`` is the CLI archive and ``PYZ-01.toc`` the GUI archive. Both
    must list the new module, otherwise the Customization pane would raise
    ImportError at runtime in the packaged app only.
    """
    archives = {
        "CLI": BUILD_DIR / "PYZ-00.toc",
        "GUI": BUILD_DIR / "PYZ-01.toc",
    }
    for label, path in archives.items():
        assert path.exists(), f"missing {label} archive: {path}"
        assert "ai_tester.settings" in path.read_text(encoding="utf-8", errors="ignore"), (
            f"ai_tester.settings is not bundled in the {label} executable"
        )


def test_gui_executable_stays_alive_and_closes_cleanly() -> None:
    """The GUI EXE must keep running and shut down without an import error.

    A windowed PyInstaller build runs its event loop until closed, so the
    process is expected to stay alive; we terminate it and assert it exits
    cleanly with no traceback.
    """
    process = subprocess.Popen(
        [str(exe_path("ai-tester.exe"))],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(6)
    assert process.poll() is None, "GUI executable exited immediately"
    process.terminate()
    try:
        stdout, stderr = process.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise AssertionError("GUI executable did not exit after termination")
    assert "ImportError" not in stderr
    assert "No module named" not in stderr
    assert "Traceback" not in stderr
    assert "ai_tester.settings" not in stderr


def test_cli_executable_still_reports_help() -> None:
    """Regression guard: the CLI build is unaffected by the GUI changes."""
    result = subprocess.run(
        [str(exe_path("ai-tester-cli.exe")), "--help"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "usage" in result.stdout.lower()
