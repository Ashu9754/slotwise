"""Connect the agent loop to Claude's tool use."""
from collections.abc import Callable

from app.ai.agent import Call, Step, Tool
from app.ai.llm import ModelUnavailable


# region: adapter
def claude_step(client, tools: list[Tool], *, system: str,
                model: str = "claude-opus-5-6") -> Callable[[list[dict]], Step]:
    specs = [{"name": t.name, "description": t.description, "strict": True,
              "input_schema": t.parameters} for t in tools]

    def next_step(history: list[dict]) -> Step:
        response = client.messages.create(
            model=model, max_tokens=8000, system=system, tools=specs,
            messages=[to_message(entry) for entry in history])
        if response.stop_reason not in ("end_turn", "tool_use"):
            raise ModelUnavailable(f"stopped: {response.stop_reason}")
        return Step(
            text="".join(b.text for b in response.content if b.type == "text"),
            calls=[Call(b.id, b.name, b.input) for b in response.content
                   if b.type == "tool_use"],
            raw=response.content)
    return next_step


def to_message(entry: dict) -> dict:
    if entry["role"] == "user":
        return entry
    if entry["role"] == "assistant":
        return {"role": "assistant", "content": entry["raw"]}
    return {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": r["id"], "content": r["content"],
         "is_error": not r["ok"]} for r in entry["results"]]}
# endregion
