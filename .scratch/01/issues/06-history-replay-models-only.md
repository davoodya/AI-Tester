# 06: SQLite history, replay, models-only mode, and pre-flight model check

**What to build:** The memory of the app. Every run is recorded so it can be inspected later and
re-run verbatim; `--models-only` lists a provider's models without sending any message; and a
pre-flight check warns early when a requested model is not served. Replay is one-click and exact,
which means the stored row must carry the key — the security posture is documented, the file is
0600, and git ignores it.

**Blocked by:** 02 (cross-product), 03 (errors, retry, proxy), 04 (anthropic branch)

**Status:** ready-for-agent

- [ ] Each turn result is stored with timestamp, compatibility, base URL, model, messages, advanced
      parameters, stream flag, proxy flag, latency, tokens, and status.
- [ ] `--last` / `-l` loads the most recent stored request and re-sends it exactly as it went out.
- [ ] A stored row can be replayed verbatim from its row id: rebuilt request fields equal the original
      row's, including the advanced parameters and the proxy.
- [ ] `--models-only` runs the listing endpoint and prints what the provider serves, sending no chat
      request.
- [ ] A pre-flight model check runs before the chat test and warns when a requested model is not in
      what the endpoint serves.
- [ ] The store is created with 0600 permissions, is excluded from git, and the docs state plainly
      that it contains the API key and must be treated as a credential file.
- [ ] Tests assert round-tripping, replay fidelity, models-only behaviour, the pre-flight warning, and
      the 0600 permissions.
