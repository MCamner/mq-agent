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
