"""Check our side of the provider boundary with a stand-in SDK. No network."""
import sys
from types import ModuleType
from types import SimpleNamespace as Obj

import pytest

from app.ai.agent import Tool, run_agent
from app.ai.claude_agent import claude_step
from app.ai.llm import ClaudeLLM, ModelUnavailable


def message(*blocks, stop="end_turn"):
    return Obj(content=list(blocks), stop_reason=stop,
               usage=Obj(input_tokens=10, output_tokens=5))


def text(value):
    return Obj(type="text", text=value)


class Client:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.messages = Obj(create=self.create)

    def create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def sdk(monkeypatch):
    module = ModuleType("anthropic")
    module.APIConnectionError = type("APIConnectionError", (Exception,), {})
    module.APIStatusError = type("APIStatusError", (Exception,), {"status_code": 529})
    monkeypatch.setitem(sys.modules, "anthropic", module)
    return module


def test_schema_and_text_pass_through(sdk):
    client = Client(message(Obj(type="thinking"), text("{}")))
    sdk.Anthropic = lambda **_: client
    reply = ClaudeLLM().complete(system="s", prompt="p", schema={"type": "object"})
    assert (reply.text, reply.input_tokens) == ("{}", 10)
    assert client.requests[0]["output_config"]["format"]["type"] == "json_schema"


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_incomplete_replies_are_never_used(sdk, stop):
    sdk.Anthropic = lambda **_: Client(message(text("half"), stop=stop))
    with pytest.raises(ModelUnavailable):
        ClaudeLLM().complete(system="s", prompt="p")


def test_provider_errors_become_one_error(sdk):
    for error in (sdk.APIConnectionError(), sdk.APIStatusError()):
        sdk.Anthropic = lambda error=error, **_: Client(error)
        with pytest.raises(ModelUnavailable):
            ClaudeLLM().complete(system="s", prompt="p")


def test_tool_round_trip_replays_the_original_blocks():
    first = message(Obj(type="thinking"), stop="tool_use")
    first.content.append(Obj(type="tool_use", id="t1", name="count", input={"n": 3}))
    client = Client(first, message(text("There are 3.")))
    tool = Tool("count", "Count", {"type": "object"}, run=lambda n: n)
    result = run_agent(claude_step(client, [tool], system="s"), [tool], "How many?",
                       approve=lambda call: True)
    assert result.text == "There are 3."
    _, assistant, results = client.requests[1]["messages"]
    assert assistant["content"] is first.content
    assert results["content"][0] == {"type": "tool_result", "tool_use_id": "t1",
                                     "content": "3", "is_error": False}
