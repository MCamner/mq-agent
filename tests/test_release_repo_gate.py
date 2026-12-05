"""Release-check runs the repository's own gate when it has one.

The planned check let a local model choose the commands: it ran `flake8` in a
repo that lints with ruff, searched for packaging files with patterns that
matched nothing, and called `pytest` outside the project environment. Six of
the seven MQ repos ship `release-check.sh`, the canonical read-only
releasability check behind the `repo_release_check.v1` contract that
`stack release --preflight` already consumes. When it exists, its verdict is
the answer; nothing is planned and no model judges the result.
"""
from __future__ import annotations

import json
import stat
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mq_agent.agents.release_agent import ReleaseAgent


def _gate(repo: Path, status: str, blockers: list[str] | None = None) -> Path:
    script = repo / "release-check.sh"
    payload = json.dumps({
        "schema": "repo_release_check.v1", "repo": "fixture", "status": status,
        "blockers": blockers or [], "warnings": [], "evidence": {},
    })
    script.write_text(f"#!/usr/bin/env bash\ntouch \"$0.ran\"\necho '{payload}'\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return repo / "release-check.sh.ran"


@pytest.fixture()
def agent(monkeypatch) -> ReleaseAgent:
    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(
        "mq_agent.core.planner.Planner.create_plan",
        lambda *a, **k: pytest.fail("planned although the repo has its own gate"),
    )
    monkeypatch.setattr(
        "mq_agent.core.verification.Verifier.verify",
        lambda *a, **k: pytest.fail("a model judged the repo's own verdict"),
    )
    return ReleaseAgent(client=MagicMock())


def test_a_ready_gate_is_ready(agent, tmp_path) -> None:
    ran = _gate(tmp_path, "READY")

    result = agent.run_check(str(tmp_path), dry_run=False, approve=True)

    assert ran.exists()
    assert result["gate"] == "release-check.sh"
    assert result["checked"] is True
    assert result["ready"] is True
    assert [s["status"] for s in result["steps"]] == ["success"]


def test_a_blocked_gate_reports_its_blockers(agent, tmp_path) -> None:
    _gate(tmp_path, "BLOCKED", ["CHANGELOG has no section for 1.2.3"])

    result = agent.run_check(str(tmp_path), dry_run=False, approve=True)

    assert result["checked"] is True
    assert result["ready"] is False
    step = result["steps"][0]
    assert step["status"] == "failed"
    assert "CHANGELOG has no section for 1.2.3" in step["error"]
    assert result["verification"]["failures"]


@pytest.mark.parametrize("approve", [False, True])
def test_a_dry_run_does_not_run_the_gate(agent, tmp_path, approve) -> None:
    ran = _gate(tmp_path, "READY")

    result = agent.run_check(str(tmp_path), dry_run=True, approve=approve)

    assert not ran.exists()
    assert result["checked"] is False
    assert result["ready"] is False
    assert [s["status"] for s in result["steps"]] == ["skipped"]


def test_the_gate_needs_no_approve(agent, tmp_path) -> None:
    # --approve means "allow write operations". The gate is read-only by
    # contract — all seven MQ gates left their worktrees untouched when run —
    # so requiring it kept the TUI's release check from ever checking.
    ran = _gate(tmp_path, "READY")

    result = agent.run_check(str(tmp_path), dry_run=False, approve=False)

    assert ran.exists()
    assert result["checked"] is True
    assert result["ready"] is True


# The gate path calls no model, yet release-check probed Ollama first and
# exited "Ollama is not reachable" when it was down: the TUI's release check
# failed for a verdict that only needed ./release-check.sh. The probe now
# runs only when the check will be planned.
def _ollama_down(monkeypatch, tmp_path) -> None:
    def _down(self):
        raise OSError("Ollama is not reachable at http://127.0.0.1:11434 (refused)")

    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(tmp_path / "e.jsonl"))
    monkeypatch.setenv("MQ_AGENT_ROUTE_OUTCOMES", str(tmp_path / "r.jsonl"))
    monkeypatch.setattr("mq_agent.core.local_llm.OllamaClient.probe", _down)


def test_a_gate_runs_while_ollama_is_down(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner

    from mq_agent.main import app

    repo = tmp_path / "repo"
    repo.mkdir()
    ran = _gate(repo, "READY")
    _ollama_down(monkeypatch, tmp_path)

    result = CliRunner().invoke(app, ["release-check", str(repo), "--no-dry-run", "--json"])

    assert result.exit_code == 0, result.output
    assert ran.exists()
    assert json.loads(result.output)["ready"] is True


def test_a_planned_check_still_needs_ollama(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner

    from mq_agent.main import app

    repo = tmp_path / "repo"
    repo.mkdir()
    _ollama_down(monkeypatch, tmp_path)

    result = CliRunner().invoke(app, ["release-check", str(repo), "--no-dry-run"])

    assert result.exit_code == 1
    assert "Ollama is not reachable" in result.output


# The execution record's `model` names the model a run was carried out with,
# and an entrypoint that calls none leaves it out. A gated release check calls
# no model, yet the record named the configured one.
def _records(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_a_gated_check_records_no_model(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner

    from mq_agent.main import app

    repo = tmp_path / "repo"
    repo.mkdir()
    _gate(repo, "READY")
    _ollama_down(monkeypatch, tmp_path)

    result = CliRunner().invoke(app, ["release-check", str(repo), "--no-dry-run", "--json"])

    assert result.exit_code == 0, result.output
    [record] = _records(tmp_path / "e.jsonl")
    assert "model" not in record


def test_a_planned_check_records_its_model(tmp_path, monkeypatch) -> None:
    from typer.testing import CliRunner

    from mq_agent.main import app

    repo = tmp_path / "repo"
    repo.mkdir()
    _ollama_down(monkeypatch, tmp_path)
    monkeypatch.setattr("mq_agent.core.local_llm.OllamaClient.probe", lambda self: None)
    monkeypatch.setenv("MQ_AGENT_MODEL", "qwen-record-test")
    monkeypatch.setattr(
        ReleaseAgent, "run_check",
        lambda *a, **k: {"steps": [], "checked": True, "ready": True, "verification": {}},
    )

    result = CliRunner().invoke(app, ["release-check", str(repo), "--no-dry-run", "--json"])

    assert result.exit_code == 0, result.output
    [record] = _records(tmp_path / "e.jsonl")
    assert record["model"] == "qwen-record-test"
