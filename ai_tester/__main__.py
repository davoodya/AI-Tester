"""Run AI Tester from source: GUI when bare, CLI when arguments are supplied."""

import sys

from .cli import main as cli_main


if len(sys.argv) == 1:
    try:
        from .gui import main as gui_main
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1)
    raise SystemExit(gui_main())
raise SystemExit(cli_main(sys.argv[1:]))
