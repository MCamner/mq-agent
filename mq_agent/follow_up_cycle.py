"""One bounded follow-up cycle: observe due tasks once, persist, then return.

A cycle is safe to run from a terminal or a scheduler and to repeat after a
crash or reboot. State lives in the store, not in a running process. The only
outside calls are the observer's reads; nothing here writes to a repository,
resumes a workflow or calls a model.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from .follow_up import (
    Completion,
    FollowUp,
    FollowUpError,
    FollowUpEvent,
    Observation,
    Outcome,
    Reason,
    State,
    Target,
    completion_satisfied,
    observe,
    transition,
)
from .follow_up_delivery import ensure_report
from .follow_up_store import FollowUpStore, FollowUpStoreError, LeaseBusy

MIN_WAIT_SECONDS = 30
MAX_WAIT_SECONDS = 1800
MAX_OBSERVATIONS_PER_CYCLE = 20
_JITTER = 0.2
_TRANSIENT = frozenset({Outcome.NETWORK_ERROR, Outcome.RATE_LIMITED})
_BASE_WAIT = {
    Outcome.NETWORK_ERROR: 60,
    Outcome.RATE_LIMITED: 120,
    Outcome.QUEUED: 120,
    Outcome.RUNNING: 120,
}
_AWAITING_MERGE_WAIT = 300
_ACTIVE = frozenset({State.WATCHING, State.WAITING_EXTERNAL})
_TERMINAL = frozenset({State.COMPLETED, State.FAILED, State.CANCELLED, State.EXPIRED})

# Problems an adapter can see that a later observation will not fix by itself.
ADAPTER_STOPS: dict[Reason, State] = {
    Reason.AUTH_REQUIRED: State.NEEDS_OPERATOR,
    Reason.TARGET_NOT_FOUND: State.NEEDS_OPERATOR,
    Reason.GH_UNAVAILABLE: State.NEEDS_OPERATOR,
    Reason.REQUIREMENTS_UNKNOWN: State.NEEDS_OPERATOR,
    Reason.NO_REQUIRED_CHECKS: State.NEEDS_OPERATOR,
    Reason.UNSUPPORTED_CHECK_IDENTITY: State.NEEDS_OPERATOR,
    Reason.AMBIGUOUS_CHECK_IDENTITY: State.NEEDS_OPERATOR,
    Reason.HEAD_CHANGED: State.FAILED,
    Reason.PR_CLOSED_UNMERGED: State.FAILED,
    Reason.MAIN_MOVED: State.FAILED,
}
_OUTCOME_STOPS = {
    Outcome.AUTH_REQUIRED: Reason.AUTH_REQUIRED,
    Outcome.CHECKS_FAILED: Reason.CHECKS_FAILED,
    Outcome.CI_CANCELLED: Reason.CI_CANCELLED,
}
_OPERATOR_REASONS = {
    State.WATCHING: Reason.OPERATOR_RESUME,
    State.PAUSED: Reason.OPERATOR_PAUSE,
    State.CANCELLED: Reason.OPERATOR_CANCEL,
}


@dataclass(frozen=True)
class Probe:
    """One read-only source snapshot, plus a stop reason the adapter detected."""

    observation: Observation
    reason: Reason | None = None


class Observer(Protocol):
    def probe(self, job: FollowUp, now: datetime) -> Probe: ...


def _utcnow() -> datetime:
    return datetime.now(UTC)


def backoff_seconds(outcome: Outcome, streak: int, rng: random.Random) -> float:
    """Wait before the next check; exponential for transient source failures."""
    base = _BASE_WAIT.get(outcome, _AWAITING_MERGE_WAIT)
    if outcome in _TRANSIENT:
        base = base * 2 ** min(streak, 10)
    wait = min(base, MAX_WAIT_SECONDS) * rng.uniform(1 - _JITTER, 1 + _JITTER)
    return max(MIN_WAIT_SECONDS, min(wait, MAX_WAIT_SECONDS))


def decide(job: FollowUp, probe: Probe, *, now: datetime) -> tuple[State, Reason]:
    """Map an observed record to its next state. ``job`` already holds the probe."""
    if probe.reason is not None:
        return ADAPTER_STOPS.get(probe.reason, State.NEEDS_OPERATOR), probe.reason
    observation = probe.observation
    if observation.head_sha != job.target.head_sha:
        return State.FAILED, Reason.HEAD_CHANGED
    if completion_satisfied(job, now=now):
        return State.COMPLETED, Reason.COMPLETION_VERIFIED
    if (
        job.completion == Completion.MAIN_VERIFIED
        and observation.pr_merged
        and observation.main_sha is not None
        and observation.main_sha != observation.merge_sha
    ):
        # A later main revision never silently replaces the merge target.
        return State.FAILED, Reason.MAIN_MOVED
    if observation.outcome == Outcome.CHECKS_PASSED and (
        job.completion == Completion.PR_CHECKS_PASSED or observation.pr_merged
    ):
        # Green but the predicate refused it: old run, clock skew or incomplete
        # evidence. Polling again will not make an old run fresh.
        return State.NEEDS_OPERATOR, Reason.EVIDENCE_STALE
    if observation.outcome in _OUTCOME_STOPS:
        return State.NEEDS_OPERATOR, _OUTCOME_STOPS[observation.outcome]
    if observation.outcome in {Outcome.QUEUED, *_TRANSIENT}:
        return State.WAITING_EXTERNAL, Reason.OBSERVED
    if job.completion != Completion.PR_CHECKS_PASSED and not observation.pr_merged:
        return State.WATCHING, Reason.AWAITING_MERGE
    return State.WATCHING, Reason.OBSERVED


def _event(
    job: FollowUp,
    *,
    at: datetime,
    from_state: State | None,
    reason: Reason,
    outcome: Outcome | None = None,
) -> FollowUpEvent:
    return FollowUpEvent(
        task_id=job.task_id,
        at=at,
        from_state=from_state,
        to_state=job.state,
        reason=reason,
        outcome=outcome,
        checks_used=job.checks_used,
    )


def _transient_streak(store: FollowUpStore, task_id: str) -> int:
    streak = 0
    for event in reversed(store.events(task_id)):
        # Any non-transient or operator/stop event ends the streak.
        if event.outcome not in _TRANSIENT:
            break
        streak += 1
    return streak


def register(
    store: FollowUpStore,
    *,
    task_id: str,
    owner: str,
    repo: str,
    pull_request: int,
    head_sha: str,
    completion: str,
    deadline: datetime,
    max_checks: int,
    now: datetime,
    workflow_run_id: str | None = None,
) -> FollowUp:
    """Create a task and start watching it. An explicit local write."""
    job = FollowUp.model_validate(
        {
            "schema": "mq.follow-up.v1",
            "task_id": task_id,
            "kind": "github_pr",
            "owner": owner,
            "state": State.REGISTERED,
            "target": Target(repo=repo, pull_request=pull_request, head_sha=head_sha),
            "completion": completion,
            "created_at": now,
            "updated_at": now,
            "deadline": deadline,
            "max_checks": max_checks,
            "workflow_run_id": workflow_run_id,
        }
    )
    with store.lease(task_id):
        store.create(job)
        store.append_event(_event(job, at=now, from_state=None, reason=Reason.REGISTERED))
        watching = transition(job, State.WATCHING, now=now)
        store.save(watching)
        store.append_event(
            _event(watching, at=now, from_state=job.state, reason=Reason.REGISTERED)
        )
    return watching


def set_state(
    store: FollowUpStore, task_id: str, destination: State, *, owner: str, now: datetime
) -> FollowUp:
    """Operator pause, resume or cancel. The owner label must match."""
    if destination not in _OPERATOR_REASONS:
        raise FollowUpError(f"operators may only pause, resume or cancel, not {destination}")
    with store.lease(task_id):
        job = store.load(task_id)
        if job.owner != owner:
            raise PermissionError(f"task {task_id} belongs to owner {job.owner}")
        changed = transition(job, destination, now=now)
        store.save(changed)
        store.append_event(
            _event(changed, at=now, from_state=job.state, reason=_OPERATOR_REASONS[destination])
        )
    return changed


def _schedule(job: FollowUp, now: datetime, seconds: float) -> datetime:
    latest = job.deadline - timedelta(seconds=1)
    return max(now, min(now + timedelta(seconds=seconds), latest))


def _result(task_id: str, action: str, **extra: Any) -> dict[str, Any]:
    return {"task_id": task_id, "action": action, **extra}


def _step(
    store: FollowUpStore,
    observer: Observer,
    job: FollowUp,
    *,
    clock: Callable[[], datetime],
    rng: random.Random,
) -> dict[str, Any]:
    now = clock()
    task_id = job.task_id
    if now < job.updated_at:
        return _result(task_id, "clock_rollback", state=job.state)

    if now >= job.deadline:
        expired = transition(job, State.EXPIRED, now=now)
        store.save(expired)
        store.append_event(
            _event(expired, at=now, from_state=job.state, reason=Reason.DEADLINE_REACHED)
        )
        return _result(task_id, "expired", **{"from": job.state, "to": expired.state},
                       reason=Reason.DEADLINE_REACHED)

    if job.checks_used >= job.max_checks:
        failed = transition(job, State.FAILED, now=now)
        store.save(failed)
        store.append_event(
            _event(failed, at=now, from_state=job.state, reason=Reason.BUDGET_EXHAUSTED)
        )
        return _result(task_id, "stopped", **{"from": job.state, "to": failed.state},
                       reason=Reason.BUDGET_EXHAUSTED)

    try:
        probe = observer.probe(job, now)
    except Exception as exc:  # noqa: BLE001 - an adapter bug must not loop silently
        now = max(clock(), now)
        stopped = transition(job, State.NEEDS_OPERATOR, now=now)
        store.save(stopped)
        store.append_event(
            _event(stopped, at=now, from_state=job.state, reason=Reason.ADAPTER_ERROR)
        )
        return _result(task_id, "stopped", **{"from": job.state, "to": stopped.state},
                       reason=Reason.ADAPTER_ERROR, error=type(exc).__name__)

    now = max(clock(), now, probe.observation.observed_at)
    if now >= job.deadline:
        # The probe outlasted the deadline; the deadline is exclusive.
        expired = transition(job, State.EXPIRED, now=now)
        store.save(expired)
        store.append_event(
            _event(expired, at=now, from_state=job.state, reason=Reason.DEADLINE_REACHED)
        )
        return _result(task_id, "expired", **{"from": job.state, "to": expired.state},
                       reason=Reason.DEADLINE_REACHED, probed=True)
    outcome = probe.observation.outcome
    streak = _transient_streak(store, task_id) if outcome in _TRANSIENT else 0
    wait = backoff_seconds(outcome, streak, rng)
    next_at = _schedule(job, now, wait)
    observed = observe(job, probe.observation, now=now, next_check_at=next_at)
    destination, reason = decide(observed, probe, now=now)
    if (
        destination in {*_ACTIVE, State.NEEDS_OPERATOR}
        and observed.checks_used >= observed.max_checks
    ):
        # Resume would be refused with no budget left, so do not wait for it.
        destination, reason = State.FAILED, Reason.BUDGET_EXHAUSTED
    final = observed
    if destination != observed.state:
        final = transition(
            observed,
            destination,
            now=now,
            next_check_at=next_at if destination in _ACTIVE else None,
        )
    store.save(final)
    # Under an adapter stop the snapshot's outcome is not a verdict; keep it
    # out of the journal so it cannot feed backoff or a later report.
    store.append_event(
        _event(
            final,
            at=now,
            from_state=job.state,
            reason=reason,
            outcome=outcome if probe.reason is None else None,
        )
    )
    return _result(
        task_id,
        "observed",
        **{"from": job.state, "to": final.state},
        reason=reason,
        outcome=outcome,
        checks_used=final.checks_used,
        next_check_at=final.next_check_at,
    )


_REPORTED = frozenset({*_TERMINAL, State.NEEDS_OPERATOR})


def _visit(
    store: FollowUpStore,
    observer: Observer,
    job: FollowUp,
    *,
    clock: Callable[[], datetime],
    rng: random.Random,
    budget_left: bool,
) -> dict[str, Any]:
    task_id = job.task_id
    now = clock()
    if job.state in _TERMINAL:
        return _result(task_id, "skipped", state=job.state)
    due_for_expiry = now >= job.deadline and now >= job.updated_at
    if job.state not in _ACTIVE and not due_for_expiry:
        return _result(task_id, "skipped", state=job.state)
    if (
        not due_for_expiry
        and job.next_check_at is not None
        and now < job.next_check_at
        and now >= job.updated_at
    ):
        return _result(task_id, "not_due", state=job.state, next_check_at=job.next_check_at)
    if not due_for_expiry and not budget_left:
        return _result(task_id, "deferred", state=job.state)
    try:
        return _step(store, observer, job, clock=clock, rng=rng)
    except FollowUpError as exc:
        return _result(task_id, "error", error=str(exc))


class _CountingObserver:
    """Counts provider calls where they happen, so a probe whose result could
    not be saved (full disk) still uses the run's probe budget."""

    def __init__(self, inner: Observer) -> None:
        self.inner = inner
        self.probes = 0

    def probe(self, job: FollowUp, now: datetime) -> Probe:
        self.probes += 1
        return self.inner.probe(job, now)


