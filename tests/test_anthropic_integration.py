import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class AnthropicHandler(BaseHTTPRequestHandler):
    payloads: list[dict] = []
    headers_seen: list[dict] = []
    lock = threading.Lock()

    def do_POST(self) -> None:
        content_length = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(content_length))
        with self.lock:
            type(self).payloads.append(payload)
            type(self).headers_seen.append(dict(self.headers))

        response = {
            "content": [
                {"type": "text", "text": "Hello "},
                {"type": "text", "text": "Anthropic"},
            ],
            "usage": {"input_tokens": 23, "output_tokens": 5},
        }
        encoded = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: object) -> None:
        pass


def test_cli_type_two_runs_against_local_anthropic_server() -> None:
    AnthropicHandler.payloads = []
    AnthropicHandler.headers_seen = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), AnthropicHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "ai_tester",
                "-t",
                "2",
                "-u",
                f"http://127.0.0.1:{server.server_port}",
                "-k",
                "anthropic-secret",
                "-m",
                "claude-test",
                "-M",
                "hello",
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
    assert "Hello Anthropic" in completed.stdout
    assert "Prompt tokens: 23" in completed.stdout
    assert "Completion tokens: 5" in completed.stdout
    assert len(AnthropicHandler.payloads) == 1
    payload = AnthropicHandler.payloads[0]
    assert payload["model"] == "claude-test"
    assert payload["messages"] == [{"role": "user", "content": "hello"}]
    assert payload["max_tokens"] == 1024
    headers = AnthropicHandler.headers_seen[0]
    assert headers["x-api-key"] == "anthropic-secret"
    assert headers["anthropic-version"] == "2023-06-01"
    assert "Authorization" not in headers
