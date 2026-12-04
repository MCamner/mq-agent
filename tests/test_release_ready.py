"""`ready` must mean the release was checked and passed.

`run_check` took `ready` straight from `Verifier.verify_plan`, which counts a
skipped step as passed and has nothing to say about a dry run. The default
`release-check` runs in suggest mode, where every step is skipped, so the TUI
printed "Ready to release" over a table of eight skipped checks: a verdict
about a repository nothing had looked at.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from mq_agent.agents.release_agent import ReleaseAgent
from mq_agent.core.state import PlanStep, StepStatus
from mq_agent.tools import TOOL_REGISTRY


@pytest.fixture(autouse=True)
def _repo_without_a_gate(tmp_path, monkeypatch) -> None:
    # These tests cover the planned path, which runs only for a repository with
    # no release-check.sh of its own; the mq-agent checkout has one.
    monkeypatch.chdir(tmp_path)


@pytest.fixture()
def agent(monkeypatch) -> ReleaseAgent:
    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(
        "mq_agent.core.planner.Planner.create_plan",
        lambda self, state, tools: [
            PlanStep(index=0, description="git status", tool="git_status"),
            PlanStep(index=1, description="list files", tool="list_files"),
        ],
    )
    # The verifier's model call is not under test; a step that ran is accepted.
    monkeypatch.setattr(
        "mq_agent.core.verification.Verifier.verify",
        lambda self, step: (step.status != StepStatus.FAILED, ""),
    )
    return ReleaseAgent(client=MagicMock())


def test_suggest_mode_is_not_ready(agent) -> None:
    result = agent.run_check(".", dry_run=True, approve=False)

    assert {s["status"] for s in result["steps"]} == {"skipped"}
    assert result["checked"] is False
    assert result["ready"] is False


def test_an_approved_dry_run_is_not_ready(agent) -> None:
    # Every step "succeeds" as "[dry-run] Would call ...": still nothing checked.
    result = agent.run_check(".", dry_run=True, approve=True)

    assert {s["status"] for s in result["steps"]} == {"success"}
    assert result["checked"] is False
    assert result["ready"] is False


def test_an_executed_passing_check_is_ready(agent, monkeypatch) -> None:
    monkeypatch.setitem(
        TOOL_REGISTRY, "git_status", lambda **k: "clean",
    )
    monkeypatch.setitem(
        TOOL_REGISTRY, "list_files", lambda **k: "README.md",
    )
    result = agent.run_check(".", dry_run=False, approve=True)

    assert result["checked"] is True
    assert result["ready"] is True


def test_a_partly_skipped_executed_check_is_not_ready(agent, monkeypatch) -> None:
    from mq_agent.core.safety import SafetyGate

    real_check = SafetyGate.check
    monkeypatch.setattr(
        SafetyGate, "check",
        lambda self, step: (False, "blocked") if step.index == 1 else real_check(self, step),
    )
    monkeypatch.setitem(
        TOOL_REGISTRY, "git_status", lambda **k: "clean",
    )
    result = agent.run_check(".", dry_run=False, approve=True)

    assert result["checked"] is True
    assert result["ready"] is False


# `--dry-run` defaulted to True with no way to turn it off, so release-check
# could never execute a step from the command line and always ended "Not
# checked". `--no-dry-run` reaches run_check; `--approve` is still what moves
# it out of suggest mode.
@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], {"dry_run": True, "approve": False}),
        (["--no-dry-run"], {"dry_run": False, "approve": False}),
        (["--no-dry-run", "--approve"], {"dry_run": False, "approve": True}),
    ],
)
def test_cli_passes_dry_run_choice_to_run_check(tmp_path, monkeypatch, argv, expected) -> None:
    import json

    from typer.testing import CliRunner

    from mq_agent.main import app

    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(tmp_path / "e.jsonl"))
    monkeypatch.setenv("MQ_AGENT_ROUTE_OUTCOMES", str(tmp_path / "r.jsonl"))
    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr("mq_agent.core.local_llm.OllamaClient.probe", lambda self: None)
    seen: dict = {}

    def _run_check(self, path, dry_run, approve):
        seen.update(dry_run=dry_run, approve=approve)
        return {"steps": [], "checked": False, "ready": False, "dry_run": dry_run}

    monkeypatch.setattr(ReleaseAgent, "run_check", _run_check)

    result = CliRunner().invoke(app, ["release-check", ".", "--json", *argv])

    assert result.exit_code == 0, result.output
    assert seen == expected
    assert json.loads(result.output)["dry_run"] is expected["dry_run"]


# The planner wrote `run_command pytest` without a timeout, so it ran under
# run_command's 120 s default and the release check could never pass a suite
# that takes minutes. Release-check raises its own commands to a floor; the
# global default, used by every other agent, is left alone.
@pytest.mark.parametrize(("planned", "expected"), [(None, 900), (60, 900), (1800, 1800)])
def test_release_commands_get_a_suite_length_timeout(monkeypatch, planned, expected) -> None:
    from mq_agent.agents import release_agent

    args = {"command": "pytest"}
    if planned is not None:
        args["timeout"] = planned
    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(
        "mq_agent.core.planner.Planner.create_plan",
        lambda self, state, tools: [
            PlanStep(index=0, description="tests", tool="run_command", args=dict(args)),
        ],
    )
    monkeypatch.setattr(
        "mq_agent.core.verification.Verifier.verify",
        lambda self, step: (step.status != StepStatus.FAILED, ""),
    )
    seen: dict = {}
    monkeypatch.setitem(
        TOOL_REGISTRY, "run_command", lambda **k: seen.update(k) or "ok",
    )

    ReleaseAgent(client=MagicMock()).run_check(".", dry_run=False, approve=True)

    assert release_agent.RELEASE_COMMAND_TIMEOUT == 900
    assert seen["timeout"] == expected


def test_release_check_may_search_recursively(monkeypatch) -> None:
    # Only list_files was allowed, and it does not recurse: "test_*.py" from the
    # repo root found nothing while find_files finds every test. Every other
    # agent that looks for files already has find_files.
    seen: list = []

    def _plan(self, state, tools):
        seen.extend(tools)
        return []

    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr("mq_agent.core.planner.Planner.create_plan", _plan)

    ReleaseAgent(client=MagicMock()).run_check(".", dry_run=True, approve=False)

    assert "find_files" in seen


# The executor stops at the first failed step outside read-only mode, to keep a
# failed write from cascading. A release check is a list of independent checks:
# stopping at the first one left every later check unrun, so a single bad step
# hid whether the tests, changelog or tree were fine. Release-check runs every
# step; a step that depends on the failed one still reports it.
def test_a_failed_check_does_not_stop_the_others(agent, monkeypatch) -> None:
    def _fail(**k):
        raise RuntimeError("git broke")

    monkeypatch.setitem(TOOL_REGISTRY, "git_status", _fail)
    monkeypatch.setitem(TOOL_REGISTRY, "list_files", lambda **k: "README.md")

    result = agent.run_check(".", dry_run=False, approve=True)

    assert [s["status"] for s in result["steps"]] == ["failed", "success"]
    assert result["checked"] is True
    assert result["ready"] is False


def test_the_executor_still_stops_by_default() -> None:
    from mq_agent.core.executor import Executor
    from mq_agent.core.safety import SafetyGate
    from mq_agent.core.state import AgentState, SafetyMode

    def _fail(**k):
        raise RuntimeError("broke")

    state = AgentState(goal="g", safety_mode=SafetyMode.EXECUTE)
    state.plan = [
        PlanStep(index=0, description="a", tool="fail"),
        PlanStep(index=1, description="b", tool="ok"),
    ]
    tools = {"fail": _fail, "ok": lambda: "fine"}

    Executor(SafetyGate(SafetyMode.EXECUTE), tools).run_plan(state)

    assert [s.status for s in state.plan] == [StepStatus.FAILED, StepStatus.PENDING]
