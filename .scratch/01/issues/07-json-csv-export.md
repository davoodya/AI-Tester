# 07: Structured JSON and CSV export of run results

**What to build:** A machine-readable face for the same data the CLI prints and the GUI shows.
`--json` emits the run as one JSON document to spec; an export path writes JSON and CSV files so
latency and token cost across models can be analysed later without re-running anything.

**Blocked by:** 02 (cross-product)

**Status:** ready-for-agent

- [ ] `--json` emits a single document whose field names match the spec's result schema: compatibility,
      base_url, proxy, models, and per-result model / message_index / message_preview / response_text
      / latency_ms / input_tokens / output_tokens / usage_reported / error.
- [ ] `usage_reported: false` renders both token fields as `null`, never `0`.
- [ ] An error result inlines its status_code / explanation / provider_error / kind in the error field.
- [ ] The same JSON document is produced for a run and for a history row, so export and replay share
      one serializer.
- [ ] A run can be written to a JSON file and to a CSV file (one row per result, columns for model,
      message index, latency, input tokens, output tokens, status).
- [ ] `--json` output is valid JSON; a test parses it and re-serialises a run round-trip.
- [ ] Human-readable output remains the default; structured output is opt-in.
