# 02: Multi-model x multi-message cross-product with conversation multi-turn and concurrency

**What to build:** The matrix. Every listed model is tested against every message; messages accumulate
into one multi-turn conversation where each assistant reply becomes context for the next turn; latency
and tokens are reported per turn; and the whole matrix runs on a bounded thread pool so a dozen calls
take roughly one round-trip of wall time. A failure in one cell is recorded and the remaining cells
still run — the process exits 1 if anything failed. This is the deliberate template deviation recorded
in the spec: the matrix is reported in full instead of stopping at the first failure.

**Blocked by:** 01 (engine happy path)

**Status:** ready-for-agent

- [ ] `-m "a,b" -M "one,two"` produces 2 models x 2 turns of results, each attributed to its model and
      turn index, and prints them grouped per model as the template does.
- [ ] Turn 2's request carries turn 1's assistant reply as context (conversation semantics preserved
      from the template).
- [ ] Per-turn latency is a non-negative number and per-turn input/output tokens come from the
      provider's usage object.
- [ ] A failure on model `a` does not stop model `b` from being tested; the exit code is 1.
- [ ] Concurrency is bounded (default 4 workers, configurable) and no result is lost, duplicated, or
      corrupted under it.
- [ ] Model and message inputs each accept a file path (one item per line, `#` comments, blank lines
      skipped) as well as a comma-separated list.
- [ ] Tests cover cross-product expansion, conversation accumulation, continue-on-failure, exit code,
      and the file-path parsing — all through the transport seam.
