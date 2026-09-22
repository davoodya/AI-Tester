# 03: Error explanation layer, retry policy, and proxy support

**What to build:** The "why did it break" layer, plus the one template gap. Any failed request renders
its HTTP status, a plain-language explanation of why that status happens in this tool, and the
provider's raw error body alongside it — never replacing it. Transient failures (429, 5xx, timeout,
connection error) retry up to 3 times with increasing backoff, exactly as the template does. An
optional `--proxy SCHEMA://IP:PORT` routes both http and https through the proxy; a blank field goes
direct without ambient environment proxies silently interfering.

**Blocked by:** 01 (engine happy path)

**Status:** ready-for-agent

- [ ] Every status on the coverage floor — 400, 401, 403, 404, 408, 413, 429, 500, 502, 503, 504, 529 —
      has a non-empty, tool-specific explanation; an unknown status still explains itself and shows the
      raw provider body.
- [ ] Explanations are contextual, not a generic HTTP dictionary (the 404 text names the two real
      causes here: wrong base URL path, or model not served by this endpoint).
- [ ] Connection/DNS/SSL/proxy-connect failures and timeouts each render as an error `Result` with
      their own `kind`, never as a crash.
- [ ] Retry fires on 429 and 5xx and on timeout/connection errors, then succeeds; after 3 attempts the
      failure becomes an error `Result`.
- [ ] `--proxy http://127.0.0.1:8080` is applied to the session for both schemes; with no `--proxy`,
      ambient `HTTP(S)_PROXY` is not silently applied.
- [ ] No error path raises: an unexpected engine exception becomes an error `Result` with
      `kind: "internal"`, so a run always yields a complete result set.
- [ ] Tests exercise the full explanation map and every retry branch through the transport seam with
      zero network access.
