import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ai_tester import TestRequest, run
from ai_tester.engine import RequestsOpenAITransport


class RetryOnceHandler(BaseHTTPRequestHandler):
    attempts = 0
    attempts_lock = threading.Lock()

    def do_POST(self) -> None:
        content_length = int(self.headers["Content-Length"])
        json.loads(self.rfile.read(content_length))
        with self.attempts_lock:
            type(self).attempts += 1
            attempt = self.attempts

        if attempt == 1:
            response = {"error": "temporary"}
            self.send_response(503)
        else:
            response = {
                "choices": [{"message": {"content": "OK"}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 2},
            }
            self.send_response(200)
        encoded = json.dumps(response).encode()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: object) -> None:
        pass


def test_real_transport_retries_503_and_preserves_no_proxy() -> None:
    RetryOnceHandler.attempts = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), RetryOnceHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    transport = RequestsOpenAITransport()
    request = TestRequest(
        compatibility="openai",
        base_url=f"http://127.0.0.1:{server.server_port}/v1",
        api_key="key",
        model="model",
        message="hello",
    )
    try:
        result = run(request, transport=transport, sleep_fn=lambda _: None)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert result.error is None
    assert result.response_text == "OK"
    assert RetryOnceHandler.attempts == 2



class OpenAICompatibleHandler(BaseHTTPRequestHandler):
    payloads: list[dict] = []
    payloads_lock = threading.Lock()

    def do_POST(self) -> None:
        content_length = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(content_length))
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        if self.headers["Authorization"] != "Bearer test-key":
            self.send_error(401)
            return
        with self.payloads_lock:
            self.payloads.append(payload)

        message_count = len(payload["messages"])
        response = {
            "choices": [
                {
                    "message": {
                        "content": f"{payload['model']}-reply-{message_count}"
                    }
                }
            ],
            "usage": {
                "prompt_tokens": message_count * 10,
                "completion_tokens": message_count,
                "total_tokens": message_count * 11,
            },
        }
        encoded = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: object) -> None:
        pass


def test_module_runs_real_two_by_two_matrix_with_conversation_context() -> None:
    OpenAICompatibleHandler.payloads = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), OpenAICompatibleHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "ai_tester",
                "-t",
                "o",
                "-u",
                f"http://127.0.0.1:{server.server_port}/v1",
                "-k",
                "test-key",
                "-m",
                "a,b",
                "-M",
                "one,two",
                "--concurrency",
                "2",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.count("Model: a") == 1
    assert completed.stdout.count("Model: b") == 1
    assert completed.stdout.count("Turn 1/2") == 2
    assert completed.stdout.count("Turn 2/2") == 2
    assert "Prompt tokens: 10" in completed.stdout
    assert "Prompt tokens: 30" in completed.stdout
    assert "Completion tokens: 1" in completed.stdout
    assert "Completion tokens: 3" in completed.stdout

    assert len(OpenAICompatibleHandler.payloads) == 4
    for model in ("a", "b"):
        model_payloads = [
            payload for payload in OpenAICompatibleHandler.payloads if payload["model"] == model
        ]
        assert [payload["messages"] for payload in model_payloads] == [
            [{"role": "user", "content": "one"}],
            [
                {"role": "user", "content": "one"},
                {"role": "assistant", "content": f"{model}-reply-1"},
                {"role": "user", "content": "two"},
            ],
        ]
