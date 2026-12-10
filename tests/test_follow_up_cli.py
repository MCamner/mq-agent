"""`mq-agent follow-up` CLI against an isolated store and a fake observer."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mq_agent import follow_up_cli
from mq_agent.follow_up import FollowUp, Observation, Outcome
from mq_agent.follow_up_cycle import Probe
from mq_agent.main import app

SHA = "a" * 40
runner = CliRunner()


class QueuedObserver:
    calls = 0

    def probe(self, job: FollowUp, now: datetime) -> Probe:
        QueuedObserver.calls += 1
        return Probe(
            Observation(
                repo=job.target.repo,
                pull_request=job.target.pull_request,
                head_sha=job.target.head_sha,
                observed_at=now,
                outcome=Outcome.QUEUED,
            )
        )


@pytest.fixture
def root(tmp_path: Path, monkeypatch) -> Path:
    path = tmp_path / "fu"
    monkeypatch.setenv("MQ_FOLLOW_UP_ROOT", str(path))
    monkeypatch.setattr(follow_up_cli, "_observer", lambda: QueuedObserver())
    monkeypatch.setattr(follow_up_cli, "_owner", lambda: "operator-1")
    QueuedObserver.calls = 0
    return path


def invoke(*args: str):
    return runner.invoke(app, ["follow-up", *args])


def create(*extra: str):
    return invoke(
        "create", "--repo", "MCamner/mq-agent", "--pr", "7", "--head", SHA,
        "--task-id", "fu-1", *extra,
    )


def test_create_list_show(root):
    result = create("--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["state"] == "watching" and data["schema"] == "mq.follow-up.v1"
    assert (root / "tasks" / "fu-1.json").is_file()

    listing = invoke("list", "--json")
    assert [row["task_id"] for row in json.loads(listing.output)] == ["fu-1"]

    shown = invoke("show", "fu-1")
    assert shown.exit_code == 0
    assert "watching" in shown.output and "MCamner/mq-agent#7" in shown.output


def test_create_refuses_bad_input_without_writing(root):
    result = invoke("create", "--repo", "not a repo", "--pr", "7", "--head", SHA)
    assert result.exit_code == 2
    assert not (root / "tasks").exists() or not any((root / "tasks").iterdir())
    result = create("--hours", "500")
    assert result.exit_code == 2


def test_run_observes_then_restart_is_not_due(root):
    create()
    first = invoke("run", "--json")
    assert first.exit_code == 0, first.output
    assert json.loads(first.output)["observations"] == 1
    again = invoke("run", "--json")
    assert json.loads(again.output)["observations"] == 0
    assert QueuedObserver.calls == 1


def test_pause_resume_cancel_and_stop_reason_is_shown(root):
    create()
    assert invoke("pause", "fu-1").exit_code == 0
    assert invoke("run").exit_code == 0
    assert QueuedObserver.calls == 0
    assert invoke("resume", "fu-1").exit_code == 0
    assert invoke("cancel", "fu-1").exit_code == 0
    shown = invoke("show", "fu-1", "--json")
    data = json.loads(shown.output)
    assert data["record"]["state"] == "cancelled"
    assert data["last_reason"] == "operator_cancel"
    # Terminal: no reopening.
    assert invoke("resume", "fu-1").exit_code == 2


def test_wrong_owner_is_refused(root, monkeypatch):
    create()
    result = invoke("pause", "fu-1", "--owner", "someone-else")
    assert result.exit_code == 2
    assert "belongs to owner" in result.output


def test_corrupt_record_is_reported_and_run_exits_nonzero(root):
    create()
    (root / "tasks" / "fu-1.json").write_text("{broken")
    shown = invoke("show", "fu-1")
    assert shown.exit_code == 2 and "unavailable" in shown.output
    ran = invoke("run")
    assert ran.exit_code == 1
    assert (root / "tasks" / "fu-1.json").read_text() == "{broken"


def test_default_budget_covers_the_deadline_at_the_polling_cadence(root):
    data = json.loads(create("--hours", "24", "--json").output)
    assert data["max_checks"] >= 24 * 3600 // 120


def test_errors_go_to_stderr_and_bad_gh_shape_is_handled(root, monkeypatch):
    result = runner.invoke(app, ["follow-up", "show", "missing", "--json"])
    assert result.exit_code == 2
    assert result.stdout == "" and "no such follow-up" in result.stderr

    class Odd:
        def get(self, endpoint):
            return {"unexpected": True}

    monkeypatch.setattr(follow_up_cli, "GhCli", lambda: Odd())
    result = invoke("create", "--repo", "MCamner/mq-agent", "--pr", "7")
    assert result.exit_code == 2
    assert "unexpected" in result.stderr or "head" in result.stderr
