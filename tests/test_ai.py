import json

import pytest

from app.ai.agent import Call, Step, Tool, run_agent
from app.ai.answers import answer
from app.ai.evals import agreement, recall_at, reciprocal_rank, sign_test, wilson
from app.ai.follow_up import draft_follow_up
from app.ai.llm import FakeLLM, ModelUnavailable
from app.ai.retrieval import Index, chunk_markdown

FACTS = {"name": "Asha", "slot": "Evening Yoga", "came": 5, "held": 8}


# region: fallback
def test_note_comes_from_the_model_when_it_can():
    llm = FakeLLM([json.dumps({"text": "Hello Asha.", "needs_call": True})])
    note, source = draft_follow_up(llm, FACTS)
    assert (note.needs_call, source) == (True, "model")


@pytest.mark.parametrize("bad", [
    ModelUnavailable("status 529"),          # provider overloaded
    '{"text": "cut off he',                  # truncated output
    '{"text": "ok"}',                        # field missing
    json.dumps({"text": "x" * 900, "needs_call": False}),  # breaks our limit
])
def test_note_falls_back_to_a_template(bad):
    note, source = draft_follow_up(FakeLLM([bad]), FACTS)
    assert source == "template"
    assert note.text.startswith("Hello Asha, you came to 5 of the last 8")
# endregion


@pytest.fixture
def index():
    mine = chunk_markdown("help", "# Refunds\nFull refund within seven days.", 1)
    theirs = chunk_markdown("secret", "# Refunds\nRefund code is 9911.", 2)
    return Index(mine + theirs)


# region: rag-test
def test_answers_cite_their_source(index):
    llm = FakeLLM(["You get a full refund within seven days [1]."])
    result = answer(llm, index, "Can I get a refund?", org_id=1)
    assert result.status == "answered"
    assert [c.source for c in result.sources] == ["help"]


def test_other_businesses_never_reach_the_prompt(index):
    llm = FakeLLM(["NOT_FOUND"])
    answer(llm, index, "What is the refund code?", org_id=1)
    assert "9911" not in llm.calls[0]["prompt"]


@pytest.mark.parametrize("reply, status", [
    ("Refunds take a year.", "unverified"),        # no citation
    ("Refunds take a year [7].", "unverified"),    # cites a passage we never sent
    ("NOT_FOUND", "not_found"),
    (ModelUnavailable("timeout"), "unavailable"),
])
def test_weak_answers_are_not_shown(index, reply, status):
    result = answer(FakeLLM([reply]), index, "refund?", org_id=1)
    assert result.status == status
    assert "a year" not in result.text
# endregion


# region: agent-test
def scripted(*steps):
    queue = list(steps)
    return lambda history: queue.pop(0)


def send(sent):
    return Tool("send_message", "Send an SMS", {}, needs_approval=True,
                run=lambda to: sent.append(to) or "sent")


def test_declined_action_never_runs():
    sent = []
    steps = scripted(Step(calls=[Call("1", "send_message", {"to": "+91"})]),
                     Step(text="Understood, I did not send it."))
    result = run_agent(steps, [send(sent)], "Text Asha", approve=lambda call: False)
    assert sent == [] and result.status == "done"
    assert result.trace[0]["ok"] is False


def test_loop_stops_at_the_step_limit():
    look = Tool("look", "Look again", {}, run=lambda: "nothing new")
    forever = lambda history: Step(calls=[Call("1", "look", {})])
    result = run_agent(forever, [look], "go", approve=lambda c: True, max_steps=4)
    assert (result.status, len(result.trace)) == ("step_limit", 4)


def test_unknown_tools_and_crashes_go_back_to_the_model():
    broken = Tool("broken", "", {}, run=lambda: 1 / 0)
    steps = scripted(Step(calls=[Call("1", "rm_rf", {}), Call("2", "broken", {})]),
                     Step(text="done"))
    result = run_agent(steps, [broken], "go", approve=lambda c: True)
    assert [t["ok"] for t in result.trace] == [False, False]
    assert "ZeroDivisionError" in result.trace[1]["result"]
# endregion


def test_metrics():
    assert recall_at(2, ["a", "b", "c"], {"b", "c"}) == 0.5
    assert reciprocal_rank(["a", "b"], {"b"}) == 0.5
    low, high = wilson(18, 20)
    assert (round(low, 2), round(high, 2)) == (0.70, 0.97)
    assert sign_test([False] * 8 + [True], [True] * 8 + [False])[:2] == (8, 1)
    assert agreement([True, False], [True, False]) == 1
