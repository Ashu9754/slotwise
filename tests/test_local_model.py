import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.ai.llm import LocalLLM, ModelUnavailable


@pytest.fixture
def server():
    """A small server that answers the way a local model server does."""
    seen, state = [], {"finish": "stop", "status": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(state["status"])
            self.end_headers()
            self.wfile.write(json.dumps({
                "choices": [{"finish_reason": state["finish"],
                             "message": {"content": "hello"}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 1}}).encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield LocalLLM("small", f"http://127.0.0.1:{http.server_port}/v1", 5), seen, state
    http.shutdown()


def test_reply_and_schema(server):
    llm, seen, _ = server
    reply = llm.complete(system="s", prompt="p", schema={"type": "object"})
    assert (reply.text, reply.input_tokens) == ("hello", 7)
    assert seen[0]["response_format"]["json_schema"]["schema"] == {"type": "object"}


@pytest.mark.parametrize("change", [{"finish": "length"}, {"status": 503}])
def test_failures_become_one_error(server, change):
    llm, _, state = server
    state |= change
    with pytest.raises(ModelUnavailable):
        llm.complete(system="s", prompt="p")
