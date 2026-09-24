import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class OpenAIStreamHandler(BaseHTTPRequestHandler):
    payloads: list[dict] = []

    def do_POST(self) -> None:
        content_length = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(content_length))
        type(self).payloads.append(payload)
        events = [
            'data: {"choices":[{"delta":{"content":"Hel"}}]}',
            'data: {"choices":[{"delta":{"content":"lo"}}]}',
            'data: {"choices":[],"usage":{"prompt_tokens":8,"completion_tokens":2}}',
            "data: [DONE]",
        ]
        encoded = ("\n\n".join(events) + "\n\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)
        self.wfile.flush()

    def log_message(self, format: str, *args: object) -> None:
        pass


def test_cli_renders_openai_stream_before_final_usage() -> None:
    OpenAIStreamHandler.payloads = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), OpenAIStreamHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "ai_tester",
                "-t",
                "1",
                "-u",
                f"http://127.0.0.1:{server.server_port}/v1",
                "-k",
                "openai-secret",
                "-m",
                "test-model",
                "-M",
                "hello",
                "--stream",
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
    assert "Hello" in completed.stdout
    assert "Prompt tokens: 8" in completed.stdout
    assert "Completion tokens: 2" in completed.stdout
    assert OpenAIStreamHandler.payloads[0]["stream"] is True
    assert OpenAIStreamHandler.payloads[0]["stream_options"] == {
        "include_usage": True
    }
