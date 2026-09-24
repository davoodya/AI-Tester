"""PyInstaller entry point for AI Tester.

The bare executable opens the GUI. Any supplied arguments are routed to the CLI.
"""

import sys

from ai_tester.cli import main as cli_main


def main() -> int:
    if len(sys.argv) == 1:
        try:
            from ai_tester.gui import main as gui_main
        except RuntimeError as exc:
            print(exc, file=sys.stderr)
            return 1
        return gui_main()
    return cli_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
