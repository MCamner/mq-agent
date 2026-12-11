"""Phase-2 follow-up report and delivery contracts; pure, no I/O.

A report is an immutable snapshot of one stopping point of a task: a final
state or a request for the operator. Its id is derived from the task, the
state and the time of that state change, so the same stopping point always
yields the same id and is never reported twice. A report describes evidence
as of ``result_at``; it is not a statement about current health.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from .follow_up import (
    CheckName,
    Completion,
    FollowUp,
    Identifier,
    Outcome,
    PositiveInt,
    Reason,
    Sha,
    State,
    Target,
    _Record,
)

REPORT_SCHEMA = "mq.follow-up-report.v1"
DELIVERY_SCHEMA = "mq.follow-up-delivery.v1"
ReportId = Annotated[str, Field(pattern=r"^r[0-9a-f]{32}$")]
EvidenceUrl = Annotated[
    str,
    Field(
        max_length=300,
        pattern=r"^https://github\.com/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}"
        r"/(pull/[0-9]+|commit/[0-9a-f]{40}|runs/[0-9]+)$",
    ),
]
_REPORTED = frozenset(
    {State.COMPLETED, State.FAILED, State.CANCELLED, State.EXPIRED, State.NEEDS_OPERATOR}
)
# A cancellation is the operator's own act; telling them about it is noise.
_NOTIFY = frozenset({State.COMPLETED, State.FAILED, State.EXPIRED, State.NEEDS_OPERATOR})


class Channel(StrEnum):
    MACOS_NOTIFICATION = "macos_notification"


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"


class Evidence(_Record):
    kind: Literal["pull_request", "commit", "check_run"]
    url: EvidenceUrl


class ReportCheck(_Record):
    name: CheckName
    sha: Sha
    result: Literal["passed", "pending", "failed", "cancelled", "skipped"]
    run_id: PositiveInt


class FollowUpReport(_Record):
    schema_id: Literal["mq.follow-up-report.v1"] = Field(default="mq.follow-up-report.v1", alias="schema")
    report_id: ReportId
    task_id: Identifier
    owner: Identifier
    kind: Literal["final", "needs_operator"]
    state: State
    reason: Reason | None
    target: Target
    completion: Completion
    verified_revision: Sha | None
    result_at: AwareDatetime
    observed_at: AwareDatetime | None
    outcome: Outcome | None
    checks: Annotated[tuple[ReportCheck, ...], Field(max_length=100)] = ()
    blocking_checks: Annotated[tuple[CheckName, ...], Field(max_length=100)] = ()
    evidence: Annotated[tuple[Evidence, ...], Field(max_length=102)] = ()
    checks_used: Annotated[int, Field(strict=True, ge=0, le=10_000)]
    max_checks: Annotated[int, Field(strict=True, ge=1, le=10_000)]
    deadline: AwareDatetime
    generated_at: AwareDatetime

    @model_validator(mode="after")
    def consistent_report(self) -> FollowUpReport:
        if self.state not in _REPORTED:
            raise ValueError("only stopping states are reported")
        if (self.kind == "needs_operator") != (self.state == State.NEEDS_OPERATOR):
            raise ValueError("kind and state disagree")
        if (self.verified_revision is not None) != (self.state == State.COMPLETED):
            raise ValueError("a verified revision belongs to completed reports only")
        if self.generated_at < self.result_at:
            raise ValueError("report generated before its result")
        return self


class Delivery(_Record):
    """Delivery state of one report on one channel; separate from the task."""

    schema_id: Literal["mq.follow-up-delivery.v1"] = Field(
        default="mq.follow-up-delivery.v1", alias="schema"
    )
    delivery_id: Annotated[str, Field(pattern=r"^r[0-9a-f]{32}\.[a-z_]{1,40}$")]
    report_id: ReportId
    task_id: Identifier
    channel: Channel
    status: DeliveryStatus
    created_at: AwareDatetime
    attempts: Annotated[int, Field(strict=True, ge=0, le=20)] = 0
    max_attempts: Annotated[int, Field(strict=True, ge=1, le=20)] = 5
    next_attempt_at: AwareDatetime | None = None
    last_attempt_at: AwareDatetime | None = None
    last_error: Literal["transient", "permanent"] | None = None
    delivered_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def consistent_delivery(self) -> Delivery:
        if self.delivery_id != f"{self.report_id}.{self.channel.value}":
            raise ValueError("delivery id must be report id and channel")
        if self.attempts > self.max_attempts:
            raise ValueError("attempts exceed budget")
        if (self.status == DeliveryStatus.PENDING) != (self.next_attempt_at is not None):
            raise ValueError("only pending deliveries have a next attempt")
        if (self.status == DeliveryStatus.DELIVERED) != (self.delivered_at is not None):
            raise ValueError("delivered_at is the delivery receipt")
        return self


def report_id(job: FollowUp) -> str:
    """Stable key of one stopping point: task, state and state-change time."""
    key = f"{job.task_id}\n{job.state.value}\n{job.updated_at.isoformat()}"
    return "r" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]


def should_notify(report: FollowUpReport) -> bool:
    return report.state in _NOTIFY


def _verified_revision(job: FollowUp) -> str | None:
    if job.state != State.COMPLETED:
        return None
    if job.completion == Completion.PR_CHECKS_PASSED:
        return job.target.head_sha
    observation = job.last_observation
    return observation.merge_sha if observation else None


def reported_outcome(job: FollowUp) -> Outcome | None:
    """The last outcome as a claim about the target, or None if it is none."""
    observation = job.last_observation
    if observation is None or observation.head_sha != job.target.head_sha:
        # A snapshot of another head says nothing about the target.
        return None
    if (
        observation.outcome == Outcome.RUNNING
        and not observation.requirements_complete
        and job.completion != Completion.PR_MERGED
    ):
        # The adapter stopped before it read CI; "running" is its placeholder.
        return None
    return observation.outcome


def build_report(
    job: FollowUp, *, reason: Reason | None, generated_at: datetime
) -> FollowUpReport:
    if job.state not in _REPORTED:
        raise ValueError(f"no report for an active or registered task: {job.state}")
    repo = job.target.repo
    base = f"https://github.com/{repo}"
    observation = job.last_observation
    revision = _verified_revision(job)
    evidence: list[dict[str, str]] = [
        {"kind": "pull_request", "url": f"{base}/pull/{job.target.pull_request}"},
        {"kind": "commit", "url": f"{base}/commit/{revision or job.target.head_sha}"},
    ]
    checks: list[dict[str, object]] = []
    blocking: list[str] = []
    # A snapshot of another head says nothing about the target: no verdict.
    about_target = observation is not None and observation.head_sha == job.target.head_sha
    if observation is not None and about_target:  # narrows the type for mypy
        by_name = {check.name: check for check in observation.checks}
        for name in observation.required_checks:
            check = by_name.get(name)
            if check is None or check.result != "passed":
                blocking.append(name)
        for check in observation.checks:
            checks.append(
                {"name": check.name, "sha": check.sha, "result": check.result,
                 "run_id": check.run_id}
            )
            evidence.append({"kind": "check_run", "url": f"{base}/runs/{check.run_id}"})
    if job.state == State.COMPLETED:
        blocking = []
    return FollowUpReport.model_validate(
        {
            "report_id": report_id(job),
            "task_id": job.task_id,
            "owner": job.owner,
            "kind": "needs_operator" if job.state == State.NEEDS_OPERATOR else "final",
            "state": job.state,
            "reason": reason,
            "target": job.target,
            "completion": job.completion,
            "verified_revision": revision,
            "result_at": job.updated_at,
            "observed_at": observation.observed_at if observation else None,
            "outcome": reported_outcome(job),
            "checks": checks,
            "blocking_checks": blocking,
            "evidence": evidence,
            "checks_used": job.checks_used,
            "max_checks": job.max_checks,
            "deadline": job.deadline,
            "generated_at": generated_at,
        }
    )
