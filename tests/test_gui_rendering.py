from ai_tester.engine import Result, TestRequest
from ai_tester.gui import (
    aggregate_results,
    is_persian,
    render_results,
    result_html,
    token_text,
)


def test_persian_detection_keeps_english_and_code_ltr() -> None:
    assert is_persian("سلام دنیا")
    assert is_persian("Hello سلام")
    assert not is_persian("Hello world")
    assert not is_persian("print('سلام')")


def test_token_text_never_turns_missing_usage_into_zero() -> None:
    assert token_text(None) == "not reported"
    assert token_text(0) == "0"


def test_aggregate_results_reports_model_and_run_summaries() -> None:
    results = [
        Result("a", 0, "ok", 10.0, 5, 2, True),
        Result("a", 1, "", 20.0, None, None, False),
        Result("b", 0, "bad", 30.0, None, None, False, error="failed"),
    ]

    summary = aggregate_results(results)

    assert summary["total_calls"] == 3
    assert summary["failed"] == 1
    assert summary["total_input_tokens"] == 5
    assert summary["total_output_tokens"] == 2
    assert summary["models"]["a"]["calls"] == 2
    assert summary["models"]["a"]["failed"] == 0
    assert summary["models"]["a"]["latency_ms"] == 30.0
    assert summary["models"]["a"]["input_tokens"] == 5
    assert summary["models"]["a"]["output_tokens"] == 2
    assert summary["models"]["b"]["failed"] == 1
    assert summary["models"]["b"]["input_tokens"] is None


def test_render_results_contains_escaped_error_and_rtl_response() -> None:
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="a",
        message="سلام",
    )
    result = Result(
        "a",
        0,
        "سلام <ok>",
        12.5,
        None,
        None,
        False,
        error="bad <input>",
        error_kind="http",
        error_explanation="provider rejected <request>",
        raw_error_body="<raw>",
    )

    html = render_results(request, [result])

    assert "dir=\"rtl\"" in html
    assert "سلام &lt;ok&gt;" in html
    assert "bad &lt;input&gt;" in html
    assert "provider rejected &lt;request&gt;" in html
    assert "&lt;raw&gt;" in html
    assert "not reported" in html


def test_result_html_marks_english_and_code_ltr() -> None:
    result = Result("a", 0, "Hello\n```python\nprint('x')\n```", 1.0, 1, 1, True)

    html = result_html(result, "hello")

    assert 'dir="ltr"' in html
    assert "Hello" in html
    assert "print" in html
