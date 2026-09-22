# Spec: AI Tester (GUI + CLI)

Status: ready-for-agent
Project path: `~/projects/ai-tester/` (all sources, docs, builds)
Template (faithful baseline): `~/projects/ai-tester/ai-tester-template.py`

## Problem Statement

Davood needs one fast tool to test any OpenAI- or Anthropic-compatible LLM endpoint from a Windows or
Linux desktop, and the identical test from the command line. Today that means hand-editing curl or
reusing one-off scripts that give a raw HTTP status and nothing more: no reliable record of latency or
token usage, no explanation of *why* a 404/401/429/529 happened, and no way to fan a model x message
matrix out in one shot.

The template script `ai-tester-template.py` already solves the CLI half well: complete argument
logic, interactive fallback, multi-model/multi-message, conversation-style multi-turn, streaming,
retry on 429/5xx, config save/load, models listing, logging. It lacks only the proxy field, the GUI,
the executable, and the error-explanation layer. **This project preserves that template's behaviour
as the correctness baseline and adds the rest around it** rather than rewriting it from scratch.

## Solution

A single Python package, `ai_tester`, with one shared engine and two thin front-ends:

1. The six inputs — compatibility (OpenAI/Anthropic), base URL, API key, model name(s), message(s),
   optional proxy `SCHEMA://IP:PORT` — come from a PySide6 form or from CLI args/JSON config, and are
   validated identically before any network call.
2. Requests go out as the template does them — raw `requests`-style calls, one HTTP layer shaped per
   provider, now with proxy support — and every (model, message) result renders response text,
   latency, and input/output tokens exactly as the provider's usage object reports them.
3. Every common failure renders an HTTP status plus a plain-language explanation of *why that status
   happens here*, and the provider's own raw error body alongside it — never instead of it.
4. History lives in SQLite, is viewable in the GUI, and any past row replays verbatim (GUI button,
   CLI `--last`). A separate `--models-only` mode just lists what a provider serves.
5. Shipped as a Windows **`ai-tester.exe`** (GUI when launched bare, CLI when given args) **and a
   `ai-tester-cli.exe`** (CLI only), both built from the same package.

## User Stories

### Core inputs

1. As a **tester**, I want API compatibility selected from a radio group offering only OpenAI or
   Anthropic, so the request is shaped to the right provider contract with exactly one selectable.
2. As a **tester**, I want to type a base URL, so any compatible gateway, mirror, or self-hosted
   endpoint is reachable, not only a vendor cloud.
3. As a **tester**, I want to type an API key that is masked on screen, so the key is not exposed in
   the window or in shared screenshots.
4. As a **tester**, I want to enter one or more comma-separated model names, or a path to a file with
   one model per line, so every listed model is exercised in a single run.
5. As a **tester**, I want to enter message text in a large multi-line field, so prompts longer than
   one line are easy to write, and the field accepts Persian text right-to-left.
6. As a **tester**, I want a `+` button under the message field that adds another full multi-line
   message field, so several distinct messages can be sent in one run — each whole, never split on
   commas.
7. As a **tester**, I want a remove control on each added message field, so a stray `+` click does not
   force a bogus empty message into the run.
8. As a **tester**, I want an optional proxy field accepting `SCHEMA://IP:PORT`, so requests route
   through my proxy when set and go direct when blank.
9. As a **tester**, I want invalid input rejected before any network call with a clear reason, so I do
   not wait for a timeout to learn the base URL was missing a scheme.
10. As a **tester**, I want the window to render Persian input RTL and Persian responses correctly,
    while English and code blocks render LTR untouched, so a mixed-language workflow is readable.

### Requests

11. As a **tester**, I want a **Run Test** action, so the request set executes with the current inputs.
12. As a **tester**, I want the cross-product of every model x every message executed and reported as
    separate results, so "multiple models" and "multiple messages" are honoured simultaneously.
13. As a **tester**, I want optional generation parameters available behind a collapsed **Advanced**
    section — temperature, max tokens, top-p, system prompt — so the default viewport stays minimal
    and I only see knobs when I ask for them.
