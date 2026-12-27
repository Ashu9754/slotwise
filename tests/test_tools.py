import json
from types import SimpleNamespace

import pytest

from tools.triage import triage

LOG = "collected 70 items\nE   assert 409 == 201\nFAILED tests/test_api.py"


def replying(answer, code=0):
    calls = []

    def run(command, **options):
        calls.append((command, options))
        return SimpleNamespace(returncode=code, stdout=json.dumps(answer))
    run.calls = calls
    return run


def finding(evidence):
    return {"is_error": False, "structured_output": {
        "cause": "code", "summary": "Seat conflict", "evidence": evidence}}


def test_finding_keeps_only_real_quotes():
    run = replying(finding(["E   assert 409 == 201", "made up line"]))
    assert triage(LOG, run)["evidence"] == ["E   assert 409 == 201"]
    command, _ = run.calls[0]
    allowed = command[command.index("--allowedTools") + 1]
    assert not {"Edit", "Write", "Bash"} & set(allowed.split(","))


@pytest.mark.parametrize("answer, code", [
    (finding(["made up line"]), 0),
    ({"is_error": True, "result": "rate limit"}, 0),
    ({"is_error": False, "result": "no structure"}, 0),
    (finding(["E   assert 409 == 201"]), 1),
])
def test_unreliable_answers_are_dropped(answer, code):
    assert triage(LOG, replying(answer, code)) is None
