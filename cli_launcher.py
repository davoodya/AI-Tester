"""PyInstaller entry point for the CLI-only executable."""

import sys

from ai_tester.cli import main as cli_main


if __name__ == "__main__":
    raise SystemExit(cli_main(sys.argv[1:]))