14. As a **tester**, I want a **Thinking / Reasoning effort** control inside that Advanced section,
    offering the values the real providers use — High, Medium, Low, Extra High, XHigh, MAX, Ultra —
    plus a Custom entry where I type the provider's literal value, so reasoning-effort is probeable
    without editing code.
15. As a **tester**, I want requests retried automatically on timeout, 429, and 5xx (up to 3 attempts
    with increasing backoff), so a transient provider hiccup does not fail an otherwise good run.
16. As a **tester**, I want optional streaming that renders tokens as they arrive, so a slow response
    shows progress instead of a frozen window; and I want that option to be **toggleable, defaulting
    off**, so the non-streaming path — where token accounting is trivially correct — stays the normal
    mode and no streaming cost is paid unless I ask for it.
17. As a **tester**, I want a **Stop** control while a run is in flight, so a wrong base URL or a
    hanging endpoint does not lock the UI until every timeout expires.
18. As a **tester**, I want the UI to stay responsive while requests run on background threads, so the
    window never freezes during a long run.
19. As a **tester**, I want a pre-flight model-availability check (GET /models) before the real test,
    so a mistyped model name fails fast with the list of what the endpoint actually serves.

### Results

20. As a **tester**, I want the response text for each (model, message) clearly attributed to that
    model and message, so I can never confuse which answer came from which combination.
21. As a **tester**, I want the round-trip latency of each request in milliseconds, so I can compare
    endpoints and providers on speed.
22. As a **tester**, I want **input tokens and output tokens reported exactly as the provider returned
    them in its usage object**, never estimated locally, so token accounting is authoritative.
23. As a **tester**, I want latency and tokens reported per call and aggregated per model and for the
    whole run, so "model X cost N tokens and T ms on this prompt set" is visible without arithmetic.
24. As a **tester**, I want any failed request to show the HTTP status, a plain-language explanation of
    why that status occurs in this context, and the provider's raw error body when one exists, so
    triage of a broken endpoint is self-contained.
25. As a **tester**, I want the explanation map to cover 400, 401, 403, 404, 408, 413, 429, 500, 502,
    503, 504, 529, plus connection/DNS/SSL/proxy-connect failures and timeouts, so the common surface
    is explained without reaching for docs.
26. As a **tester**, I want to see when a usage figure was genuinely absent (provider returned no
    usage) versus really zero, so "no usage reported" is never silently printed as "0 tokens".
27. As a **tester**, I want to export a run's results to JSON and CSV, so later analysis of latency and
    token cost does not require re-running.

### History / replay

28. As a **tester**, I want every run recorded to SQLite, so results are queryable later.
29. As a **tester**, I want a viewable history panel in the GUI showing past runs, so I can look up
    what a given key/endpoint returned previously.
30. As a **tester**, I want a **Replay button on every history row**, so that exact past request runs
    again — same compatibility, base URL, key, model(s), message(s), advanced parameters, streaming,
    and proxy — with one click and no retyping.
31. As a **operator**, I want a CLI flag `--last` / `-l` that re-sends the most recent request exactly
    as it went out, so iterating on a flaky endpoint needs no retyping.
32. As a **tester**, I want the API key handled safely in history: the store must be usable for replay
    without being a credential dump — see the decision below for the exact rule.
33. As a **operator**, I want a `--models-only` mode that runs GET /models against a provider and lists
    what it serves without sending any message, so model discovery is a first-class operation.
34. As a **operator**, I want both history and replay to work identically from the CLI and the GUI, so
    the two front-ends do not drift.

### CLI

35. As a **operator**, I want the same inputs as CLI args (`-t/--type`, `-u/--url`, `-k/--key`,
    `-m/--model`, `-M/--message`, `--proxy`, `--stream`, plus the advanced flags), so tests run from a
    terminal or a script with no GUI.
36. As a **operator**, I want to load inputs from a JSON config file, so reusable configurations live in
    a file and not in shell history.
37. As a **operator**, I want the key readable from an environment variable, so it never appears in a
    command line or a file checked into git.
38. As a **operator**, I want interactive prompt fallback when an arg is missing (exactly as the
    template does), so a bare `ai-tester-cli.exe` is still usable interactively.
