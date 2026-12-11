"""Phase-3 operations: scheduler registration, heartbeat, status and doctor."""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from mq_agent.follow_up import FollowUp, Observation, Outcome, Reason, State
from mq_agent.follow_up_cycle import Probe, register, run_cycle
from mq_agent.follow_up_delivery import enable_channel
from mq_agent.follow_up_ops import (
    FollowUpStatus,
    build_status,
    record_run_finish,
    record_run_start,
    register_scheduler,
    unregister_scheduler,
)
from mq_agent.follow_up_report import Channel
from mq_agent.follow_up_store import FollowUpStore

T0 = datetime(2026, 12, 10, 12, tzinfo=UTC)
SHA = "a" * 40
ROOT = Path(__file__).resolve().parents[1]


class Observer:
    def __init__(self, outcome: Outcome) -> None:
        self.outcome = outcome

    def probe(self, job: FollowUp, now: datetime) -> Probe:
        return Probe(
            Observation(
                repo=job.target.repo,
                pull_request=job.target.pull_request,
                head_sha=job.target.head_sha,
                observed_at=now,
                outcome=self.outcome,
            )
        )


@pytest.fixture
def store(tmp_path: Path) -> FollowUpStore:
    return FollowUpStore(tmp_path / "fu")


def _register(store: FollowUpStore, task_id: str = "fu-1", now: datetime = T0) -> None:
    register(
        store,
        task_id=task_id,
        owner="operator-1",
        repo="MCamner/mq-agent",
        pull_request=7,
        head_sha=SHA,
        completion="pr_checks_passed",
        deadline=now + timedelta(hours=4),
        max_checks=50,
        now=now,
    )


def _codes(status: FollowUpStatus) -> dict[str, str]:
    return {f.code: f.severity for f in status.findings}


def _run(store: FollowUpStore, now: datetime, outcome: Outcome = Outcome.QUEUED) -> None:
    run_id = record_run_start(store, now=now)
    summary = run_cycle(store, Observer(outcome), clock=lambda: now, rng=random.Random(0))
    record_run_finish(store, run_id=run_id, now=now, cycle=summary, deliveries=None)


def test_empty_store_with_no_scheduler_is_disabled_not_broken(store):
    status = build_status(store, now=T0)
    assert status.scheduler.state == "disabled"
    assert status.overall == "ok"
    assert _codes(status) == {"scheduler_disabled": "info"}
    assert status.tasks == () and status.heartbeat is None


def test_active_task_without_scheduler_is_a_warning(store):
    _register(store)
    status = build_status(store, now=T0)
    assert _codes(status)["active_tasks_without_scheduler"] == "warning"
    assert status.overall == "degraded"


