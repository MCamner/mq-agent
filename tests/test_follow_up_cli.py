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
from mq_agent.follow_up_delivery import enabled_channels
from mq_agent.follow_up_report import Channel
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


class PassingObserver:
    def probe(self, job: FollowUp, now: datetime) -> Probe:
        return Probe(
            Observation.model_validate(
                {
                    "repo": job.target.repo,
                    "pull_request": job.target.pull_request,
                    "head_sha": job.target.head_sha,
                    "observed_at": now,
                    "outcome": "checks_passed",
                    "requirements_complete": True,
                    "required_checks": ["test"],
                    "checks": [{"name": "test", "sha": SHA, "result": "passed",
                                "run_id": 9, "completed_at": now}],
                }
            )
        )


class RecordingNotifier:
    channel = Channel.MACOS_NOTIFICATION
    sent: list[str] = []

    def send(self, report) -> None:
        RecordingNotifier.sent.append(report.report_id)


@pytest.fixture
def finishing(root, monkeypatch):
    monkeypatch.setattr(follow_up_cli, "_observer", lambda: PassingObserver())
    RecordingNotifier.sent = []
    monkeypatch.setattr(
        follow_up_cli,
        "default_notifiers",
        lambda store: {c: RecordingNotifier() for c in enabled_channels(store)},
    )
    return root


def test_notify_is_opt_in_and_run_delivers_once(finishing):
    status = json.loads(invoke("notify", "status", "--json").output)
    assert status == {"macos_notification": None}
    assert invoke("notify", "enable", "macos_notification").exit_code == 0
    create()
    ran = json.loads(invoke("run", "--json").output)
    assert ran["deliveries"]["attempted"] == 1
    assert len(RecordingNotifier.sent) == 1
    invoke("run")
    assert len(RecordingNotifier.sent) == 1
    rows = json.loads(invoke("deliveries", "--json").output)
    assert [r["status"] for r in rows] == ["delivered"]
    assert invoke("notify", "disable", "macos_notification").exit_code == 0
    assert json.loads(invoke("notify", "status", "--json").output) == {
        "macos_notification": None
    }


def test_report_is_readable_without_notifications(finishing):
    create()
    invoke("run")
    text = invoke("report", "fu-1")
    assert text.exit_code == 0, text.output
    assert "completed" in text.output and "MCamner/mq-agent#7" in text.output
    assert f"verified revision: {SHA}" in text.output
    assert "https://github.com/MCamner/mq-agent/runs/9" in text.output
    assert "as of" in text.output
    data = json.loads(invoke("report", "fu-1", "--json").output)
    assert data["schema"] == "mq.follow-up-report.v1"
    assert invoke("report", "missing").exit_code == 2
    shown = invoke("show", "fu-1")
    assert "report:" in shown.output


def test_run_can_skip_delivery(finishing):
    invoke("notify", "enable", "macos_notification")
    create()
    ran = json.loads(invoke("run", "--no-deliver", "--json").output)
    assert ran["deliveries"] is None
    assert RecordingNotifier.sent == []
    assert [r["status"] for r in json.loads(invoke("deliveries", "--json").output)] == [
        "pending"
    ]


def test_notify_errors_are_reported_not_tracebacks(root):
    invoke("notify", "status")
    (root / "settings.json").write_text('{"schema": "mq.follow-up-settings.v1", "x": 1}')
    for args in (("notify", "status"), ("notify", "enable", "macos_notification")):
        result = invoke(*args)
        assert result.exit_code == 2, result.output
        assert "unavailable" in result.stderr


def test_scheduler_status_doctor_and_heartbeat(root):
    disabled = invoke("doctor")
    assert disabled.exit_code == 0 and "scheduler: disabled" in disabled.output
    assert invoke("scheduler", "register", "--interval", "300").exit_code == 0
    create()
    assert invoke("run").exit_code == 0
    status = json.loads(invoke("status", "--json").output)
    assert status["schema"] == "mq.follow-up-status.v1"
    assert status["scheduler"]["state"] == "ok"
    assert status["heartbeat"]["observations"] == 1
    assert [t["task_id"] for t in status["tasks"]] == ["fu-1"]
    doctor = json.loads(invoke("doctor", "--json").output)
    assert doctor["overall"] == "ok"
    assert invoke("scheduler", "unregister").exit_code == 0
    after = json.loads(invoke("status", "--json").output)
    assert after["scheduler"]["state"] == "disabled"
    # Unregistering keeps every task.
    assert [t["task_id"] for t in after["tasks"]] == ["fu-1"]


def test_doctor_exits_nonzero_only_when_broken(root):
    create()
    (root / "tasks" / "fu-1.json").write_text("{broken")
    result = invoke("doctor")
    assert result.exit_code == 1
    assert "record_unavailable" in result.output


def test_scheduler_interval_is_validated(root):
    assert invoke("scheduler", "register", "--interval", "5").exit_code == 2


def test_heartbeat_failure_does_not_stop_the_run(root, monkeypatch):
    from mq_agent.follow_up_store import FollowUpStoreError

    def broken(*args, **kwargs):
        raise FollowUpStoreError("heartbeat is held by another worker")

    monkeypatch.setattr(follow_up_cli, "record_run_start", broken)
    create()
    result = invoke("run", "--json")
    assert result.exit_code == 0, result.output
    assert QueuedObserver.calls == 1
    assert "heartbeat" in result.stderr


def test_full_disk_run_exits_1_without_a_traceback(root, monkeypatch):
    """Phase 5: every write fails (full disk). The run reports it and exits 1;
    the heartbeat failure is only a warning."""
    import os as _os

    create()

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(_os, "replace", full)
    result = invoke("run", "--json")
    assert result.exit_code == 1, result.output
    assert result.exception is None or isinstance(result.exception, SystemExit), result.exception
    assert "Traceback" not in result.output
    assert json.loads(result.stdout)["results"][0]["action"] == "unavailable"
    assert "heartbeat" in result.stderr