39. As a **operator**, I want structured JSON output on demand (`--json`), so the tool can feed a
    pipeline or benchmark harness.
40. As a **operator**, I want human-readable output by default — the template's coloured blocks — so a
    quick manual check needs no extra tooling.
41. As a **operator**, I want a non-zero process exit code when any request failed, so a calling script
    can branch on failure without parsing stdout.
42. As a **operator**, I want the **identical engine, token accounting, and error explanation in CLI as
    in GUI**, so behaviour does not diverge between the two front-ends.
43. As a **operator**, I want model and message inputs to accept a **file path** as well as a
    comma-separated list (one item per line, `#` comments), so large model lists stay out of the shell.
44. As a **operator**, I want `--help` to document every option including proxy, models-only, last,
    streaming, and file-path semantics, so the CLI is usable without the README.

### Packaging / platform

45. As a **Windows user**, I want a double-clickable **`ai-tester.exe`** that opens the GUI on a clean
    machine with no Python install, so the tool is one click away.
46. As a **operator**, I want that same `ai-tester.exe` to behave as a CLI when given arguments, so one
    binary serves the desktop and scripted use.
47. As a **operator**, I want a separate **`ai-tester-cli.exe`** that is CLI-only, so scripts and
    shortcuts have a dedicated entry point that never accidentally opens a window.
48. As a **Linux user**, I want the same package runnable directly (`python -m ai_tester`) with no
    packaging friction, since development and testing happen on Kali/WSL.
49. As a **developer**, I want the build reproducible from pinned requirements and a committed
    PyInstaller spec, so the exes can be regenerated deterministically.
50. As a **developer**, I want to run the test suite from the repo on Linux/WSL, so the engine is
    verifiable where development happens.

## Implementation Decisions

Answers to the clarifying questions are recorded here verbatim; each carries the reasoning and the
reversal cost so a change is a one-line edit, not a rewrite.

### Language, stack, and shape

- **Python 3.11+**, one package, import name `ai_tester`, developed and tested via `python -m
  ai_tester`.
- **GUI: PySide6 (Qt)** — your answer to Q1. Runs on **both Windows and Linux**; PySide6 is
  cross-platform and the code must not assume a Windows-only environment anywhere. Chosen for a fast,
  native-feeling, professional UI over Tkinter's plainer look; the ~60–90 MB per-exe size is the
  accepted trade-off. *(Reversal: medium — rewrite only the GUI module; Tkinter is the fallback if
  size dominates.)*
- **CLI: argparse** in the same package, preserving the template's exact argument shape and its
  interactive prompt fallback.
- **Transport: `requests`-based, as the template does** — not the official SDKs. The template is your
  declared faithful baseline and its logic/args are complete and correct; keeping its transport means
  no behaviour regression, and raw control is exactly what a *tester* wants: every header, every URL
  path, and every raw error body is directly inspectable. *(Reversal: medium — swap the transport
  module for `openai`/`anthropic` SDKs; both accept base_url, key, and a proxied httpx client, and
  they surface the native `usage` object. The engine's transport-port design makes this a contained
  change.)*
- **Proxy support** (the one template gap you named): applied at the `requests` level through a single
  session object carrying `proxies={"http": v, "https": v}` plus `trust_env=False`, so ambient
  `HTTP(S)_PROXY` never silently overrides a blank field, and one `SCHEMA://IP:PORT` value routes both
  schemes. *(Reversal: trivial — flip `trust_env`.)*
- **Concurrency**: requests execute on a bounded thread pool (default 4) so a 3-model x 4-message
  matrix (12 calls) takes roughly one round-trip of wall time; the GUI keeps them off the Qt event
  loop. Default configurable via `--concurrency`. *(Reversal: trivial.)*

### Template behaviour preserved as the baseline — non-negotiable

The following are read directly off `ai-tester-template.py` and must survive the rewrite:

- **Multi-message = multi-turn conversation.** Messages accumulate into one `conversation` list; each
  assistant reply is appended before the next user message, so `-M "Hi,Hello again"` is a two-turn
  conversation with the first answer as context. **Per-turn latency and tokens are still reported
  per turn** (user story 21/22), and the cross-product with models runs that conversation once per
  model.
