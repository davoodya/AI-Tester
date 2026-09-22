# 08: PySide6 GUI — input form, Advanced panel, results view, Persian RTL

**What to build:** The desktop face of the app: the six inputs in a PySide6 window, the collapsed
Advanced section with the thinking/reasoning-effort control, the results panel, and correct rendering
of Persian text — while a run executes on background threads so the window never freezes and a Stop
control can cancel an in-flight run. Cross-platform: the code must run on both Linux and Windows.

**Blocked by:** 05 (streaming, advanced params, reasoning effort), 07 (json/csv export)

**Status:** ready-for-agent

- [ ] The window shows the six inputs as specified: a radio group (OpenAI / Anthropic, one selectable),
      base URL field, masked API key field, model field (comma-separated), a large multi-line message
      field, and an optional proxy field.
- [ ] A `+` button under the message field adds another full multi-line message field; each added field
      has a remove control; empty entries are dropped, never sent as blank prompts.
- [ ] The initial viewport shows only the collapsed Advanced handle; expanding reveals temperature, max
      tokens, top-p, system prompt, and the reasoning-effort control (High / Medium / Low / Extra High /
      XHigh / MAX / Ultra / Custom free-text).
- [ ] The results panel shows each result's response text, latency in ms, and input/output tokens,
      grouped per model, with per-model and whole-run aggregates in a summary.
- [ ] A result whose provider returned no usage shows "not reported", never `0`.
- [ ] The message input field lays out Persian text right-to-left, and a Persian response block renders
      RTL while English text and code blocks stay LTR.
- [ ] Requests run on background threads; the window stays responsive while a run is in flight, and Stop
      cancels it.
- [ ] The GUI uses the same engine, token accounting, and error explanation as the CLI — a behaviour is
      taken from engine/errors, never duplicated in the GUI.
- [ ] The pure rendering function behind the widgets is covered by tests; the widgets themselves are not
      driven in CI.
- [ ] The window opens on both Linux and Windows with no Windows-only assumptions.
