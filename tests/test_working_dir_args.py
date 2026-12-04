"""Planned tool calls act on the agent's target repository, not the process cwd.

`mq-agent release-check <repo>` put the repo in `state.working_dir`, but that
only reached the planner as context. The model wrote `git_status` with no
args, or `read_file` of "README.md", and every tool resolved "." against the
directory mq-agent was started from: a live check of a clean atlas-one clone
reported mq-agent's own modified files. The executor now resolves path
arguments against the working directory.
"""
from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from mq_agent.core.executor import Executor
from mq_agent.core.safety import SafetyGate
from mq_agent.core.state import AgentState, PlanStep, SafetyMode, StepStatus


def _run(working_dir: str, tool: str, fn, args: dict) -> dict:
    seen: dict = {}

    def spy(**kwargs):
        seen.update(kwargs)
        return "ok"

    spy.__signature__ = inspect.signature(fn)  # type: ignore[attr-defined]
    state = AgentState(goal="g", safety_mode=SafetyMode.EXECUTE, working_dir=working_dir)
    state.plan = [PlanStep(index=0, description="d", tool=tool, args=args)]
    Executor(SafetyGate(SafetyMode.EXECUTE), {tool: spy}).run_plan(state)
    assert state.plan[0].status is StepStatus.SUCCESS, state.plan[0].error
    return seen


def _git_status(path: str = ".") -> str: return ""
def _read_file(path: str = "", file_path: str = "") -> str: return ""
def _run_command(command: str, cwd: str = ".", timeout: int = 120) -> str: return ""
def _models(path: str | None = None) -> str: return ""


def test_a_defaulted_path_is_the_target(tmp_path) -> None:
    assert _run(str(tmp_path), "git_status", _git_status, {}) == {"path": str(tmp_path)}


@pytest.mark.parametrize("given", [".", "./"])
def test_dot_is_the_target(tmp_path, given) -> None:
    assert _run(str(tmp_path), "git_status", _git_status, {"path": given})["path"] == str(tmp_path)


def test_a_relative_file_is_inside_the_target(tmp_path) -> None:
    seen = _run(str(tmp_path), "read_file", _read_file, {"path": "README.md"})
    assert seen == {"path": str(tmp_path / "README.md")}


def test_a_command_runs_in_the_target(tmp_path) -> None:
    seen = _run(str(tmp_path), "run_command", _run_command, {"command": "pytest"})
    assert seen == {"command": "pytest", "cwd": str(tmp_path)}


def test_an_absolute_path_is_kept(tmp_path) -> None:
    seen = _run(str(tmp_path), "read_file", _read_file, {"path": "/etc/hosts"})
    assert seen == {"path": "/etc/hosts"}


def test_a_relative_working_dir_is_made_absolute(tmp_path, monkeypatch) -> None:
    (tmp_path / "repo").mkdir()
    monkeypatch.chdir(tmp_path)
    assert _run("repo", "git_status", _git_status, {}) == {"path": str((tmp_path / "repo").resolve())}


def test_the_default_working_dir_changes_nothing() -> None:
    assert _run(".", "git_status", _git_status, {}) == {}
    assert _run(".", "read_file", _read_file, {"path": "README.md"}) == {"path": "README.md"}


def test_a_path_without_a_repo_meaning_is_left_alone(tmp_path) -> None:
    # models_* take a config path defaulting to None, not a repo location.
    assert _run(str(tmp_path), "models_current", _models, {}) == {}
    assert _run(str(tmp_path), "models_current", _models, {"path": "m.toml"}) == {"path": "m.toml"}


def test_release_check_inspects_the_repo_it_was_given(tmp_path, monkeypatch) -> None:
    from unittest.mock import MagicMock

    from mq_agent.agents.release_agent import ReleaseAgent
    from mq_agent.tools import TOOL_REGISTRY

    seen: dict = {}

    def git_status(path: str = ".") -> str:
        seen["path"] = path
        return "Clean working tree"

    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.setitem(TOOL_REGISTRY, "git_status", git_status)
    monkeypatch.setattr(
        "mq_agent.core.planner.Planner.create_plan",
        lambda self, state, tools: [PlanStep(index=0, description="s", tool="git_status")],
    )
    monkeypatch.setattr(
        "mq_agent.core.verification.Verifier.verify",
        lambda self, step: (True, ""),
    )

    ReleaseAgent(client=MagicMock()).run_check(str(tmp_path), dry_run=False, approve=True)

    assert Path(seen["path"]) == tmp_path


def test_a_parent_reference_stays_a_parent(tmp_path) -> None:
    (tmp_path / "repo").mkdir()
    seen = _run(str(tmp_path / "repo"), "read_file", _read_file, {"path": "../x.md"})
    assert seen == {"path": str(tmp_path / "x.md")}
