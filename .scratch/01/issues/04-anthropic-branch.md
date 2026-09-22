# 04: Anthropic-compatible branch — chat, usage, and models-list fallback

**What to build:** Choosing Anthropic compatibility works end to end. Requests go to the provider's
messages endpoint with the right auth header and API version (not Bearer auth), responses are
assembled from their content-block shape rather than a single `choices[0].message.content`, and tokens
are read from the provider's own usage field names. Model listing honours the template's two-path
fallback so a provider that does not serve the versioned path still lists its models.

**Blocked by:** 01 (engine happy path), 03 (error explanation layer, retry, proxy)

**Status:** ready-for-agent

- [ ] `-t 2` posts to the Anthropic-style path with the `x-api-key` header and the API-version header,
      not `Authorization: Bearer`.
- [ ] A response carrying multiple text content blocks is concatenated into one response text.
- [ ] The provider's `input_tokens` / `output_tokens` usage fields land in the `Result` as input /
      output tokens, verbatim.
- [ ] Model listing tries the versioned path first and falls back to the unversioned one when the first
      fails, reporting which one answered.
- [ ] Errors from this branch flow through the shared explanation layer identically to the OpenAI
      branch — same statuses, same `kind` values, same preservation of the raw body.
- [ ] The required max-tokens field is supplied by the engine (not by either front-end), so a bare
      invocation cannot be rejected for a missing required parameter.
- [ ] Tests cover both the chat and the listing branches with a fake transport, asserting the URL,
      headers, request body shape, and usage mapping.
