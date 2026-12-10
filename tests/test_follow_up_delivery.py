"""Phase-2 delivery queue: separate from task state, retried, crash-tolerant."""

from __future__ import annotations

import random
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mq_agent.follow_up import FollowUp, Observation, Outcome, State
from mq_agent.follow_up_cycle import Probe, register, run_cycle, set_state
from mq_agent.follow_up_delivery import (
    DeliveryError,
    MacOSNotifier,
    deliver_pending,
    disable_channel,
    enable_channel,
    enabled_channels,
)
from mq_agent.follow_up_report import Channel, DeliveryStatus
from mq_agent.follow_up_store import FollowUpStore

T0 = datetime(2026, 12, 10, 12, tzinfo=UTC)
SHA = "a" * 40
MACOS = Channel.MACOS_NOTIFICATION


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class Observer:
    def __init__(self, outcome: Outcome = Outcome.CHECKS_PASSED) -> None:
        self.outcome = outcome
        self.calls = 0

    def probe(self, job: FollowUp, now: datetime) -> Probe:
        self.calls += 1
        passed = self.outcome == Outcome.CHECKS_PASSED
        return Probe(
            Observation.model_validate(
                {
                    "repo": job.target.repo,
                    "pull_request": job.target.pull_request,
                    "head_sha": job.target.head_sha,
                    "observed_at": now,
                    "outcome": self.outcome,
                    "requirements_complete": passed,
                    "required_checks": ["test"] if passed else [],
                    "checks": [
                        {"name": "test", "sha": SHA, "result": "passed", "run_id": 5,
                         "completed_at": now}
                    ]
                    if passed
                    else [],
                }
            )
        )


class Notifier:
    channel = MACOS

    def __init__(self, *failures: str) -> None:
        self.failures = list(failures)
        self.sent: list[str] = []

    def send(self, report: Any) -> None:
        if self.failures:
            raise DeliveryError(self.failures.pop(0))
        self.sent.append(report.report_id)


@pytest.fixture
def store(tmp_path: Path) -> FollowUpStore:
    return FollowUpStore(tmp_path / "fu")


def _register(store: FollowUpStore, clock: Clock, task_id: str = "fu-1") -> FollowUp:
    return register(
        store,
        task_id=task_id,
        owner="operator-1",
        repo="MCamner/mq-agent",
        pull_request=7,
        head_sha=SHA,
        completion="pr_checks_passed",
        deadline=clock.now + timedelta(hours=2),
        max_checks=10,
        now=clock.now,
    )


def _cycle(store, clock, observer=None):
    return run_cycle(store, observer or Observer(), clock=clock, rng=random.Random(0))


def _deliver(store, clock, notifier):
    return deliver_pending(store, {MACOS: notifier}, clock=clock, rng=random.Random(0))


