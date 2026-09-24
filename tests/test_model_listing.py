from ai_tester.engine import ModelListResult, TestRequest, list_models


class ListingTransport:
    def __init__(self):
        self.paths = []

    def fetch_models(self, request: TestRequest, path: str):
        self.paths.append(path)
        if path == "/models":
            return ("openai-model",)
        raise AssertionError("unexpected path")


def test_openai_models_only_uses_models_endpoint() -> None:
    transport = ListingTransport()
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="unused",
        message="unused",
    )

    result = list_models(request, transport=transport)

    assert result == ModelListResult(models=("openai-model",), source_path="/models")
    assert transport.paths == ["/models"]
