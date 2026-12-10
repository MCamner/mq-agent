"""Follow-up contract and pure transitions; no I/O, polling or execution."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

SCHEMA_ID = "mq.follow-up.v1"
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]
Repo = Annotated[
    str,
    Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$"),
]
Sha = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
PositiveInt = Annotated[int, Field(strict=True, ge=1)]
# Commas appear in GitHub Actions matrix job names, e.g. "test (ubuntu, 3.12)".
CHECK_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9 ._(),/-]*$"
CheckName = Annotated[
    str,
    Field(min_length=1, max_length=128, pattern=CHECK_NAME_PATTERN),
]


class State(StrEnum):
    REGISTERED = "registered"
    WATCHING = "watching"
    WAITING_EXTERNAL = "waiting_external"
    NEEDS_OPERATOR = "needs_operator"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class Completion(StrEnum):
    PR_CHECKS_PASSED = "pr_checks_passed"
    PR_MERGED = "pr_merged"
    MAIN_VERIFIED = "main_verified"


class Outcome(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    CHECKS_PASSED = "checks_passed"
    CHECKS_FAILED = "checks_failed"
    CI_CANCELLED = "ci_cancelled"
    NETWORK_ERROR = "network_error"
    RATE_LIMITED = "rate_limited"
    AUTH_REQUIRED = "auth_required"
    PR_MERGED = "pr_merged"


class Reason(StrEnum):
    """Closed vocabulary for why a follow-up changed; never free text."""

    REGISTERED = "registered"
    OPERATOR_RESUME = "operator_resume"
    OPERATOR_PAUSE = "operator_pause"
    OPERATOR_CANCEL = "operator_cancel"
    OBSERVED = "observed"
    AWAITING_MERGE = "awaiting_merge"
    COMPLETION_VERIFIED = "completion_verified"
    CHECKS_FAILED = "checks_failed"
    CI_CANCELLED = "ci_cancelled"
    AUTH_REQUIRED = "auth_required"
    TARGET_NOT_FOUND = "target_not_found"
    GH_UNAVAILABLE = "gh_unavailable"
    REQUIREMENTS_UNKNOWN = "requirements_unknown"
    NO_REQUIRED_CHECKS = "no_required_checks"
    UNSUPPORTED_CHECK_IDENTITY = "unsupported_check_identity"
    AMBIGUOUS_CHECK_IDENTITY = "ambiguous_check_identity"
    HEAD_CHANGED = "head_changed"
    PR_CLOSED_UNMERGED = "pr_closed_unmerged"
    MAIN_MOVED = "main_moved"
    EVIDENCE_STALE = "evidence_stale"
    ADAPTER_ERROR = "adapter_error"
    BUDGET_EXHAUSTED = "budget_exhausted"
    DEADLINE_REACHED = "deadline_reached"


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Target(_Record):
    repo: Repo
    pull_request: PositiveInt
    head_sha: Sha


class Check(_Record):
    # Technical check identity, never a tool log or arbitrary notification body.
    name: CheckName
    sha: Sha
    result: Literal["passed", "pending", "failed", "cancelled", "skipped"]
    run_id: PositiveInt
    completed_at: AwareDatetime | None = None


class Observation(_Record):
    repo: Repo
    pull_request: PositiveInt
    head_sha: Sha
    observed_at: AwareDatetime
    outcome: Outcome
    requirements_complete: Annotated[bool, Field(strict=True)] = False
    required_checks: Annotated[tuple[CheckName, ...], Field(max_length=100)] = ()
    checks: Annotated[tuple[Check, ...], Field(max_length=100)] = ()
    pr_merged: Annotated[bool, Field(strict=True)] = False
    merge_sha: Sha | None = None
    main_sha: Sha | None = None

    @model_validator(mode="after")
    def unique_checks(self) -> Observation:
        names = [check.name for check in self.checks]
        if len(set(names)) != len(names) or len(set(self.required_checks)) != len(
            self.required_checks
        ):
            raise ValueError("duplicate check identity")
        if self.pr_merged != (self.merge_sha is not None):
            raise ValueError("merge flag and merge revision must agree")
        return self


class FollowUp(_Record):
    schema_id: Literal["mq.follow-up.v1"] = Field(alias="schema")
    task_id: Identifier
    kind: Literal["github_pr"]
    owner: Identifier
    state: State = State.REGISTERED
    target: Target
    completion: Completion
    created_at: AwareDatetime
    updated_at: AwareDatetime
    deadline: AwareDatetime
    max_checks: Annotated[int, Field(strict=True, ge=1, le=10_000)]
    checks_used: Annotated[int, Field(strict=True, ge=0)] = 0
    max_evidence_age_seconds: Annotated[int, Field(strict=True, ge=1, le=900)] = 300
    max_check_age_seconds: Annotated[int, Field(strict=True, ge=1, le=604_800)] = 86_400
    next_check_at: AwareDatetime | None = None
    workflow_run_id: Identifier | None = None
    last_observation: Observation | None = None

    @model_validator(mode="after")
    def consistent_record(self) -> FollowUp:
        if not self.created_at < self.deadline <= self.created_at + timedelta(days=7):
            raise ValueError("deadline must be within seven days of creation")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at precedes creation")
        if self.checks_used > self.max_checks:
            raise ValueError("checks_used exceeds budget")
        active = self.state in {State.WATCHING, State.WAITING_EXTERNAL}
        if active != (self.next_check_at is not None):
            raise ValueError("only active observations have a next check time")
        if (
            self.next_check_at is not None
            and not self.updated_at <= self.next_check_at < self.deadline
        ):
            raise ValueError("next check must be between update and deadline")
        if self.state == State.EXPIRED and self.updated_at < self.deadline:
            raise ValueError("expired record precedes deadline")
        if self.state == State.COMPLETED and not completion_satisfied(
            self, now=self.updated_at
        ):
            raise ValueError("completed record lacks completion evidence")
        return self


class FollowUpEvent(_Record):
    """One bounded journal entry: a state change or a counted observation."""

    schema_id: Literal["mq.follow-up-event.v1"] = Field(
        default="mq.follow-up-event.v1", alias="schema"
    )
    task_id: Identifier
    at: AwareDatetime
    from_state: State | None
    to_state: State
    reason: Reason
    outcome: Outcome | None = None
    checks_used: Annotated[int, Field(strict=True, ge=0, le=10_000)]


class FollowUpError(ValueError):
    """An event cannot change this follow-up record safely."""


_ACTIVE = frozenset({State.WATCHING, State.WAITING_EXTERNAL})
_TERMINAL = frozenset({State.COMPLETED, State.FAILED, State.CANCELLED, State.EXPIRED})
_TRANSITIONS: dict[State, frozenset[State]] = {
    State.REGISTERED: frozenset(
        {State.WATCHING, State.PAUSED, State.CANCELLED, State.EXPIRED}
    ),
    State.WATCHING: frozenset(
        {State.WAITING_EXTERNAL, State.NEEDS_OPERATOR, State.PAUSED, *_TERMINAL}
    ),
    State.WAITING_EXTERNAL: frozenset(
        {State.WATCHING, State.NEEDS_OPERATOR, State.PAUSED, *_TERMINAL}
    ),
    State.NEEDS_OPERATOR: frozenset(
        {State.WATCHING, State.PAUSED, State.CANCELLED, State.EXPIRED}
    ),
    State.PAUSED: frozenset({State.WATCHING, State.CANCELLED, State.EXPIRED}),
    **{state: frozenset() for state in _TERMINAL},
}


def _aware(now: datetime) -> datetime:
    if now.tzinfo is None or now.utcoffset() is None:
        raise FollowUpError("now must be timezone aware")
    return now.astimezone(UTC)


def completion_satisfied(job: FollowUp, *, now: datetime) -> bool:
    """Verify structural evidence, not its authenticity; adapters remain trusted."""
    when = _aware(now)
    observation = job.last_observation
    if observation is None or when >= job.deadline:
        return False
    age = (when - observation.observed_at).total_seconds()
    if not 0 <= age <= job.max_evidence_age_seconds:
        return False
    if (observation.repo, observation.pull_request, observation.head_sha) != (
        job.target.repo,
        job.target.pull_request,
        job.target.head_sha,
    ):
        return False
    if observation.outcome not in {Outcome.CHECKS_PASSED, Outcome.PR_MERGED}:
        return False
    if job.completion == Completion.PR_MERGED:
        return observation.pr_merged and observation.merge_sha is not None
    if observation.outcome != Outcome.CHECKS_PASSED:
        return False
    expected_sha = job.target.head_sha
    if job.completion == Completion.MAIN_VERIFIED:
        if not observation.pr_merged or observation.main_sha != observation.merge_sha:
            return False
        if observation.merge_sha is None:
            return False
        expected_sha = observation.merge_sha
    if not observation.requirements_complete or not observation.required_checks:
        return False
    by_name = {check.name: check for check in observation.checks}
    for name in observation.required_checks:
        check = by_name.get(name)
        if check is None or check.sha != expected_sha or check.result != "passed":
            return False
        completed_at = check.completed_at
        if completed_at is None or completed_at > observation.observed_at:
            return False
        if not 0 <= (when - completed_at).total_seconds() <= job.max_check_age_seconds:
            return False
    return True


def _schedule(job: FollowUp, when: datetime, next_check_at: datetime) -> datetime:
    scheduled = _aware(next_check_at)
    if not when <= scheduled < job.deadline:
        raise FollowUpError("next check must be between now and the deadline")
    return scheduled


def observe(
    job: FollowUp, observation: Observation, *, now: datetime, next_check_at: datetime
) -> FollowUp:
    """Count one source check, keep its snapshot and schedule the next one.

    The state does not change here; the caller decides a transition separately.
    """
    when = _aware(now)
    if job.state not in _ACTIVE:
        raise FollowUpError(f"task is not observing: {job.state}")
    if when < job.updated_at:
        raise FollowUpError("clock precedes last update")
    if when >= job.deadline:
        raise FollowUpError("deadline reached; expire or cancel the task")
    if job.checks_used >= job.max_checks:
        raise FollowUpError("check budget exhausted")
    if observation.observed_at > when:
        raise FollowUpError("observation is from the future")
    scheduled = _schedule(job, when, next_check_at)
    payload = job.model_dump(by_alias=True)
    payload.update(
        checks_used=job.checks_used + 1,
        updated_at=when,
        next_check_at=scheduled,
        last_observation=observation.model_dump(),
    )
    return FollowUp.model_validate(payload)


def transition(
    job: FollowUp,
    destination: State,
    *,
    now: datetime,
    next_check_at: datetime | None = None,
) -> FollowUp:
    """Return a validated new record; never resume a workflow or touch a store."""
    when = _aware(now)
    if destination not in _TRANSITIONS[job.state]:
        raise FollowUpError(f"forbidden transition: {job.state} -> {destination}")
    if when < job.updated_at:
        raise FollowUpError("clock precedes last update")
    if destination == State.EXPIRED:
        if when < job.deadline:
            raise FollowUpError("deadline has not been reached")
    elif when >= job.deadline and destination != State.CANCELLED:
        raise FollowUpError("deadline reached; expire or cancel the task")
    if destination in _ACTIVE and job.checks_used >= job.max_checks:
        raise FollowUpError("check budget exhausted")
    if destination == State.COMPLETED and not completion_satisfied(job, now=when):
        raise FollowUpError("completion evidence is missing, stale or mismatched")
    if destination in _ACTIVE:
        scheduled: datetime | None = _schedule(job, when, next_check_at or when)
    elif next_check_at is not None:
        raise FollowUpError("an inactive state has no next check")
    else:
        scheduled = None
    payload = job.model_dump(by_alias=True)
    payload.update(state=destination, updated_at=when, next_check_at=scheduled)
    return FollowUp.model_validate(payload)
