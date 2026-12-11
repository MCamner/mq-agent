"""Phase-3 operations: scheduler registration, heartbeat, status and doctor.

mq-agent does not read launchd or any other scheduler. An installer (for
example macos-scripts) *registers* the interval at which it promises to call
`mq-agent follow-up run`, and unregisters on disable. With no registration
the scheduler is "disabled", which is a valid state, not a fault. With a
registration and no recent heartbeat it is "stale" or "stuck", which is a
fault. That keeps the scheduler's mechanics in the scheduler's repo and the
verdict in mq-agent.

`build_status()` is the structured result for HAL (`mq.follow-up-status.v1`).
It contains no filesystem paths, prompts, logs or tokens.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field

from .follow_up import (
    Completion,
    FollowUp,
    Identifier,
    Outcome,
    PositiveInt,
    Reason,
    Repo,
    Sha,
    State,
    _Record,
)
from .follow_up_report import Channel, DeliveryStatus
from .follow_up_store import (
    FollowUpStore,
    FollowUpStoreError,
    Heartbeat,
    SchedulerRegistration,
    Settings,
)

STATUS_SCHEMA = "mq.follow-up-status.v1"
MAX_STATUS_TASKS = 200
_MIN_STALE_SECONDS = 900
_DELIVERY_OVERDUE_SECONDS = 3600
_ACTIVE = frozenset({State.REGISTERED, State.WATCHING, State.WAITING_EXTERNAL})
_OPEN = frozenset({*_ACTIVE, State.NEEDS_OPERATOR, State.PAUSED})

Severity = Literal["info", "warning", "broken"]
FindingCode = Literal[
    "scheduler_disabled",
    "active_tasks_without_scheduler",
    "scheduler_stale",
    "run_stuck",
    "run_in_progress",
    "record_unavailable",
    "needs_operator",
    "delivery_failed",
    "delivery_overdue",
    "delivery_unavailable",
    "journal_unavailable",
    "heartbeat_unavailable",
    "settings_unavailable",
    "last_run_problems",
]


SchedulerState = Literal["disabled", "never_ran", "ok", "running", "stale", "stuck"]


class SchedulerView(_Record):
    state: SchedulerState
    interval_seconds: Annotated[int, Field(strict=True, ge=60, le=3600)] | None = None
    registered_at: AwareDatetime | None = None


class HeartbeatView(_Record):
    started_at: AwareDatetime
    finished_at: AwareDatetime | None
    observations: Annotated[int, Field(strict=True, ge=0)] | None
    deliveries_attempted: Annotated[int, Field(strict=True, ge=0)] | None
    problems: Annotated[int, Field(strict=True, ge=0)] | None


class TaskView(_Record):
    task_id: Identifier
    state: State
    repo: Repo
    pull_request: PositiveInt
    head_sha: Sha
    completion: Completion
    checks_used: Annotated[int, Field(strict=True, ge=0)]
    max_checks: Annotated[int, Field(strict=True, ge=1)]
    updated_at: AwareDatetime
    next_check_at: AwareDatetime | None
    deadline: AwareDatetime
    last_observed_at: AwareDatetime | None
    last_outcome: Outcome | None
    last_reason: Reason | None
    report_id: Annotated[str, Field(pattern=r"^r[0-9a-f]{32}$")] | None
    deliveries: dict[Channel, DeliveryStatus] = Field(default_factory=dict)


class DeliverySummary(_Record):
    pending: Annotated[int, Field(strict=True, ge=0)] = 0
    delivered: Annotated[int, Field(strict=True, ge=0)] = 0
    failed: Annotated[int, Field(strict=True, ge=0)] = 0
    overdue: Annotated[int, Field(strict=True, ge=0)] = 0


class Finding(_Record):
    code: FindingCode
    severity: Severity
    task_id: Identifier | None = None
    count: Annotated[int, Field(strict=True, ge=1)] | None = None


class FollowUpStatus(_Record):
    schema_id: Literal["mq.follow-up-status.v1"] = Field(
        default="mq.follow-up-status.v1", alias="schema"
    )
    generated_at: AwareDatetime
    overall: Literal["ok", "degraded", "broken"]
    scheduler: SchedulerView
    heartbeat: HeartbeatView | None
    notifications: dict[Channel, AwareDatetime]
    task_counts: dict[State, Annotated[int, Field(strict=True, ge=0)]]
    tasks: Annotated[tuple[TaskView, ...], Field(max_length=MAX_STATUS_TASKS)]
    tasks_truncated: Annotated[bool, Field(strict=True)] = False
    unavailable: Annotated[tuple[Identifier, ...], Field(max_length=1000)] = ()
    deliveries: DeliverySummary
    findings: Annotated[tuple[Finding, ...], Field(max_length=1000)] = ()


# -- registration and heartbeat --------------------------------------------
def register_scheduler(store: FollowUpStore, *, interval_seconds: int, now: datetime) -> None:
    """Re-registering the same interval keeps the original time, so a broken
    scheduler that is re-registered at every login still turns stale."""
    with store.lease("settings", "settings"):
        settings = store.load_settings()
        current = settings.scheduler
        if current is not None and current.interval_seconds == interval_seconds:
            return
        registration = SchedulerRegistration(
            interval_seconds=interval_seconds, registered_at=now
        )
        store.save_settings(settings.model_copy(update={"scheduler": registration}))


def unregister_scheduler(store: FollowUpStore) -> None:
    """Record that no scheduler calls `run`. Tasks and reports are untouched."""
    with store.lease("settings", "settings"):
        settings = store.load_settings()
        store.save_settings(settings.model_copy(update={"scheduler": None}))


def record_run_start(store: FollowUpStore, *, now: datetime) -> str:
    run_id = secrets.token_hex(8)
    with store.lease("heartbeat", "heartbeat"):
        store.save_heartbeat(Heartbeat(run_id=run_id, started_at=now))
    return run_id


def record_run_finish(
    store: FollowUpStore,
    *,
    run_id: str,
    now: datetime,
    cycle: dict[str, Any],
    deliveries: dict[str, Any] | None,
) -> None:
    """Finish this run's heartbeat. A newer overlapping run's is left alone."""
    rows = list(cycle["results"]) + list(deliveries["results"] if deliveries else [])
    problems = sum(
        1 for row in rows if row["action"] in {"unavailable", "error"} or row.get("report_error")
    )
    with store.lease("heartbeat", "heartbeat"):
        current = store.load_heartbeat()
        if current is None or current.run_id != run_id:
            return
        store.save_heartbeat(
            current.model_copy(
                update={
                    "finished_at": now,
                    "observations": int(cycle["observations"]),
                    "deliveries_attempted": int(deliveries["attempted"])
                    if deliveries is not None
                    else None,
                    "problems": problems,
                }
            )
        )


# -- status ----------------------------------------------------------------
def _scheduler_view(
    registration: SchedulerRegistration | None, heartbeat: Heartbeat | None, now: datetime
) -> SchedulerView:
    if registration is None:
        return SchedulerView(state="disabled")
    limit = timedelta(seconds=max(_MIN_STALE_SECONDS, 3 * registration.interval_seconds))

    def view(state: SchedulerState) -> SchedulerView:
        return SchedulerView(
            state=state,
            interval_seconds=registration.interval_seconds,
            registered_at=registration.registered_at,
        )

    ran_since = heartbeat is not None and heartbeat.started_at >= registration.registered_at
    if heartbeat is not None and heartbeat.finished_at is None and ran_since:
        # An unfinished run from before this registration is not this scheduler's.
        return view("running" if now - heartbeat.started_at <= limit else "stuck")
    last = heartbeat.started_at if heartbeat and ran_since else registration.registered_at
    if now - last > limit:
        return view("stale")
    return view("ok" if ran_since else "never_ran")


def _task_view(
    store: FollowUpStore, job: FollowUp, deliveries: dict[str, Any]
) -> tuple[TaskView, bool]:
    try:
        events = store.events(job.task_id)
        journal_ok = True
    except FollowUpStoreError:
        events, journal_ok = [], False
    reason = next((e.reason for e in reversed(events) if e.to_state == job.state), None)
    reports = store.reports_for(job.task_id)
    report = reports[-1] if reports else None
    channels = {
        d.channel: d.status
        for d in deliveries.get(job.task_id, [])
        if report is not None and d.report_id == report.report_id
    }
    observation = job.last_observation
    return TaskView(
        task_id=job.task_id,
        state=job.state,
        repo=job.target.repo,
        pull_request=job.target.pull_request,
        head_sha=job.target.head_sha,
        completion=job.completion,
        checks_used=job.checks_used,
        max_checks=job.max_checks,
        updated_at=job.updated_at,
        next_check_at=job.next_check_at,
        deadline=job.deadline,
        last_observed_at=observation.observed_at if observation else None,
        # Another head's snapshot is no verdict on the target (as in the report).
        last_outcome=observation.outcome
        if observation and observation.head_sha == job.target.head_sha
        else None,
        last_reason=reason,
        report_id=report.report_id if report else None,
        deliveries=channels,
    ), journal_ok


def build_status(store: FollowUpStore, *, now: datetime) -> FollowUpStatus:
    """Read-only snapshot of the follow-up store for HAL and doctor."""
    findings: list[Finding] = []
    try:
        settings = store.load_settings()
    except FollowUpStoreError:
        settings = Settings()
        findings.append(Finding(code="settings_unavailable", severity="broken"))
    try:
        heartbeat = store.load_heartbeat()
    except FollowUpStoreError:
        heartbeat = None
        findings.append(Finding(code="heartbeat_unavailable", severity="broken"))
    scheduler = _scheduler_view(settings.scheduler, heartbeat, now)

    jobs: list[FollowUp] = []
    unavailable: list[str] = []
    for task_id in store.task_ids():
        try:
            jobs.append(store.load(task_id))
        except FollowUpStoreError:
            unavailable.append(task_id)

    by_task: dict[str, list[Any]] = {}
    summary = {"pending": 0, "delivered": 0, "failed": 0, "overdue": 0}
    bad_deliveries = 0
    for delivery_id in store.delivery_ids():
        try:
            delivery = store.load_delivery(delivery_id)
        except FollowUpStoreError:
            bad_deliveries += 1
            continue
        by_task.setdefault(delivery.task_id, []).append(delivery)
        summary[delivery.status.value] += 1
        if (
            delivery.status == DeliveryStatus.PENDING
            and delivery.next_attempt_at is not None
            and (now - delivery.next_attempt_at).total_seconds() > _DELIVERY_OVERDUE_SECONDS
        ):
            summary["overdue"] += 1

    counts: dict[State, int] = {}
    for job in jobs:
        counts[job.state] = counts.get(job.state, 0) + 1
    ordered = sorted(
        jobs, key=lambda j: (j.state not in _OPEN, -j.updated_at.timestamp(), j.task_id)
    )
    views: list[TaskView] = []
    for job in ordered[:MAX_STATUS_TASKS]:
        view, journal_ok = _task_view(store, job, by_task)
        views.append(view)
        if not journal_ok:
            findings.append(
                Finding(code="journal_unavailable", severity="broken", task_id=job.task_id)
            )
    if heartbeat is not None and heartbeat.problems:
        findings.append(
            Finding(code="last_run_problems", severity="warning", count=heartbeat.problems)
        )

    if scheduler.state == "disabled":
        if any(job.state in _ACTIVE for job in jobs):
            findings.append(Finding(code="active_tasks_without_scheduler", severity="warning"))
        else:
            findings.append(Finding(code="scheduler_disabled", severity="info"))
    elif scheduler.state == "stale":
        findings.append(Finding(code="scheduler_stale", severity="broken"))
    elif scheduler.state == "stuck":
        findings.append(Finding(code="run_stuck", severity="broken"))
    elif scheduler.state == "running":
        findings.append(Finding(code="run_in_progress", severity="info"))
    if unavailable:
        findings.append(
            Finding(code="record_unavailable", severity="broken", count=len(unavailable))
        )
    for job in jobs:
        if job.state == State.NEEDS_OPERATOR:
            findings.append(Finding(code="needs_operator", severity="warning", task_id=job.task_id))
    if summary["failed"]:
        findings.append(
            Finding(code="delivery_failed", severity="warning", count=summary["failed"])
        )
    if summary["overdue"]:
        findings.append(
            Finding(code="delivery_overdue", severity="warning", count=summary["overdue"])
        )
    if bad_deliveries:
        findings.append(
            Finding(code="delivery_unavailable", severity="broken", count=bad_deliveries)
        )

    severities = {f.severity for f in findings}
    overall: Literal["ok", "degraded", "broken"] = (
        "broken" if "broken" in severities else "degraded" if "warning" in severities else "ok"
    )
    return FollowUpStatus(
        generated_at=now,
        overall=overall,
        scheduler=scheduler,
        heartbeat=HeartbeatView(**heartbeat.model_dump(exclude={"run_id"})) if heartbeat else None,
        notifications=dict(settings.channels),
        task_counts=counts,
        tasks=tuple(views),
        tasks_truncated=len(ordered) > MAX_STATUS_TASKS,
        unavailable=tuple(unavailable),
        deliveries=DeliverySummary(**summary),
        findings=tuple(findings),
    )