- **URL shapes differ per compatibility**: OpenAI-mode POSTs `{base}/chat/completions`, Anthropic-mode
  POSTs `{base}/v1/messages`, with `Authorization: Bearer <key>` vs `x-api-key` + `anthropic-version:
  2023-06-01` respectively, and the Anthropic `/models` fallback of `/v1/models` → `/models`.
- **Retry**: 3 attempts max on 429/500/502/503/504 and on timeout/connection errors, with linear
  backoff `2 * attempt` seconds.
- **`parse_list`**: a value that is an existing file path is read as one item per line (blank lines and
  `#`-prefixed lines skipped); otherwise it is comma-split and trimmed.
- **Config**: `config.json` auto-saved after values are collected; `-l/--last` loads and runs it.
- **Logging**: `test-log.txt` append log of everything the CLI prints, timestamped.
- **Defaults**: `DEFAULT_MESSAGE = "Reply only: OK"`, `max_tokens = 1024`, `temperature = 0.3`,
  `timeout = 60` per request (20 for `/models`).
- **Graceful interrupt**: Ctrl+C → message + exit code 130.

The GUI must reproduce these same semantics, not invent its own; the engine is where they live.

### Q3 answers: the four extras, exactly as specified

- **Streaming (your Q3, item 1)**: implemented, **but toggleable and defaulting off**, per your
  "cause no lag, be disableable" requirement. Non-streaming is the normal mode — it is the path where
  usage accounting is trivially correct (user story 22). When streaming is on, the OpenAI branch sends
  `stream_options: {"include_usage": true}` (template already does) and reads `usage` from the final
  chunk; the Anthropic branch reads `output_tokens` from the `message_delta` event. **This is the one
  real trap**: a streamed run that forgets either of those silently reports "usage not reported"
  instead of tokens. If streaming proves to cause UI lag on a given machine, the toggle is the
  documented first remediation.
- **History in SQLite (your Q3 item 2 + Q5)**: one row per turn result with timestamp, compatibility,
  base URL, model, message(s), advanced params, stream flag, proxy flag, latency, tokens, status. The
  GUI has a **history panel** and **every row carries a Replay button** that rebuilds the exact
  original request from that row and re-runs it. **The API key is stored too — replay must work
  verbatim from history with no retyping** — so the SQLite file is a credential-bearing artifact by
  design and the doc must say so plainly: treat `ai-tester.db` like a key file, keep it out of git,
  and the file must have restrictive permissions (0600) on creation. *(Reversal: store only a key
  hash + prompt the user for the key at replay — costs the one-click promise you explicitly asked
  for.)*
- **Advanced section (your Q3 item 3)**: a collapsed panel labelled **Advanced**; the initial viewport
  shows only the collapsed handle. Expanding reveals temperature, max tokens, top-p, system prompt,
  and a **Thinking/Reasoning effort** control offering **High / Medium / Low / Extra High / XHigh /
  MAX / Ultra / Custom**, where Custom is a free-text field accepting the provider's literal value.
  The selected value is sent only when the compatibility and endpoint can accept it; an unsupported
  value must not break a run (see pitfalls).
- **Pre-flight models check + `--models-only` (your Q3 item 4 + the extra capability)**: GET /models
  runs before the chat test to validate names fast, and `--models-only` runs it alone to list what a
  provider serves without sending any message.

### Q4 answer: English UI + Persian text support

English is the base language for all UI labels, output, and error explanations — **no full
bilingual/localisation system**. Persian is supported at the text level, exactly as you specified:

- The **message input field** accepts Persian typing and lays out right-to-left (`Qt.AlignRight` +
  `layoutDirection: Qt.RightToLeft` on the field; a static RTL field is sufficient and simpler than
  per-content switching).
- **Response text that is Persian must display correctly** — the result view detects a Persian run in
  the content and renders that block RTL, while English text and code blocks stay LTR and untouched
  (unicode-bidi: plaintext for mixed runs, so the two scripts coexist without the cursor jumping).
