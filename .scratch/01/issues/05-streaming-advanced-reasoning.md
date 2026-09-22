# 05: Streaming, advanced parameters, and thinking/reasoning effort

**What to build:** The optional knobs. Streaming renders tokens as they arrive and still reports
accurate usage; the advanced generation parameters (temperature, max tokens, top-p, system prompt) are
sendable from both front-ends; and a thinking/reasoning-effort control offers High, Medium, Low,
Extra High, XHigh, MAX, Ultra, plus a Custom literal value — tolerating endpoints that do not accept
the field.

**Blocked by:** 02 (cross-product and concurrency), 03 (errors, retry, proxy), 04 (anthropic branch)

**Status:** ready-for-agent

- [ ] With streaming on, tokens arrive incrementally and the run still reports input/output tokens:
      the OpenAI-compat branch sets the include_usage stream option and reads usage from the final
      chunk; the Anthropic-compat branch reads usage from the final message-delta event.
- [ ] Streaming defaults off and is opt-in from both front-ends; with it off, usage is reported exactly
      as in the earlier tickets.
- [ ] temperature, max tokens, top-p, and a system prompt are accepted and reach the request payload
      for both compatibilities.
- [ ] Each reasoning-effort level is sent as the provider's literal value; a Custom value passes
      through verbatim with no validation beyond non-empty.
- [ ] An endpoint that 400s on the reasoning-effort field is retried once without it, with the reason
      reported to the user rather than silently swallowed.
- [ ] An unset effort value is omitted entirely, so a bare request carries no field the baseline
      template would not have sent.
- [ ] Tests assert streamed usage accounting per provider and the reasoning-field tolerance, all through
      the transport seam — this is the spec's flagged trap, so the streamed-usage test is mandatory.
