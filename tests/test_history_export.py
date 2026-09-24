import json
from pathlib import Path

from ai_tester.engine import Result, TestRequest
from ai_tester.history import HistoryStore


def test_history_row_uses_the_same_json_document_contract(tmp_path: Path) -> None:
    request = TestRequest(
        compatibility="openai",
        base_url="https://provider.example/v1",
        api_key="secret",
        model="model-a",
        message="hello",
        proxy=None,
    )
    result = Result("model-a", 0, "OK", 5.0, None, None, False)
    store = HistoryStore(tmp_path / "history.db")
    row_id = store.save_run(request, [result])[0]

    document = store.document(row_id)

    assert document is not None
    assert document["compatibility"] == "openai"
    assert document["results"][0]["input_tokens"] is None
    assert document["results"][0]["output_tokens"] is None
    assert document["results"][0]["usage_reported"] is False
    assert json.loads(json.dumps(document)) == document