- A run is detected as Persian by the share of characters in the Arabic Unicode block, consistent with
  the ≥30% heuristic used elsewhere in your environment.
- Error explanations stay English; the provider's raw error text is shown in whatever language the
  provider used.

### Module layout

Four modules, dependencies flowing one way (`ui`/`cli` → `engine`):

- **`ai_tester/engine.py`** — the core. `TestRequest` (compatibility, base_url, api_key, models,
  messages, proxy, advanced params, stream flag), `run(request) -> Iterator[Result]`,
  `list_models(request)`, and the conversation/retry/transport logic ported from the template. Each
  `Result` carries `(model, message_index, response_text, latency_ms, input_tokens, output_tokens,
  usage_reported, error)`. Tokens are `Optional[int]`: `None` = no usage returned, `0` = the provider
  really said zero. That three-state distinction is why the field is not a plain int (user story 26).
- **`ai_tester/errors.py`** — status → plain-language explanation map, shared by both front-ends,
  always preserving the provider's raw body alongside the explanation.
- **`ai_tester/history.py`** — SQLite store, replay-by-row-id, and the JSON/CSV exporters.
- **`ai_tester/cli.py`** / **`ai_tester/gui.py`** — thin front-ends. Neither knows HTTP, token
  accounting, or status codes; a behaviour in one must come from `engine`/`errors`, never duplicated.

### Thinking/Reasoning effort — wire shape

Providers spell this differently and only some accept it, so the control maps to the wire as follows:

- **OpenAI-compat**: sent as `reasoning_effort` (string) in the payload when set; some servers reject
  unknown keys, so the request must be built to tolerate a 400 on that field and retry once without
  it, reporting why.
- **Anthropic-compat**: sent as `thinking: {"type": "enabled", "budget_tokens": N}` when the chosen
  level maps to a token budget; Custom lets the user supply the literal value directly.
- **Levels**: High/Medium/Low/Extra High/XHigh/MAX/Ultra are sent as the provider's literal string;
  **Custom** is a free-text field whose content is passed through verbatim (no validation beyond
  non-empty), because the user knows the target server's vocabulary better than the tool does.
- The value is omitted entirely when unset, so a bare run never sends a field the template would not
  have sent.

### Error explanation contract

- Coverage floor (user story 25): 400, 401, 403, 404, 408, 413, 429, 500, 502, 503, 504, 529, plus
  DNS/connection-refused, connect timeout, read timeout, TLS/SSL failure, proxy connection failure,
  and "200 but no usage and no content".
- Explanations are contextual to this tool, not a generic HTTP dictionary. Example 404: *"HTTP 404 —
  the endpoint did not recognise this path or model. In this tool that means the base URL is wrong
  (check the path: OpenAI-compatible gateways expect the base URL to end in `/v1` so the call lands on
  `/v1/chat/completions`, while Anthropic mode appends `/v1/messages` itself) or the model '<x>' is
  not served here. Run with `--models-only` to list what it does serve."*
- Unknown statuses still render: a generic-but-honest explanation plus the raw provider body — never
  an empty block, never a crash.
- No error path may raise: an unhandled engine exception becomes a `Result` with `kind: "internal"`,
  so a run always yields a complete result set.

### JSON result schema

The one contract shared by `--json` and GUI export (field names are the contract):

```json
{
  "compatibility": "openai | anthropic",
  "base_url": "https://api.example.com/v1",
  "proxy": null,
  "models": ["gpt-4o-mini", "qwen2.5-7b"],
  "results": [
    {
      "model": "gpt-4o-mini",
      "message_index": 0,
      "message_preview": "Reply only: OK",
      "response_text": "OK",
      "latency_ms": 842.3,
      "input_tokens": 18,
      "output_tokens": 96,
      "usage_reported": true,
      "error": null
    }
  ],
  "summary": { "total_calls": 2, "failed": 0, "total_input_tokens": 36, "total_output_tokens": 190 }
}
```

`usage_reported: false` → both token fields are `null`, never `0` — the wire-level enforcement of
user story 26. Error entry shape, inlined where `error` sits above:

