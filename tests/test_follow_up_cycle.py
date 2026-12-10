"""Bounded follow-up cycle with a fake clock and a fake read-only observer."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mq_agent.follow_up import (
    FollowUp,
    Observation,
    Outcome,
    Reason,
    State,
)
from mq_agent.follow_up_cycle import (
    MAX_WAIT_SECONDS,
    Probe,
    backoff_seconds,
    register,
    run_cycle,
    set_state,
)
from mq_agent.follow_up_store import FollowUpStore

T0 = datetime(2026, 12, 10, 12, tzinfo=UTC)
SHA = "a" * 40
MERGE = "b" * 40


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class FakeObserver:
    """Returns scripted outcomes; records every call so duplicates are visible."""

    def __init__(self, *outcomes: Outcome | Probe) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[str] = []

    def probe(self, job: FollowUp, now: datetime) -> Probe:
        self.calls.append(job.task_id)
        item = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(item, Probe):
            return item
        return Probe(_obs(now, item))


def _obs(now: datetime, outcome: Outcome, **updates) -> Observation:
    passed = outcome == Outcome.CHECKS_PASSED
    data = {
        "repo": "MCamner/mq-agent",
        "pull_request": 7,
        "head_sha": SHA,
        "observed_at": now,
        "outcome": outcome,
        "requirements_complete": passed,
        "required_checks": ("test",) if passed else (),
        "checks": (
            (
                {
                    "name": "test",
                    "sha": SHA,
                    "result": "passed",
                    "run_id": 1,
                    "completed_at": now,
                },
            )
            if passed
            else ()
        ),
    }
    data.update(updates)
    return Observation.model_validate(data)


def _register(store: FollowUpStore, clock: Clock, **kwargs) -> FollowUp:
    options: dict[str, Any] = {
        "task_id": "fu-1",
        "owner": "operator-1",
        "repo": "MCamner/mq-agent",
        "pull_request": 7,
        "head_sha": SHA,
        "completion": "pr_checks_passed",
        "deadline": clock.now + timedelta(hours=2),
        "max_checks": 10,
        "now": clock.now,
    }
    options.update(kwargs)
    return register(store, **options)


def _run(store, observer, clock, **kwargs):
    return run_cycle(store, observer, clock=clock, rng=random.Random(0), **kwargs)


@pytest.fixture
def store(tmp_path: Path) -> FollowUpStore:
    return FollowUpStore(tmp_path / "fu")


def test_register_is_explicit_and_due_immediately(store):
    clock = Clock(T0)
    job = _register(store, clock)
    assert job.state == State.WATCHING and job.next_check_at == T0
    reasons = [(e.from_state, e.to_state, e.reason) for e in store.events("fu-1")]
    assert reasons == [
        (None, State.REGISTERED, Reason.REGISTERED),
        (State.REGISTERED, State.WATCHING, Reason.REGISTERED),
    ]


def test_restart_continues_from_disk_without_duplicate_observation(store, tmp_path):
    clock = Clock(T0)
    _register(store, clock)
    observer = FakeObserver(Outcome.QUEUED)
    first = _run(store, observer, clock)
    assert [r["action"] for r in first["results"]] == ["observed"]
    saved = store.load("fu-1")
    assert saved.checks_used == 1 and saved.state == State.WAITING_EXTERNAL
    assert saved.next_check_at is not None and saved.next_check_at > T0

    # "Restart": a new store object and observer, same directory, before due.
    restarted = FollowUpStore(tmp_path / "fu")
    clock.now = T0 + timedelta(seconds=5)
    second_observer = FakeObserver(Outcome.CHECKS_PASSED)
    again = _run(restarted, second_observer, clock)
    assert second_observer.calls == []
    assert [r["action"] for r in again["results"]] == ["not_due"]
    assert restarted.load("fu-1") == saved

    clock.now = saved.next_check_at
    done = _run(restarted, second_observer, clock)
    assert second_observer.calls == ["fu-1"]
    final = restarted.load("fu-1")
    assert final.state == State.COMPLETED and final.checks_used == 2
    assert done["results"][0]["reason"] == Reason.COMPLETION_VERIFIED


@pytest.mark.parametrize(
    "outcome,state,reason",
    [
        (Outcome.RUNNING, State.WATCHING, Reason.OBSERVED),
        (Outcome.QUEUED, State.WAITING_EXTERNAL, Reason.OBSERVED),
        (Outcome.NETWORK_ERROR, State.WAITING_EXTERNAL, Reason.OBSERVED),
        (Outcome.RATE_LIMITED, State.WAITING_EXTERNAL, Reason.OBSERVED),
        (Outcome.AUTH_REQUIRED, State.NEEDS_OPERATOR, Reason.AUTH_REQUIRED),
        (Outcome.CHECKS_FAILED, State.NEEDS_OPERATOR, Reason.CHECKS_FAILED),
        (Outcome.CI_CANCELLED, State.NEEDS_OPERATOR, Reason.CI_CANCELLED),
        (Outcome.CHECKS_PASSED, State.COMPLETED, Reason.COMPLETION_VERIFIED),
    ],
)
def test_outcome_decides_the_next_state(store, outcome, state, reason):
    clock = Clock(T0)
    _register(store, clock)
    summary = _run(store, FakeObserver(outcome), clock)
    job = store.load("fu-1")
    assert job.state == state
    assert summary["results"][0]["reason"] == reason
    event = store.events("fu-1")[-1]
    assert (event.to_state, event.reason, event.outcome) == (state, reason, outcome)


def test_adapter_reasons_stop_for_operator_or_fail(store):
    clock = Clock(T0)
    _register(store, clock)
    probe = Probe(_obs(T0, Outcome.QUEUED), reason=Reason.REQUIREMENTS_UNKNOWN)
    _run(store, FakeObserver(probe), clock)
    assert store.load("fu-1").state == State.NEEDS_OPERATOR

    _register(store, clock, task_id="fu-2")
    moved = Probe(_obs(T0, Outcome.RUNNING, head_sha="c" * 40))
    _run(store, FakeObserver(moved), clock)
    assert store.load("fu-2").state == State.FAILED
    assert store.events("fu-2")[-1].reason == Reason.HEAD_CHANGED


def test_merge_goal_keeps_watching_until_merged(store):
    clock = Clock(T0)
    _register(store, clock, completion="pr_merged")
    _run(store, FakeObserver(Outcome.CHECKS_PASSED), clock)
    assert store.load("fu-1").state == State.WATCHING
    assert store.events("fu-1")[-1].reason == Reason.AWAITING_MERGE


def test_stop_states_are_never_observed(store):
    clock = Clock(T0)
    _register(store, clock)
    observer = FakeObserver(Outcome.QUEUED)
    set_state(store, "fu-1", State.PAUSED, owner="operator-1", now=clock.now)
    assert [r["action"] for r in _run(store, observer, clock)["results"]] == ["skipped"]
    set_state(store, "fu-1", State.CANCELLED, owner="operator-1", now=clock.now)
    clock.now += timedelta(hours=5)
    assert [r["action"] for r in _run(store, observer, clock)["results"]] == ["skipped"]
    assert observer.calls == []


def test_owner_label_must_match_for_operator_changes(store):
    clock = Clock(T0)
    _register(store, clock)
    with pytest.raises(PermissionError):
        set_state(store, "fu-1", State.PAUSED, owner="someone-else", now=clock.now)


def test_deadline_expires_without_observing(store):
    clock = Clock(T0)
    _register(store, clock, deadline=T0 + timedelta(minutes=10))
    set_state(store, "fu-1", State.PAUSED, owner="operator-1", now=clock.now)
    clock.now = T0 + timedelta(minutes=10)
    observer = FakeObserver(Outcome.QUEUED)
    _run(store, observer, clock)
    assert observer.calls == []
    assert store.load("fu-1").state == State.EXPIRED
    assert store.events("fu-1")[-1].reason == Reason.DEADLINE_REACHED


def test_budget_exhaustion_fails_instead_of_scheduling_more(store):
    clock = Clock(T0)
    _register(store, clock, max_checks=2)
    observer = FakeObserver(Outcome.RUNNING)
    for _ in range(3):
        _run(store, observer, clock)
        clock.now += timedelta(hours=1) / 4
    job = store.load("fu-1")
    assert job.state == State.FAILED and job.checks_used == 2
    assert len(observer.calls) == 2
    assert store.events("fu-1")[-1].reason == Reason.BUDGET_EXHAUSTED


def test_never_schedules_past_the_deadline(store):
    clock = Clock(T0)
    _register(store, clock, deadline=T0 + timedelta(seconds=40))
    _run(store, FakeObserver(Outcome.NETWORK_ERROR), clock)
    job = store.load("fu-1")
    assert job.next_check_at is not None and job.next_check_at < job.deadline


def test_backoff_grows_with_consecutive_transient_failures_and_is_capped():
    rng = random.Random(1)
    values = [backoff_seconds(Outcome.NETWORK_ERROR, n, rng) for n in range(12)]
    assert values[0] < values[3]
    assert max(values) <= MAX_WAIT_SECONDS
    assert min(values) >= 30
    # Jitter: same attempt, different draws.
    draws = {backoff_seconds(Outcome.RATE_LIMITED, 2, rng) for _ in range(5)}
    assert len(draws) > 1


def test_transient_streak_comes_from_the_journal(store):
    clock = Clock(T0)
    _register(store, clock)
    observer = FakeObserver(Outcome.NETWORK_ERROR)
    gaps = []
    for _ in range(4):
        before = clock.now
        _run(store, observer, clock)
        nxt = store.load("fu-1").next_check_at
        assert nxt is not None
        gaps.append((nxt - before).total_seconds())
        clock.now = nxt
    assert gaps[-1] > gaps[0]


def test_held_lease_is_skipped_and_corrupt_record_is_reported(store):
    clock = Clock(T0)
    _register(store, clock)
    _register(store, clock, task_id="fu-2")
    (store.root / "tasks" / "fu-2.json").write_text("{broken")
    observer = FakeObserver(Outcome.QUEUED)
    other = FollowUpStore(store.root)
    with other.lease("fu-1"):
        summary = _run(store, observer, clock)
    actions = {r["task_id"]: r["action"] for r in summary["results"]}
    assert actions == {"fu-1": "busy", "fu-2": "unavailable"}
    assert observer.calls == []


def test_unexpected_adapter_error_stops_for_operator_without_counting(store):
    clock = Clock(T0)
    _register(store, clock)

    class Broken:
        def probe(self, job, now):
            raise RuntimeError("boom")

    summary = _run(store, Broken(), clock)
    job = store.load("fu-1")
    assert job.state == State.NEEDS_OPERATOR and job.checks_used == 0
    assert summary["results"][0]["reason"] == Reason.ADAPTER_ERROR


def test_per_cycle_observation_cap(store):
    clock = Clock(T0)
    for index in range(3):
        _register(store, clock, task_id=f"fu-{index}")
    observer = FakeObserver(Outcome.RUNNING)
    summary = _run(store, observer, clock, max_observations=2)
    assert len(observer.calls) == 2
    assert [r["action"] for r in summary["results"]].count("deferred") == 1


def test_clock_rollback_is_reported_not_written(store):
    clock = Clock(T0)
    _register(store, clock)
    _run(store, FakeObserver(Outcome.RUNNING), clock)
    saved = store.load("fu-1")
    clock.now = T0 - timedelta(minutes=5)
    summary = _run(store, FakeObserver(Outcome.RUNNING), clock)
    assert summary["results"][0]["action"] == "clock_rollback"
    assert store.load("fu-1") == saved


def test_main_verified_fails_when_main_moved_past_the_merge(store):
    clock = Clock(T0)
    _register(store, clock, completion="main_verified")
    moved = Probe(
        _obs(
            T0,
            Outcome.CHECKS_PASSED,
            pr_merged=True,
            merge_sha=MERGE,
            main_sha="c" * 40,
        )
    )
    _run(store, FakeObserver(moved), clock)
    assert store.load("fu-1").state == State.FAILED
    assert store.events("fu-1")[-1].reason == Reason.MAIN_MOVED


def test_stale_green_evidence_stops_for_operator_instead_of_polling(store):
    clock = Clock(T0)
    _register(store, clock)
    old = T0 - timedelta(days=2)
    stale = Probe(
        _obs(
            T0,
            Outcome.CHECKS_PASSED,
            checks=(
                {"name": "test", "sha": SHA, "result": "passed", "run_id": 1,
                 "completed_at": old},
            ),
        )
    )
    _run(store, FakeObserver(stale), clock)
    assert store.load("fu-1").state == State.NEEDS_OPERATOR
    assert store.events("fu-1")[-1].reason == Reason.EVIDENCE_STALE


def test_probe_that_ends_after_the_deadline_expires_cleanly(store):
    clock = Clock(T0)
    _register(store, clock, deadline=T0 + timedelta(seconds=20))

    class Slow:
        def probe(self, job, now):
            clock.now = T0 + timedelta(seconds=25)
            return Probe(_obs(clock.now, Outcome.CHECKS_PASSED))

    summary = _run(store, Slow(), clock)
    assert summary["results"][0]["action"] == "expired"
    job = store.load("fu-1")
    assert job.state == State.EXPIRED and job.checks_used == 0


def test_operator_stop_on_the_last_budgeted_check_fails_instead_of_sticking(store):
    clock = Clock(T0)
    _register(store, clock, max_checks=1)
    _run(store, FakeObserver(Outcome.CHECKS_FAILED), clock)
    job = store.load("fu-1")
    assert job.state == State.FAILED
    assert store.events("fu-1")[-1].reason == Reason.BUDGET_EXHAUSTED


def test_operator_events_break_the_transient_streak(store):
    clock = Clock(T0)
    _register(store, clock)
    observer = FakeObserver(Outcome.NETWORK_ERROR)
    for _ in range(4):
        _run(store, observer, clock)
        nxt = store.load("fu-1").next_check_at
        assert nxt is not None
        clock.now = nxt
    set_state(store, "fu-1", State.PAUSED, owner="operator-1", now=clock.now)
    set_state(store, "fu-1", State.WATCHING, owner="operator-1", now=clock.now)
    _run(store, observer, clock)
    nxt = store.load("fu-1").next_check_at
    assert nxt is not None
    assert (nxt - clock.now).total_seconds() <= 60 * 1.2


def test_adapter_errors_count_toward_the_cycle_cap(store):
    clock = Clock(T0)
    for index in range(3):
        _register(store, clock, task_id=f"fu-{index}")

    class Broken:
        calls = 0

        def probe(self, job, now):
            Broken.calls += 1
            raise RuntimeError("boom")

    _run(store, Broken(), clock, max_observations=2)
    assert Broken.calls == 2


def test_full_disk_on_one_task_does_not_stop_the_run(store, monkeypatch):
    """Phase 5: a write error is reported for that task; the others proceed,
    and once the disk recovers the task is observed again exactly once."""
    import os

    clock = Clock(T0)
    _register(store, clock)
    _register(store, clock, task_id="fu-2")
    real = os.replace

    def full_for_fu1(src, dst, *args, **kwargs):
        if str(dst).endswith("fu-1.json"):
            raise OSError(28, "No space left on device")
        return real(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "replace", full_for_fu1)
    observer = FakeObserver(Outcome.QUEUED)
    summary = _run(store, observer, clock)
    rows = {row["task_id"]: row for row in summary["results"]}
    assert rows["fu-1"]["action"] == "unavailable"
    assert "No space left on device" in rows["fu-1"]["error"]
    assert rows["fu-2"]["action"] == "observed"
    assert store.load("fu-1").checks_used == 0
    assert store.load("fu-2").checks_used == 1

    monkeypatch.setattr(os, "replace", real)
    observer.calls.clear()
    _run(store, observer, clock)
    assert observer.calls == ["fu-1"]
    assert store.load("fu-1").checks_used == 1


def test_full_disk_still_counts_every_probe_against_the_run_budget(store, monkeypatch):
    """Phase 5 review: a probe whose save fails still used a provider call, so
    a full disk must not turn into unbounded GitHub calls per run."""
    import os

    clock = Clock(T0)
    for n in range(4):
        _register(store, clock, task_id=f"fu-{n}")
    real = os.replace

    def full_for_tasks(src, dst, *args, **kwargs):
        if "/tasks/" in str(dst):
            raise OSError(28, "No space left on device")
        return real(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "replace", full_for_tasks)
    observer = FakeObserver(Outcome.QUEUED)
    summary = _run(store, observer, clock, max_observations=2)
    assert len(observer.calls) == 2
    assert summary["observations"] == 2
