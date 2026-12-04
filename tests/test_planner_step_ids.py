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


# qwen3.5:9b writes `"for_each": {}` on steps whose target is named in args
# (read_file CHANGELOG.md, run_command pytest) — five such steps in one of five
# live release plans. The executor treats any dict as a dependency declaration
# and failed the step with "for_each needs an integer 'step'", which halted the
# whole execute-mode run. An empty object declares nothing; it is no dependency.
@pytest.mark.parametrize("empty", [{}, None])
def test_an_empty_for_each_is_no_dependency(monkeypatch, empty) -> None:
    plan = _plan(monkeypatch, [
        {"id": "log", "description": "c", "tool": "read_file",
         "args": {"path": "CHANGELOG.md"}, "for_each": empty},
    ])
    assert plan[0].for_each is None


def test_a_partial_for_each_is_still_reported(monkeypatch) -> None:
    # Only the empty object is read as "none": half a declaration is a defect
    # the executor must keep reporting, not something to drop quietly.
    plan = _plan(monkeypatch, [
        {"id": "py", "description": "f", "tool": "find_files", "args": {}},
        {"id": "read", "description": "r", "tool": "read_file", "args": {},
         "for_each": {"step": "py"}},
    ])
    assert plan[1].for_each == {"step": 0}


# qwen3.5:9b put `"for_each": {"step": "<list step>", "as": "path"}` on
# `run_command pytest`. run_command takes no `path`, so the executor failed the
# step with invalid-tool-arguments and an execute-mode release check stopped
# there. The declaration binds to nothing, and the step's own args are already
# a complete call: what runs is exactly what args say, once.
def test_a_for_each_the_tool_cannot_bind_is_dropped_from_a_complete_call(monkeypatch) -> None:
    plan = _plan(monkeypatch, [
        {"id": "tests", "description": "f", "tool": "find_files", "args": {"pattern": "test_*.py"}},
        {"id": "run", "description": "r", "tool": "run_command",
         "args": {"command": "pytest"}, "for_each": {"step": "tests", "as": "path"}},
    ])
    assert plan[1].for_each is None
    assert plan[1].args == {"command": "pytest"}


def test_a_for_each_the_tool_cannot_bind_is_kept_on_an_incomplete_call(monkeypatch) -> None:
    # Without its command the step is not a call at all; dropping the
    # declaration would hide that. The executor reports it.
    plan = _plan(monkeypatch, [
        {"id": "tests", "description": "f", "tool": "find_files", "args": {}},
        {"id": "run", "description": "r", "tool": "run_command",
         "args": {}, "for_each": {"step": "tests", "as": "path"}},
    ])
    assert plan[1].for_each == {"step": 0, "as": "path"}


def test_a_bindable_for_each_is_kept_even_when_args_are_complete(monkeypatch) -> None:
    plan = _plan(monkeypatch, [
        {"id": "py", "description": "f", "tool": "find_files", "args": {}},
        {"id": "read", "description": "r", "tool": "read_file",
         "args": {"path": "README.md"}, "for_each": {"step": "py", "as": "path"}},
    ])
    assert plan[1].for_each == {"step": 0, "as": "path"}
