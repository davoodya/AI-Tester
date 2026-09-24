import pytest
import requests

from ai_tester.engine import RequestsOpenAITransport, TransportFailure
from tests.test_errors_retry_proxy import make_request


@pytest.mark.parametrize(
    ("exception", "kind"),
    [
        (requests.exceptions.ProxyError("proxy refused"), "proxy"),
        (requests.exceptions.SSLError("certificate verify failed"), "ssl"),
        (requests.exceptions.ConnectTimeout("connect timed out"), "timeout"),
        (requests.exceptions.ReadTimeout("read timed out"), "timeout"),
        (requests.exceptions.ConnectionError("connection refused"), "connection"),
        (
            requests.exceptions.ConnectionError("Name or service not known"),
            "dns",
        ),
    ],
)
def test_real_requests_exceptions_are_classified_without_network(exception, kind) -> None:
    class RaisingSession:
        trust_env = True
        proxies: dict[str, str] = {}

        def post(self, *args, **kwargs):
            raise exception

    transport = RequestsOpenAITransport(session_factory=RaisingSession)

    with pytest.raises(TransportFailure) as captured:
        transport.complete(make_request())

    assert captured.value.kind == kind
    assert captured.value.message