```json
{ "error": { "status_code": 404, "explanation": "…plain why…", "provider_error": "…raw body…", "kind": "http_status | connection | timeout | ssl | proxy | internal" } }
```

### Packaging

- **PyInstaller `--onefile`**, two entry points: `ai-tester.exe` (entry `ai_tester.main_gui`) and
  `ai-tester-cli.exe` (entry `ai_tester.main_cli`). Qt platform/style plugins are collected explicitly
  so a double-click on a clean machine opens a real window.
- **`ai-tester.exe` behaviour**: no args → GUI; args present → CLI. Implemented by the dispatcher
  checking `sys.argv` length before constructing Qt — no tty-detection games.
- **Built on Windows** (WSL cannot produce a Windows binary). The Linux side stays runnable directly
  from source (`python -m ai_tester`), which is where development and the test suite happen.
- `pyproject.toml` + pinned `requirements.txt` + committed PyInstaller spec → reproducible builds.
- All files live under `~/projects/ai-tester/`: package sources, `docs/` (spec, README, history DB
  notes), `build/` output, and the template. You copy the final `.py` set and the exes to other
  machines from there.

## Testing Decisions

**What makes a good test here:** a test asserts on the `Result` objects the engine produces and on
the *rendered text* a front-end would show — never on which `requests` call was made, which session
object was built, or which internal helper ran. `requests` is real I/O, so it is replaced at the seam
where the engine calls it; everything below that seam is third-party and already tested by its owner.

### The seams

1. **Primary seam (highest possible, one only): the HTTP boundary inside `engine`.** All transport is
   funnelled through one small internal transport-port (one callable: *perform one request*, plus one
   for *list models*). Tests inject a fake transport there, which lets a test return any status, any
   usage object, or raise any exception — exercising the full path from a raw HTTP failure through
   `errors.py` to the final `Result`, including every branch of the explanation map and the retry
   policy, with zero network. This is the seam user stories 20–26 are tested through.
2. **Secondary seam: the rendering boundary.** `cli.py` and `gui.py` each expose a pure
   `render(results) -> str` (CLI: text/JSON; GUI: the card/summary model the widgets bind to). Given
   identical `Result`s, both renderers must produce text containing the expected model name, latency,
   token figures or "not reported", and error explanation — this is what guarantees "same behaviour in
   both front-ends" (user story 42) without driving a Qt window in CI. The Qt widgets themselves are
   not unit-tested; only the pure rendering functions behind them.
3. **Validation seam: pure input parsing.** `parse_list` (comma vs file path, `#` comments, blanks),
   `--type` normalisation (1/openai/o, 2/anthropic/a), proxy-format validation
   (`SCHEMA://IP:PORT`), and cross-product expansion are pure functions over strings, tested as such —
   including the comma-inside-a-message cases the message-semantics decision creates.
4. **Optional, lowest seam: recorded-HTTP-fixture integration suite.** A small set of tests replaying
   real recorded request/response pairs (cassettes) against the real transport, used only to catch
   upstream changes in the shape of a `usage` object. Marked slow, not run by default.

No other seams. In particular, no test spins up a local mock HTTP server as the primary approach —
transport-port injection is strictly higher (it tests error translation and retry too) and is far more
deterministic.

### What each module's tests cover

- **`engine.py`** — the model x message cross-product expands to exactly the expected results, each
  attributed correctly; multi-turn accumulation appends assistant replies and reports per turn;
  `None` usage → `usage_reported: false` + `null` tokens (not `0`); tokens pass through verbatim from
  the provider's usage object; latency is a non-negative number; retry fires on 429/5xx/timeout then
  succeeds, and gives up after 3 attempts producing an error `Result`; a raised transport exception
  becomes an error `Result`, never a crash; the OpenAI vs Anthropic URL and header shapes are built as
  the template builds them; proxy routing is applied to the session when set and absent when blank;
  concurrency does not corrupt or lose results.
- **`errors.py`** — every status on the coverage floor has a non-empty, tool-specific explanation; an
  unknown status still yields an explanation; provider raw body is preserved verbatim; each exception
  class maps to its own `kind`.