def test_completion_writes_one_report_and_one_delivery_when_opted_in(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    summary = _cycle(store, clock)
    assert summary["results"][0]["report"] is not None
    reports = store.reports_for("fu-1")
    assert len(reports) == 1 and reports[0].state == State.COMPLETED
    deliveries = store.deliveries()
    assert [d.status for d in deliveries] == [DeliveryStatus.PENDING]
    # Re-running the cycle on the finished task neither re-reports nor re-enqueues.
    _cycle(store, clock)
    assert len(store.reports_for("fu-1")) == 1 and len(store.deliveries()) == 1


def test_without_opt_in_there_is_a_report_but_no_delivery(store):
    clock = Clock(T0)
    _register(store, clock)
    _cycle(store, clock)
    assert len(store.reports_for("fu-1")) == 1
    assert store.deliveries() == []
    assert enabled_channels(store) == {}


def test_reports_before_opt_in_are_never_notified(store):
    clock = Clock(T0)
    _register(store, clock)
    _cycle(store, clock)
    clock.now += timedelta(minutes=5)
    enable_channel(store, MACOS, now=clock.now)
    _cycle(store, clock)
    assert store.deliveries() == []


def test_successful_delivery_records_a_receipt_and_is_not_repeated(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    notifier = Notifier()
    _deliver(store, clock, notifier)
    _deliver(store, clock, notifier)
    (delivery,) = store.deliveries()
    assert delivery.status == DeliveryStatus.DELIVERED and delivery.delivered_at == T0
    assert len(notifier.sent) == 1


def test_transient_failures_retry_with_backoff_then_fail_visibly(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    task_file = store.root / "tasks" / "fu-1.json"
    before = task_file.read_bytes()
    notifier = Notifier(*["transient"] * 10)
    for _ in range(10):
        _deliver(store, clock, notifier)
        clock.now += timedelta(hours=2)
    (delivery,) = store.deliveries()
    assert delivery.status == DeliveryStatus.FAILED
    assert delivery.attempts == delivery.max_attempts == 5
    assert delivery.last_error == "transient"
    # The report survives and the task record was never touched by delivery.
    assert len(store.reports_for("fu-1")) == 1
    assert task_file.read_bytes() == before


def test_not_due_retry_is_not_attempted(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    notifier = Notifier("transient")
    _deliver(store, clock, notifier)
    summary = _deliver(store, clock, notifier)
    assert [r["action"] for r in summary["results"]] == ["not_due"]
    assert notifier.sent == []


def test_permanent_failure_stops_at_once(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    _deliver(store, clock, Notifier("permanent"))
    (delivery,) = store.deliveries()
    assert delivery.status == DeliveryStatus.FAILED and delivery.attempts == 1


def test_crash_after_send_redelivers_at_least_once_without_rerunning_the_task(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    observer = Observer()
    _cycle(store, clock, observer)
    assert observer.calls == 1

    class CrashAfterSend(Notifier):
        def send(self, report: Any) -> None:
            super().send(report)
            raise KeyboardInterrupt  # the process dies before the receipt is saved

    crashing = CrashAfterSend()
    with pytest.raises(KeyboardInterrupt):
        _deliver(store, clock, crashing)
    (delivery,) = store.deliveries()
    # Intent was journalled before sending: the attempt counts, no receipt yet.
    assert delivery.status == DeliveryStatus.PENDING and delivery.attempts == 1
    assert delivery.next_attempt_at is not None

    clock.now = delivery.next_attempt_at
    _cycle(store, clock, observer)
    retry = Notifier()
    _deliver(store, clock, retry)
    # Documented guarantee: at least once, so the same report may be seen twice.
    assert crashing.sent == retry.sent
    assert store.deliveries()[0].status == DeliveryStatus.DELIVERED
    # A missing receipt never makes the cycle observe the finished task again.
    assert observer.calls == 1


def test_needs_operator_is_reported_and_repeated_queue_observations_are_not(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    queued = Observer(Outcome.QUEUED)
    for _ in range(4):
        _cycle(store, clock, queued)
        nxt = store.load("fu-1").next_check_at
        assert nxt is not None
        clock.now = nxt
    assert store.reports_for("fu-1") == [] and store.deliveries() == []
    _cycle(store, clock, Observer(Outcome.CHECKS_FAILED))
    (report,) = store.reports_for("fu-1")
    assert report.kind == "needs_operator"
    assert len(store.deliveries()) == 1


def test_cancelled_task_gets_a_report_but_no_delivery(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    set_state(store, "fu-1", State.CANCELLED, owner="operator-1", now=clock.now)
    _cycle(store, clock)
    assert [r.state for r in store.reports_for("fu-1")] == [State.CANCELLED]
    assert store.deliveries() == []


def test_disabled_channel_leaves_pending_deliveries_untouched(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    disable_channel(store, MACOS)
    summary = deliver_pending(store, {}, clock=clock, rng=random.Random(0))
    assert [r["action"] for r in summary["results"]] == ["channel_disabled"]
    assert store.deliveries()[0].status == DeliveryStatus.PENDING


def test_corrupt_delivery_is_reported_and_kept(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    (path,) = (store.root / "deliveries").glob("*.json")
    path.write_text("{broken")
    summary = _deliver(store, clock, Notifier())
    assert [r["action"] for r in summary["results"]] == ["unavailable"]
    assert path.read_text() == "{broken"


def test_macos_notifier_passes_text_as_arguments_not_script(monkeypatch, store):
    clock = Clock(T0)
    _register(store, clock)
    _cycle(store, clock)
    (report,) = store.reports_for("fu-1")
    seen: list[list[str]] = []

    def fake_run(argv, **kwargs):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    MacOSNotifier().send(report)
    argv = seen[0]
    assert argv[0] == "osascript"
    script = " ".join(argv[: argv.index("--")])
    assert "MCamner/mq-agent" not in script  # data travels as argv, never as code
    assert any("MCamner/mq-agent#7" in item for item in argv[argv.index("--") :])


@pytest.mark.parametrize(
    "effect,kind",
    [
        (FileNotFoundError("osascript"), "permanent"),
        (subprocess.TimeoutExpired("osascript", 10), "transient"),
        (subprocess.CompletedProcess(["osascript"], 1, "", "err"), "transient"),
    ],
)
def test_macos_notifier_classifies_failures(monkeypatch, store, effect, kind):
    clock = Clock(T0)
    _register(store, clock)
    _cycle(store, clock)
    (report,) = store.reports_for("fu-1")

    def fake_run(argv, **kwargs):
        if isinstance(effect, BaseException):
            raise effect
        return effect

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(DeliveryError) as info:
        MacOSNotifier().send(report)
    assert info.value.kind == kind


def test_crash_on_the_last_attempt_fails_the_delivery_instead_of_crashing_runs(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    (delivery,) = store.deliveries()
    exhausted = delivery.model_copy(update={"attempts": delivery.max_attempts})
    with store.lease(delivery.delivery_id, namespace="delivery"):
        store.save_delivery(exhausted)
    notifier = Notifier()
    summary = _deliver(store, clock, notifier)
    assert [r["action"] for r in summary["results"]] == ["failed"]
    assert notifier.sent == []
    assert store.deliveries()[0].status == DeliveryStatus.FAILED


def test_lost_delivery_records_are_repaired_on_the_next_cycle(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    for path in (store.root / "deliveries").glob("*.json"):
        path.unlink()  # crash after the report, before its deliveries
    _cycle(store, clock)
    assert len(store.deliveries()) == 1
    assert len(store.reports_for("fu-1")) == 1


def test_unexpected_notifier_exception_is_a_transient_failure(store):
    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)

    class Buggy:
        channel = MACOS

        def send(self, report: Any) -> None:
            raise PermissionError("osascript not executable")

    summary = deliver_pending(store, {MACOS: Buggy()}, clock=clock, rng=random.Random(0))
    assert [r["action"] for r in summary["results"]] == ["retry"]
    assert store.deliveries()[0].last_error == "transient"


def test_unbuildable_report_is_reported_on_the_row_not_fatal(store, monkeypatch):
    import mq_agent.follow_up_delivery as delivery_module

    clock = Clock(T0)
    _register(store, clock, "fu-1")
    _register(store, clock, "fu-2")

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise ValueError("invariant")

    monkeypatch.setattr(delivery_module, "build_report", broken)
    summary = _cycle(store, clock)
    rows = {r["task_id"]: r for r in summary["results"]}
    assert set(rows) == {"fu-1", "fu-2"}
    assert all(r.get("report_error") for r in rows.values())


def test_one_corrupt_report_does_not_hide_other_tasks(store):
    clock = Clock(T0)
    _register(store, clock, "fu-1")
    _register(store, clock, "fu-2")
    _cycle(store, clock)
    (first,) = store.reports_for("fu-1")
    (store.root / "reports" / f"{first.report_id}.json").write_text("{broken")
    assert len(store.reports_for("fu-2")) == 1
    assert store.deliveries_for("fu-2") == []


def test_lock_namespaces_do_not_collide(store):
    other = FollowUpStore(store.root)
    with store.lease("settings"):
        enable_channel(other, MACOS, now=T0)  # settings lease is separate
        with pytest.raises(Exception, match="lease"):
            from mq_agent.follow_up_store import Settings

            store.save_settings(Settings())


def test_unwritable_delivery_lock_is_reported_not_fatal(store, monkeypatch):
    """Phase 5 review: a read-only store must not abort the run in delivery."""
    from mq_agent.follow_up_store import FollowUpStoreError

    clock = Clock(T0)
    enable_channel(store, MACOS, now=clock.now)
    _register(store, clock)
    _cycle(store, clock)
    real_lease = store.lease

    def lease(key, namespace="task"):
        if namespace == "delivery":
            raise FollowUpStoreError("unavailable: cannot write delivery lock: Read-only file system")
        return real_lease(key, namespace)

    monkeypatch.setattr(store, "lease", lease)
    summary = _deliver(store, clock, Notifier())
    assert [r["action"] for r in summary["results"]] == ["unavailable"]
    assert "Read-only" in summary["results"][0]["error"]
