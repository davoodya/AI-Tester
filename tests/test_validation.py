import pytest

from ai_tester.engine import InputValidationError, TestRequest


@pytest.mark.parametrize("base_url", ["", "   ", "provider.example/v1", "ftp://provider.example"])
def test_invalid_base_url_is_rejected_before_transport(base_url: str) -> None:
    with pytest.raises(InputValidationError, match="[Bb]ase URL"):
        TestRequest(
            compatibility="openai",
            base_url=base_url,
            api_key="secret",
            model="test-model",
            message="hello",
        )


@pytest.mark.parametrize("api_key", ["", "   "])
def test_empty_key_is_rejected_before_transport(api_key: str) -> None:
    with pytest.raises(InputValidationError, match="API key"):
        TestRequest(
            compatibility="openai",
            base_url="https://provider.example/v1",
            api_key=api_key,
            model="test-model",
            message="hello",
        )


def test_invalid_type_is_rejected_with_supported_aliases() -> None:
    with pytest.raises(InputValidationError, match="1/openai/o.*2/anthropic/a"):
        TestRequest(
            compatibility="gemini",
            base_url="https://provider.example/v1",
            api_key="secret",
            model="test-model",
            message="hello",
        )


def test_request_normalizes_and_trims_fields() -> None:
    request = TestRequest(
        compatibility=" O ",
        base_url=" https://provider.example/v1/ ",
        api_key=" secret ",
        model=" test-model ",
        message=" hello ",
    )

    assert request.compatibility == "openai"
    assert request.base_url == "https://provider.example/v1"
    assert request.api_key == "secret"
    assert request.model == "test-model"
    assert request.message == "hello"
