"""The only module that knows which model provider we use."""
import json
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol


# region: port
class ModelUnavailable(Exception):
    """The provider failed, refused, or returned something unusable."""


@dataclass
class Reply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLM(Protocol):
    def complete(self, *, system: str, prompt: str, schema: dict | None = None,
                 max_tokens: int = 2000) -> Reply: ...


@dataclass
class FakeLLM:
    """Scripted replies for tests: free, instant and repeatable."""
    replies: list[str | Exception]
    calls: list[dict] = field(default_factory=list)

    def complete(self, *, system, prompt, schema=None, max_tokens=2000) -> Reply:
        self.calls.append({"system": system, "prompt": prompt, "schema": schema})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Reply(reply, input_tokens=len(prompt) // 4,
                     output_tokens=len(reply) // 4)
# endregion


# region: claude
class ClaudeLLM:
    def __init__(self, model: str = "claude-opus-5-6", timeout: float = 30.0):
        import anthropic
        self.errors = anthropic
        self.client = anthropic.Anthropic(timeout=timeout, max_retries=2)
        self.model = model

    def complete(self, *, system, prompt, schema=None, max_tokens=2000) -> Reply:
        config: dict = {"effort": "low"}
        if schema is not None:
            config["format"] = {"type": "json_schema", "schema": schema}
        try:
            response = self.client.messages.create(
                model=self.model, max_tokens=max_tokens, system=system,
                output_config=config,
                messages=[{"role": "user", "content": prompt}])
        except self.errors.APIConnectionError as error:
            raise ModelUnavailable("network") from error
        except self.errors.APIStatusError as error:
            raise ModelUnavailable(f"status {error.status_code}") from error
        if response.stop_reason != "end_turn":
            raise ModelUnavailable(f"stopped: {response.stop_reason}")
        text = "".join(b.text for b in response.content if b.type == "text")
        return Reply(text, response.usage.input_tokens,
                     response.usage.output_tokens)
# endregion


# region: local
class LocalLLM:
    """Any server with an OpenAI-style chat endpoint: vLLM, llama.cpp, Ollama."""

    def __init__(self, model: str, url: str = "http://localhost:11434/v1",
                 timeout: float = 120.0):
        self.model, self.url, self.timeout = model, url, timeout

    def complete(self, *, system, prompt, schema=None, max_tokens=2000) -> Reply:
        body: dict = {
            "model": self.model, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}]}
        if schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": schema, "strict": True}}
        request = urllib.request.Request(
            f"{self.url}/chat/completions", json.dumps(body).encode(),
            {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.load(response)
            choice, usage = data["choices"][0], data.get("usage", {})
        except (OSError, ValueError, LookupError) as error:
            raise ModelUnavailable(type(error).__name__) from error
        if choice.get("finish_reason") != "stop":
            raise ModelUnavailable(f"stopped: {choice.get('finish_reason')}")
        return Reply(choice["message"]["content"], usage.get("prompt_tokens", 0),
                     usage.get("completion_tokens", 0))
# endregion
