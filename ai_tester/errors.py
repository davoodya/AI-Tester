"""Human-readable failure explanations shared by AI Tester front-ends."""

ERROR_EXPLANATIONS = {
    400: "AI Tester sent a request the provider could not accept; check the model, conversation payload, and endpoint-specific parameters.",
    401: "AI Tester's API key was rejected as missing, invalid, or unauthorized for this endpoint.",
    403: "AI Tester's API key is recognized but is not permitted to use this model or endpoint.",
    404: "AI Tester reached the wrong Base URL path, or the requested model is not served by this endpoint.",
    408: "The provider timed out while waiting for AI Tester's request; retry or reduce the request size.",
    413: "The prompt or conversation is too large for the provider's request limit.",
    429: "The provider is rate-limiting AI Tester or the account has exhausted its current quota.",
    500: "The provider failed internally while processing AI Tester's request.",
    502: "The endpoint's gateway returned an invalid upstream response to AI Tester's request.",
    503: "The provider or upstream model service is temporarily unavailable to AI Tester.",
    504: "The endpoint's gateway timed out before AI Tester received the upstream response.",
    529: "The provider is temporarily overloaded, so AI Tester's upstream request could not be served.",
}

ERROR_KIND_EXPLANATIONS = {
    "dns": "AI Tester could not resolve the endpoint hostname; check the Base URL and DNS/network configuration.",
    "connection": "AI Tester could not connect to the endpoint; the host may be down, refusing connections, or unreachable.",
    "ssl": "AI Tester could not establish a trusted TLS connection; check the certificate, hostname, and TLS configuration.",
    "proxy": "AI Tester could not connect through the configured proxy; verify the proxy address and that it is running.",
    "timeout": "AI Tester timed out waiting for the provider; retry, check the endpoint, or increase the request timeout.",
    "internal": "AI Tester hit an unexpected internal error while processing the request.",
    "http": "The provider returned an HTTP error for this request.",
}


def explain_status(status: int) -> str:
    """Explain a known status in AI Tester's context, or describe an unknown one."""
    return ERROR_EXPLANATIONS.get(
        status,
        f"The provider returned unexpected HTTP status {status}; inspect the raw provider response below for its specific cause.",
    )


def explain_kind(kind: str) -> str:
    """Explain a non-HTTP failure category."""
    return ERROR_KIND_EXPLANATIONS.get(
        kind, f"AI Tester encountered an unclassified {kind or 'unknown'} failure."
    )
