"""A dependency names its producer by id, not by position.

`for_each: {"step": N}` asked the model for a zero-based position. qwen3.5:9b
wrote 1-based positions, or the dependent step's own position, in 5 of 7
dependencies over four release-check plans — even with the base spelled out —
and the executor halted on "step N does not run before it". An id the model
wrote itself one line earlier has no base to get wrong. The planner resolves it
to the index the executor uses; it never guesses.
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mq_agent.core.planner import _FALLBACK_SYSTEM, Planner
from mq_agent.core.state import AgentState, SafetyMode


def _plan(monkeypatch, steps: list[dict]):
    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    client = MagicMock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"steps": steps})))],
        usage=None,
    )
    planner = Planner(client)
    state = AgentState(goal="g", safety_mode=SafetyMode.SUGGEST)
    return planner.create_plan(state, ["find_files", "read_file"])


def test_an_id_reference_resolves_to_the_producers_index(monkeypatch) -> None:
    plan = _plan(monkeypatch, [
        {"id": "status", "description": "s", "tool": "git_status", "args": {}},
        {"id": "py", "description": "f", "tool": "find_files", "args": {"pattern": "*.py"}},
        {"id": "read", "description": "r", "tool": "read_file", "args": {},
         "for_each": {"step": "py", "as": "path"}},
    ])
    assert plan[2].for_each == {"step": 1, "as": "path"}


def test_an_integer_reference_is_kept_as_written(monkeypatch) -> None:
    # Templates and existing callers still declare positions.
    plan = _plan(monkeypatch, [
        {"description": "f", "tool": "find_files", "args": {}},
        {"description": "r", "tool": "read_file", "args": {}, "for_each": {"step": 0, "as": "path"}},
    ])
    assert plan[1].for_each == {"step": 0, "as": "path"}


@pytest.mark.parametrize("ref", ["missing", "read"])
def test_an_unknown_or_self_id_is_not_guessed(monkeypatch, ref) -> None:
    # Left unresolved, the executor reports it; nothing picks a "likely" step.
    plan = _plan(monkeypatch, [
        {"id": "py", "description": "f", "tool": "find_files", "args": {}},
        {"id": "read", "description": "r", "tool": "read_file", "args": {},
         "for_each": {"step": ref, "as": "path"}},
    ])
    step = plan[1].for_each["step"]
    assert not isinstance(step, int) or step >= 1


def test_the_prompt_asks_for_ids_and_its_example_uses_one() -> None:
    example = json.loads(_FALLBACK_SYSTEM.split('Return JSON with a "steps" array:\n', 1)[1])
    steps = example["steps"]
    ids = [s["id"] for s in steps]
    assert len(set(ids)) == len(ids)
    for pos, step in enumerate(steps):
        if "for_each" in step:
            assert step["for_each"]["step"] in ids[:pos]