def run_cycle(
    store: FollowUpStore,
    observer: Observer,
    *,
    clock: Callable[[], datetime] = _utcnow,
    rng: random.Random | None = None,
    max_observations: int = MAX_OBSERVATIONS_PER_CYCLE,
) -> dict[str, Any]:
    """Visit every stored task once; observe at most ``max_observations``."""
    rng = rng or random.SystemRandom()
    started = clock()
    results: list[dict[str, Any]] = []
    counted = _CountingObserver(observer)
    for task_id in store.task_ids():
        try:
            with store.lease(task_id):
                try:
                    job = store.load(task_id)
                except FollowUpStoreError as exc:
                    results.append(_result(task_id, "unavailable", error=str(exc)))
                    continue
                result = _visit(store, counted, job, clock=clock, rng=rng,
                                budget_left=counted.probes < max_observations)
                if result["action"] not in {"error", "clock_rollback"}:
                    current = store.load(task_id) if "to" in result else job
                    if current.state in _REPORTED:
                        # Idempotent: repairs a crash between task save and report.
                        try:
                            result["report"] = ensure_report(store, current, now=clock())
                        except ValueError as exc:  # pydantic ValidationError included
                            result["report_error"] = type(exc).__name__
                results.append(result)
        except LeaseBusy:
            results.append(_result(task_id, "busy"))
        except FollowUpStoreError as exc:
            results.append(_result(task_id, "unavailable", error=str(exc)))
    return {
        "kind": "mq-follow-up-cycle",
        "started_at": started,
        "observations": counted.probes,
        "results": results,
    }