def test_registered_scheduler_with_fresh_heartbeat_is_ok(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    _register(store)
    _run(store, T0 + timedelta(seconds=10))
    status = build_status(store, now=T0 + timedelta(minutes=5))
    assert status.scheduler.state == "ok"
    assert status.heartbeat is not None and status.heartbeat.observations == 1
    assert status.overall == "ok"
    (task,) = status.tasks
    assert task.state == State.WAITING_EXTERNAL
    assert task.last_outcome == Outcome.QUEUED
    assert task.next_check_at is not None


def test_changed_head_shows_no_outcome_of_the_new_head(store):
    # Same rule as the report: another head's snapshot is no verdict on the target.
    class NewHead:
        def probe(self, job: FollowUp, now: datetime) -> Probe:
            return Probe(
                Observation(repo=job.target.repo, pull_request=job.target.pull_request,
                            head_sha="c" * 40, observed_at=now,
                            outcome=Outcome.CI_CANCELLED),
                Reason.HEAD_CHANGED,
            )

    _register(store)
    now = T0 + timedelta(seconds=10)
    run_cycle(store, NewHead(), clock=lambda: now, rng=random.Random(0))
    (task,) = build_status(store, now=now).tasks
    assert task.state == State.FAILED and task.last_reason == Reason.HEAD_CHANGED
    assert task.last_observed_at == now
    assert task.last_outcome is None


def test_unread_requirements_show_no_placeholder_outcome(store):
    # Same rule as the report: an adapter that never read CI gives no outcome.
    class NoRequired:
        def probe(self, job: FollowUp, now: datetime) -> Probe:
            return Probe(
                Observation(repo=job.target.repo, pull_request=job.target.pull_request,
                            head_sha=job.target.head_sha, observed_at=now,
                            outcome=Outcome.RUNNING),
                Reason.NO_REQUIRED_CHECKS,
            )

    _register(store)
    now = T0 + timedelta(seconds=10)
    run_cycle(store, NoRequired(), clock=lambda: now, rng=random.Random(0))
    (task,) = build_status(store, now=now).tasks
    assert task.state == State.NEEDS_OPERATOR
    assert task.last_reason == Reason.NO_REQUIRED_CHECKS
    assert task.last_outcome is None


def test_registered_scheduler_that_never_ran_becomes_broken(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    assert build_status(store, now=T0 + timedelta(minutes=5)).scheduler.state == "never_ran"
    late = build_status(store, now=T0 + timedelta(minutes=16))
    assert late.scheduler.state == "stale"
    assert _codes(late)["scheduler_stale"] == "broken"
    assert late.overall == "broken"


def test_stale_heartbeat_is_broken_and_unregister_makes_it_disabled(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    _run(store, T0)
    assert build_status(store, now=T0 + timedelta(minutes=16)).scheduler.state == "stale"
    unregister_scheduler(store)
    status = build_status(store, now=T0 + timedelta(minutes=16))
    assert status.scheduler.state == "disabled"
    assert status.overall == "ok"


def test_run_started_but_never_finished_is_stuck_after_a_while(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    record_run_start(store, now=T0)
    assert build_status(store, now=T0 + timedelta(minutes=2)).scheduler.state == "running"
    stuck = build_status(store, now=T0 + timedelta(minutes=20))
    assert stuck.scheduler.state == "stuck"
    assert _codes(stuck)["run_stuck"] == "broken"


def test_unavailable_record_needs_operator_and_failed_delivery_are_reported(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    enable_channel(store, Channel.MACOS_NOTIFICATION, now=T0)
    _register(store, "fu-1")
    _register(store, "fu-2")
    _run(store, T0, Outcome.CHECKS_FAILED)
    (store.root / "tasks" / "fu-2.json").write_text("{broken")
    status = build_status(store, now=T0 + timedelta(minutes=1))
    codes = _codes(status)
    assert codes["record_unavailable"] == "broken"
    assert codes["needs_operator"] == "warning"
    assert status.unavailable == ("fu-2",)
    (task,) = status.tasks
    assert task.last_reason is not None and task.last_reason.value == "checks_failed"
    assert task.report_id is not None
    assert task.deliveries == {Channel.MACOS_NOTIFICATION: "pending"}
    assert status.deliveries.pending == 2  # fu-2 was queued before it was corrupted
    assert status.notifications == {Channel.MACOS_NOTIFICATION: T0}


def test_status_has_no_private_paths_and_matches_its_schema(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    _register(store)
    _run(store, T0)
    status = build_status(store, now=T0)
    wire = json.loads(status.model_dump_json(by_alias=True))
    assert str(store.root) not in json.dumps(wire)
    schema = json.loads((ROOT / "schemas/follow_up_status.schema.json").read_text())
    Draft202012Validator(schema).validate(wire)
    generated = FollowUpStatus.model_json_schema(by_alias=True)
    generated.update(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "https://mcamner.github.io/mq-agent/schemas/follow_up_status.schema.json",
            "title": "mq.follow-up-status.v1",
        }
    )
    assert schema == generated
    assert (
        '"schemas/follow_up_status.schema.json" = "mq_agent/schemas/follow_up_status.schema.json"'
        in (ROOT / "pyproject.toml").read_text()
    )
    contract = json.loads((ROOT / ".mq/repo-contract.json").read_text())
    assert "mq.follow-up-status.v1" in contract["contracts"]


def test_scheduler_interval_is_bounded(store):
    with pytest.raises(ValidationError):
        register_scheduler(store, interval_seconds=10, now=T0)
    with pytest.raises(ValidationError):
        register_scheduler(store, interval_seconds=86_400, now=T0)


def test_registering_keeps_notification_settings(store):
    enable_channel(store, Channel.MACOS_NOTIFICATION, now=T0)
    register_scheduler(store, interval_seconds=300, now=T0)
    enable_channel(store, Channel.MACOS_NOTIFICATION, now=T0 + timedelta(hours=1))
    unregister_scheduler(store)
    status = build_status(store, now=T0)
    assert status.notifications == {Channel.MACOS_NOTIFICATION: T0}


def test_unreadable_journal_heartbeat_or_settings_still_give_a_verdict(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    _register(store)
    _run(store, T0)
    (store.root / "events" / "fu-1.jsonl").write_text("{bad\n")
    (store.root / "heartbeat.json").write_text("{bad")
    status = build_status(store, now=T0)
    codes = _codes(status)
    assert codes["journal_unavailable"] == "broken"
    assert codes["heartbeat_unavailable"] == "broken"
    assert status.overall == "broken"
    (task,) = status.tasks
    assert task.last_reason is None
    (store.root / "settings.json").write_text("{bad")
    assert _codes(build_status(store, now=T0))["settings_unavailable"] == "broken"


def test_problems_in_the_last_run_are_a_finding(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    run_id = record_run_start(store, now=T0)
    record_run_finish(
        store,
        run_id=run_id,
        now=T0,
        cycle={"observations": 0, "results": [{"task_id": "x", "action": "error"}]},
        deliveries=None,
    )
    status = build_status(store, now=T0)
    assert _codes(status)["last_run_problems"] == "warning"
    assert status.heartbeat is not None and status.heartbeat.deliveries_attempted is None


def test_old_unfinished_run_does_not_make_a_new_registration_stuck(store):
    record_run_start(store, now=T0)  # crashed manual run, never finished
    register_scheduler(store, interval_seconds=300, now=T0 + timedelta(hours=3))
    status = build_status(store, now=T0 + timedelta(hours=3, minutes=1))
    assert status.scheduler.state == "never_ran"


def test_re_registering_the_same_interval_keeps_the_staleness_clock(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    register_scheduler(store, interval_seconds=300, now=T0 + timedelta(minutes=14))
    assert build_status(store, now=T0 + timedelta(minutes=16)).scheduler.state == "stale"
    register_scheduler(store, interval_seconds=600, now=T0 + timedelta(minutes=16))
    assert build_status(store, now=T0 + timedelta(minutes=17)).scheduler.state == "never_ran"


def test_overlapping_runs_do_not_mark_each_other_finished(store):
    register_scheduler(store, interval_seconds=300, now=T0)
    first = record_run_start(store, now=T0)
    record_run_start(store, now=T0 + timedelta(seconds=30))
    record_run_finish(
        store, run_id=first, now=T0 + timedelta(seconds=40),
        cycle={"observations": 1, "results": []}, deliveries=None,
    )
    beat = build_status(store, now=T0 + timedelta(seconds=45)).heartbeat
    assert beat is not None and beat.finished_at is None
    assert beat.started_at == T0 + timedelta(seconds=30)
