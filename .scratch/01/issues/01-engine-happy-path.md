# 01: Engine happy path — single OpenAI-compatible call returns text, latency, and tokens

**What to build:** The thinnest complete path through the app. A user runs the CLI with one
compatibility type, one base URL, one key, one model, and one message, and gets back the response
text, its latency in milliseconds, and the input/output tokens the provider reported — plus the pytest
harness that proves it without a network. Establishes the package skeleton (import name `ai_tester`),
the project venv with pinned dependencies, the engine's `TestRequest` / `Result` shapes and its single
transport-port seam, the input validation that rejects a missing scheme or empty key before any call,
and the CLI's argument shape with the template's interactive prompt fallback.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `python -m ai_tester -t 1 -u <url> -k <key> -m <model> -M "Reply only: OK"` prints the response
      text, a latency in ms, and prompt/completion token counts, then exits 0.
- [ ] `-t` accepts `1`/`openai`/`o` and `2`/`anthropic`/`a` and normalises to the canonical value
      (only the openai path is exercised in this ticket).
- [ ] Missing or invalid base URL / key / type is rejected with a clear reason before any network
      call is attempted.
- [ ] A fake transport injected at the engine seam returns a canned usage object; the resulting
      `Result` carries those token counts verbatim, not a local estimate.
- [ ] The venv exists in the project with pinned dependencies, and `python -m ai_tester` runs from it.
- [ ] `pytest -q` runs green from the repo root, covering the happy path, input validation, and type
      normalisation — all offline.
