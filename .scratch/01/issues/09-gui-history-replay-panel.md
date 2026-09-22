# 09: GUI history panel with per-row replay

**What to build:** The GUI's window into the past: a viewable list of recorded runs, and a Replay
button on every row that re-sends that exact request with one click and no retyping.

**Blocked by:** 06 (history, replay, models-only), 08 (GUI form, results)

**Status:** ready-for-agent

- [ ] The history panel lists recorded runs: timestamp, endpoint, model, message preview, latency,
      tokens, and status.
- [ ] Every row carries a Replay button that rebuilds the original request from that row and re-runs it
      verbatim — same compatibility, base URL, key, model(s), message(s), advanced parameters, streaming,
      and proxy.
- [ ] Replayed results render in the same results panel as a fresh run, and are themselves recorded to
      history.
- [ ] Replay works identically to the CLI's `--last` (one shared history module, no duplicated logic).
- [ ] A row can be deleted from history; deleting does not affect other rows.
- [ ] The history file's credential-bearing nature is surfaced in the UI (a note pointing at the file
      path), not hidden.
