"""Phase-1 pure additions: counting an observation, scheduled re-entry, events."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from mq_agent.follow_up import (
    FollowUp,
    FollowUpError,
    FollowUpEvent,
    Observation,
    Outcome,
    Reason,
    State,
    observe,
    transition,
)

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
SHA = "a" * 40
ROOT = Path(__file__).resolve().parents[1]


def job(**updates) -> FollowUp:
    return FollowUp.model_validate(
        {
            "schema": "mq.follow-up.v1",
            "task_id": "fu-1",
            "kind": "github_pr",
            "owner": "operator-1",
            "state": "watching",
            "target": {"repo": "MCamner/mq-agent", "pull_request": 7, "head_sha": SHA},
            "completion": "pr_checks_passed",
            "created_at": NOW.isoformat(),
            "updated_at": NOW.isoformat(),
            "deadline": (NOW + timedelta(hours=1)).isoformat(),
            "max_checks": 3,
            "checks_used": 0,
            "next_check_at": NOW.isoformat(),
            **updates,
        }
    )


def snapshot(at: datetime, outcome: Outcome = Outcome.QUEUED) -> Observation:
    return Observation(
        repo="MCamner/mq-agent",
        pull_request=7,
        head_sha=SHA,
        observed_at=at,
        outcome=outcome,
    )


def test_observe_counts_one_check_and_schedules_the_next():
    later = NOW + timedelta(seconds=30)
    seen = observe(job(), snapshot(later), now=later, next_check_at=later + timedelta(minutes=2))
    assert seen.checks_used == 1
    assert seen.state == State.WATCHING
    assert seen.updated_at == later
    assert seen.next_check_at == later + timedelta(minutes=2)
    assert seen.last_observation is not None
    assert seen.last_observation.outcome == Outcome.QUEUED


@pytest.mark.parametrize(
    "record,obs_at,next_at,match",
    [
        (job(state="paused", next_check_at=None), NOW, NOW, "not observing"),
        (job(checks_used=3), NOW, NOW, "budget"),
        (job(), NOW + timedelta(seconds=1), NOW, "future"),
        (job(), NOW, NOW + timedelta(hours=1), "next check"),
        (job(), NOW, NOW - timedelta(seconds=1), "next check"),
    ],
)
def test_observe_refuses_unsafe_counts(record, obs_at, next_at, match):
    with pytest.raises(FollowUpError, match=match):
        observe(record, snapshot(obs_at), now=NOW, next_check_at=next_at)


def test_observe_refuses_after_deadline_and_clock_rollback():
    record = job(updated_at=(NOW + timedelta(minutes=5)).isoformat(),
                 next_check_at=(NOW + timedelta(minutes=5)).isoformat())
    with pytest.raises(FollowUpError, match="clock"):
        observe(record, snapshot(NOW), now=NOW, next_check_at=NOW)
    late = NOW + timedelta(hours=1)
    with pytest.raises(FollowUpError, match="deadline"):
        observe(job(), snapshot(late), now=late, next_check_at=late)


def test_transition_into_active_state_can_schedule_backoff():
    paused = job(state="paused", next_check_at=None)
    resumed = transition(
        paused, State.WATCHING, now=NOW, next_check_at=NOW + timedelta(minutes=4)
    )
    assert resumed.next_check_at == NOW + timedelta(minutes=4)
    # Default stays the event time, as in phase 0.
    assert transition(paused, State.WATCHING, now=NOW).next_check_at == NOW


def test_transition_rejects_a_schedule_for_inactive_or_out_of_range():
    with pytest.raises(FollowUpError, match="inactive"):
        transition(job(), State.PAUSED, now=NOW, next_check_at=NOW)
    with pytest.raises(FollowUpError, match="next check"):
        transition(
            job(),
            State.WAITING_EXTERNAL,
            now=NOW,
            next_check_at=NOW + timedelta(hours=2),
        )


def test_event_is_closed_and_bounded():
    event = FollowUpEvent(
        task_id="fu-1",
        at=NOW,
        from_state=State.WATCHING,
        to_state=State.NEEDS_OPERATOR,
        reason=Reason.AUTH_REQUIRED,
        outcome=Outcome.AUTH_REQUIRED,
        checks_used=2,
    )
    wire = json.loads(event.model_dump_json(by_alias=True))
    assert wire["schema"] == "mq.follow-up-event.v1"
    with pytest.raises(ValidationError):
        FollowUpEvent.model_validate({**wire, "detail": "raw gh stderr"})
    with pytest.raises(ValidationError):
        FollowUpEvent.model_validate({**wire, "reason": "anything goes"})


def test_event_schema_is_committed_and_packaged():
    schema = json.loads((ROOT / "schemas/follow_up_event.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    generated = FollowUpEvent.model_json_schema(by_alias=True)
    generated.update(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "https://mcamner.github.io/mq-agent/schemas/follow_up_event.schema.json",
            "title": "mq.follow-up-event.v1",
        }
    )
    assert schema == generated, "committed schema drifted from runtime model"
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert (
        '"schemas/follow_up_event.schema.json" = "mq_agent/schemas/follow_up_event.schema.json"'
        in pyproject
    )
    contract = json.loads((ROOT / ".mq/repo-contract.json").read_text())
    assert "mq.follow-up-event.v1" in contract["contracts"]