- **`cli.py`** — argument parsing matches the template's shape; interactive prompt fallback returns
  the typed value and honours the default; `--json` output validates against the result schema; human
  mode contains latency and tokens; exit code is 1 when any `Result` is an error and 0 otherwise;
  `--last` loads config and re-runs; `--models-only` calls the listing path; `--help` mentions proxy,
  models-only, last, stream, and file-path semantics.
- **`gui.py`** (rendering functions only) — given a mixed success/failure `Result` set, the rendered
  output contains every model name, every latency, the token figures or "not reported", and the full
  error explanation including provider text; the summary aggregates correctly; Persian-detection
  marks a Persian response block RTL and leaves an English block LTR.
- **`history.py`** — a stored run round-trips its latency/tokens/status/params; replay-by-row-id
  rebuilds a request whose fields equal the original row's; the DB file is created with 0600
  permissions.

### Prior art

There is no existing test suite — the template script is greenfield with zero tests — so conventions
are set here: `pytest`, tests mirroring the package layout (`tests/test_engine.py`, `test_errors.py`,
`test_cli.py`, `test_render.py`, `test/test_history.py`), and a `tests/conftest.py` holding the fake
transport and the result factories. `pytest -q` from the repo root is the whole command; `--slow`
gates the cassette suite. `engine` and `errors` should carry high coverage (they hold the
correctness-critical token and error logic); both front-ends are covered through their pure
renderers.

## Out of Scope

- **No multi-UI-language localisation.** English UI + Persian text rendering only (your Q4). A future
  layer could translate the explanation table; provider raw text always stays in its own language.
- **No chat memory beyond one run.** Multi-turn conversation lives within a single run; nothing is
  carried between runs except through history replay.
- **No function/tool calling, structured/JSON mode, vision, embeddings, fine-tuning, batch, or async
  endpoints.** Chat completions / messages only.
- **No benchmarking or eval framework.** Latency and tokens are reported and exported; no scoring, no
  correctness judgement, no statistical comparison, no charts.
- **No key vault, encryption at rest, rotation, or multi-account workspaces.** The key is in the field,
  an env var, `config.json`, or the SQLite history — the last of which is a credential-bearing file by
  design (see the history decision) and must be treated as such.
- **No macOS binaries.** Windows exes + Linux-from-source. (The Python package is cross-platform; only
  the packaged binaries are scoped.)
- **No auto-update, no installer (MSI/NSIS).** Two portable `.exe` files; a portable-folder fallback
  only if `--onefile` proves fragile.
- **No rate-limit-aware scheduling.** Concurrency is a fixed pool; `Retry-After` is not read and
  requests are not queued to respect quotas — 429 is retried (template behaviour) then reported, not
  avoided.
- **No request diff view, no latency/token trend charts, no dashboard.** History is a list with a
  replay button.

## Further Notes

### Streaming token accounting — the single most likely way to fail requirement 22

Usage is not on the streamed response object. It arrives on the **final chunk** — for OpenAI-compat
only when the request explicitly set `stream_options: {"include_usage": true}`, and for
Anthropic-compat on the `message_delta` event's `usage`. The implementation must set the flag and read
the trailing event, or every streamed run silently reports "usage not reported". This is precisely why
streaming defaults to off (user story 16): non-streaming is the mode where usage is trivially and
unambiguously correct.

### Thinking/Reasoning effort is not universally accepted

Only some endpoints accept a reasoning-effort field, and some return 400 for an unknown key. The
payload must be built to tolerate that: on a 400 mentioning the effort field, retry once without it
and report what happened. Custom values pass through verbatim with no validation, by design — the user
is assumed to know the target server's vocabulary.

### Latency definition

Wall-clock from "request issued" to "response object received", measured with `time.perf_counter()`,
per (model, turn). In streaming mode it measures to the *complete* response (all tokens received) and
the UI must label it as such, so it is never mistaken for time-to-first-token.

### History file security posture

Because replay must be one-click and verbatim, `ai-tester.db` contains the API key. The doc states
this plainly, the file is created 0600, and the repo's `.gitignore` excludes it. This is a deliberate
trade of "key file on disk" for the one-button replay you asked for; the honest alternative (hash the
key, prompt at replay) breaks that promise.

