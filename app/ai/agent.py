"""A small agent loop with a tool allowlist, budgets and approval gates."""
import json
from collections.abc import Callable
from dataclasses import dataclass, field


# region: tool
@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    run: Callable[..., object]
    needs_approval: bool = False


@dataclass
class Call:
    id: str
    name: str
    arguments: dict


@dataclass
class Step:
    """What the model returned this turn: final text, tool calls, or both."""
    text: str = ""
    calls: list[Call] = field(default_factory=list)
    raw: object = None  # the provider's own message, replayed unchanged
# endregion


# region: loop
@dataclass
class Outcome:
    text: str
    status: str  # done, step_limit
    trace: list[dict]


def run_agent(next_step: Callable[[list[dict]], Step], tools: list[Tool],
              task: str, *, approve: Callable[[Call], bool],
              max_steps: int = 8) -> Outcome:
    registry = {tool.name: tool for tool in tools}
    history: list[dict] = [{"role": "user", "content": task}]
    trace: list[dict] = []
    for _ in range(max_steps):
        step = next_step(history)
        history.append({"role": "assistant", "raw": step.raw})
        if not step.calls:
            return Outcome(step.text, "done", trace)
        results = []
        for call in step.calls:
            content, ok = execute(registry, call, approve)
            trace.append({"tool": call.name, "arguments": call.arguments,
                          "ok": ok, "result": content[:200]})
            results.append({"id": call.id, "content": content, "ok": ok})
        history.append({"role": "tool", "results": results})
    return Outcome("Stopped: step limit reached.", "step_limit", trace)


def execute(registry: dict[str, Tool], call: Call,
            approve: Callable[[Call], bool]) -> tuple[str, bool]:
    tool = registry.get(call.name)
    if tool is None:
        return f"Unknown tool: {call.name}", False
    if tool.needs_approval and not approve(call):
        return "A person declined this action. Do not retry it.", False
    try:
        return json.dumps(tool.run(**call.arguments), default=str), True
    except Exception as error:  # noqa: BLE001  (sent back to the model)
        return f"{type(error).__name__}: {error}", False
# endregion