### Template deviations — where the new code intentionally differs from the template

Recorded so the divergence is visible and reviewable:

1. **Adds the proxy field** — the one gap you named.
2. **Cross-product semantics**: the template loops models then messages and *breaks out of a model's
   message loop on the first failure*; the new engine records the error `Result` and continues to the
   remaining turns/models, because a tester wants the full matrix reported, not a stop at the first
   404. Exit code still 1 if anything failed.
3. **Three-state tokens**: template stats use `None`-or-value and print `N/A`; the new engine keeps
   that but makes `usage_reported` explicit on the wire and in the GUI, so "not reported" is never
   rendered as `0`.
4. **Streaming default off** in the new engine (template's CLI flag defaults off already; the GUI
   honours the same default with a visible toggle).
5. **Error explanations** added: the template prints `HTTP <code>` + raw body; the new layer adds the
   plain-language *why* on top, keeping the raw body.
6. **Failure tolerance**: an unexpected exception becomes an error `Result` instead of the template's
   `except Exception: return False, "", {}` silent-empty path.

### Open assumptions — each is a one-line reversal

| # | Assumption | Reversal cost | Alternative if you disagree |
|---|---|---|---|
| A1 | **PySide6** for the GUI, Windows + Linux | Medium (rewrite GUI module) | Tkinter: smaller exe, plainer look |
| A2 | **`requests`** transport, template-faithful | Medium (swap transport module) | official `openai`/`anthropic` SDKs |
| A3 | **SQLite** for history, key stored for one-click replay | Low (one module + drop the button's verbatim promise) | JSONL; or hash the key and prompt at replay |
| A4 | `trust_env=False` on the proxied session | Trivial | let ambient `HTTP(S)_PROXY` apply when the field is blank |
| A5 | Error explanations in **English** | Low (translate one table) | bilingual switch |
| A6 | Default **4 concurrent workers** | Trivial | any pool size via `--concurrency` |
| A7 | Streaming **off by default**, toggleable | Trivial | always-stream |
| A8 | Failure continues the matrix instead of breaking out | Trivial | restore template's break-on-first-failure |

### Delivery order (suggested, not mandated)

1. `engine` + `errors` + the transport port, porting the template's conversation/retry/URL logic, with
   the `pytest` suite — verifiable on WSL with no network and no GUI.
2. `cli.py` — argument shape and interactive fallback ported from the template, now with proxy,
   `--json`, `--concurrency`, advanced flags, and `--models-only`.
3. `history.py` + SQLite + replay + JSON/CSV export.
4. `gui.py` on PySide6: the form, the Advanced collapsible with the Thinking/Reasoning control, the
   results panel, the history panel with per-row Replay, RTL Persian input/output.
5. Streaming + advanced parameters surfaced and wired (already plumbed through the engine).
6. PyInstaller build on Windows: `ai-tester.exe` and `ai-tester-cli.exe`; smoke-test both (bare
   double-click → GUI; `--json` → CLI; `--models-only`; `--last`).

This order means the correctness-critical logic (token accounting, conversation semantics, error
translation, retry) is fully testable on Linux before any GUI or packaging work begins.

### Repository facts

- Greenfield project; no ADRs, no domain glossary, and no issue tracker existed before this spec.
- **Template**: `~/projects/ai-tester/ai-tester-template.py` — the faithful CLI baseline; its logic and
  arguments are complete, and only proxy/GUI/exe/error-explanations are new.
- **All project files** (sources, docs including this spec, builds) live under
  `~/projects/ai-tester/`, per your instruction; you copy the final script set and the exes to other
  machines from there.
- Development uses a **Python venv inside the project** with the libraries installed there; the EXE
  build happens last, from that venv.
- Issue tracker convention for this repo: local markdown, one feature per directory under `.scratch/`,
  spec at `.scratch/<feature>/spec.md`, tickets at `.scratch/<feature>/issues/NN-<slug>.md`, triage
  state in a `Status:` line. This spec is published as `.scratch/01/spec.md` with
  `Status: ready-for-agent`.
