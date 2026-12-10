"""Independent phase-0 fixtures: no network, clock, store or real credentials."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError as SchemaValidationError
from pydantic import ValidationError

from mq_agent.follow_up import (
    FollowUp,
    FollowUpError,
    State,
    completion_satisfied,
    transition,
)

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
SHA = "a" * 40
MERGED = "b" * 40
ROOT = Path(__file__).resolve().parents[1]
# Contractual transition table, deliberately specified independently of the module.
ALLOWED = {
    "registered": {"watching", "paused", "cancelled", "expired"},
    "watching": {
        "waiting_external",
        "needs_operator",
        "paused",
        "completed",
        "failed",
        "cancelled",
        "expired",
    },
    "waiting_external": {
        "watching",
        "needs_operator",
        "paused",
        "completed",
        "failed",
        "cancelled",
        "expired",
    },
    "needs_operator": {"watching", "paused", "cancelled", "expired"},
    "paused": {"watching", "cancelled", "expired"},
    "completed": set(),
    "failed": set(),
    "cancelled": set(),
    "expired": set(),
}


def observation(**updates):
    return {
        "repo": "MCamner/mq-agent",
        "pull_request": 491,
        "head_sha": SHA,
        "observed_at": NOW.isoformat(),
        "outcome": "checks_passed",
        "requirements_complete": True,
        "required_checks": ["test", "smoke"],
        "checks": [
            {
                "name": "test",
                "sha": SHA,
                "result": "passed",
                "run_id": 12,
                "completed_at": NOW.isoformat(),
            },
            {
                "name": "smoke",
                "sha": SHA,
                "result": "passed",
                "run_id": 13,
                "completed_at": NOW.isoformat(),
            },
        ],
        "pr_merged": False,
        "merge_sha": None,
        "main_sha": None,
        **updates,
    }


def payload(**updates):
    return {
        "schema": "mq.follow-up.v1",
        "task_id": "followup_20261210_001",
        "kind": "github_pr",
        "owner": "operator-1",
        "state": "watching",
        "target": {"repo": "MCamner/mq-agent", "pull_request": 491, "head_sha": SHA},
        "completion": "pr_checks_passed",
        "created_at": NOW.isoformat(),
        "updated_at": NOW.isoformat(),
        "deadline": (NOW + timedelta(hours=24)).isoformat(),
        "max_checks": 100,
        "checks_used": 1,
        "max_evidence_age_seconds": 300,
        "next_check_at": NOW.isoformat(),
        "workflow_run_id": None,
        "last_observation": observation(),
        **updates,
    }


def test_fresh_right_head_completes_without_mutating_the_input():
    job = FollowUp.model_validate(payload())
    done = transition(job, State.COMPLETED, now=NOW)
    assert done.state == State.COMPLETED and done.next_check_at is None
    assert job.state == State.WATCHING
    assert done.last_observation == job.last_observation


@pytest.mark.parametrize(
    "bad",
    [
        observation(head_sha="c" * 40),
        observation(repo="MCamner/mq-mcp"),
        observation(pull_request=492),
        observation(observed_at=(NOW - timedelta(seconds=301)).isoformat()),
        observation(observed_at=(NOW + timedelta(seconds=1)).isoformat()),
        observation(requirements_complete=False),
        observation(required_checks=[]),
        observation(checks=[]),
        observation(
            checks=[
                {"name": name, "sha": SHA, "result": "passed", "run_id": 12}
                for name in ["test", "smoke"]
            ]
        ),
        observation(
            checks=[
                {
                    "name": name,
                    "sha": SHA,
                    "result": "passed",
                    "run_id": 12,
                    "completed_at": (NOW - timedelta(days=2)).isoformat(),
                }
                for name in ["test", "smoke"]
            ]
        ),
        observation(
            checks=[
                {
                    "name": name,
                    "sha": SHA,
                    "result": "passed",
                    "run_id": 12,
                    "completed_at": (NOW + timedelta(seconds=1)).isoformat(),
                }
                for name in ["test", "smoke"]
            ]
        ),
        observation(
            checks=[
                {
                    "name": "test",
                    "sha": SHA,
                    "result": "passed",
                    "run_id": 12,
                    "completed_at": NOW.isoformat(),
                }
            ]
        ),
        observation(
            checks=[
                {
                    "name": name,
                    "sha": "c" * 40,
                    "result": "passed",
                    "run_id": 12,
                    "completed_at": NOW.isoformat(),
                }
                for name in ["test", "smoke"]
            ]
        ),
        observation(
            checks=[
                {
                    "name": name,
                    "sha": SHA,
                    "result": "cancelled",
                    "run_id": 12,
                    "completed_at": NOW.isoformat(),
                }
                for name in ["test", "smoke"]
            ]
        ),
        *[
            observation(outcome=outcome)
            for outcome in [
                "queued",
                "running",
                "network_error",
                "rate_limited",
                "auth_required",
                "checks_failed",
                "ci_cancelled",
            ]
        ],
    ],
)
def test_bad_or_missing_evidence_never_means_complete(bad):
    job = FollowUp.model_validate(payload(last_observation=bad))
    assert not completion_satisfied(job, now=NOW)
    with pytest.raises(FollowUpError, match="completion evidence"):
        transition(job, State.COMPLETED, now=NOW)


def test_missing_observation_never_means_complete():
    job = FollowUp.model_validate(payload(last_observation=None))
    assert not completion_satisfied(job, now=NOW)


@pytest.mark.parametrize(
    "goal,obs,expected",
    [
        ("pr_merged", observation(), False),
        (
            "pr_merged",
            observation(outcome="pr_merged", pr_merged=True, merge_sha=MERGED),
            True,
        ),
        ("main_verified", observation(pr_merged=True, merge_sha=MERGED), False),
        (
            "main_verified",
            observation(pr_merged=True, merge_sha=MERGED, main_sha="c" * 40),
            False,
        ),
        (
            "main_verified",
            observation(pr_merged=True, merge_sha=MERGED, main_sha=MERGED),
            False,
        ),
        (
            "main_verified",
            observation(
                pr_merged=True,
                merge_sha=MERGED,
                main_sha=MERGED,
                checks=[
                    {
                        "name": name,
                        "sha": MERGED,
                        "result": "passed",
                        "run_id": 14,
                        "completed_at": NOW.isoformat(),
                    }
                    for name in ["test", "smoke"]
                ],
            ),
            True,
        ),
    ],
)
def test_pr_green_merge_and_verified_main_are_separate_goals(goal, obs, expected):
    job = FollowUp.model_validate(payload(completion=goal, last_observation=obs))
    assert completion_satisfied(job, now=NOW) is expected


@pytest.mark.parametrize("source", list(ALLOWED))
@pytest.mark.parametrize("destination", list(ALLOWED))
def test_every_state_pair_against_the_contract_table(source, destination):
    data = payload(state=source)
    if source not in {"watching", "waiting_external"}:
        data["next_check_at"] = None
    if source == "expired":
        data["updated_at"] = data["deadline"]
    job = FollowUp.model_validate(data)
    when = NOW + timedelta(hours=24) if destination == "expired" else NOW
    if destination in ALLOWED[source]:
        assert transition(job, State(destination), now=when).state.value == destination
    else:
        with pytest.raises(FollowUpError):
            transition(job, State(destination), now=when)


def test_deadline_and_budget_do_not_reset_when_becoming_active_again():
    job = FollowUp.model_validate(payload(state="paused", next_check_at=None))
    resumed = transition(job, State.WATCHING, now=NOW)
    assert resumed.checks_used == 1 and resumed.deadline == job.deadline
    exhausted = FollowUp.model_validate(
        payload(state="paused", next_check_at=None, checks_used=100)
    )
    with pytest.raises(FollowUpError, match="budget"):
        transition(exhausted, State.WATCHING, now=NOW)
    with pytest.raises(FollowUpError, match="deadline"):
        transition(job, State.WATCHING, now=job.deadline)
    with pytest.raises(FollowUpError, match="deadline"):
        transition(job, State.EXPIRED, now=NOW)


@pytest.mark.parametrize(
    "change",
    [
        {"schema": "mq.follow-up.v2"},
        {"owner": "/private/operator"},
        {"max_checks": True},
        {"max_checks": 0},
        {"checks_used": 101},
        {"max_evidence_age_seconds": 86400},
        {"token": "never persist this"},
        {"created_at": "2026-12-10T12:00:00"},
        {"deadline": (NOW + timedelta(days=8)).isoformat()},
        {"deadline": (NOW - timedelta(seconds=1)).isoformat()},
        {"workflow_run_id": "../../other-run"},
        {
            "target": {
                "repo": "MCamner/mq-agent",
                "pull_request": 491,
                "head_sha": "main",
            }
        },
        {"last_observation": observation(stdout="raw body")},
    ],
)
def test_records_reject_unbounded_unknown_or_unsafe_fields(change):
    with pytest.raises(ValidationError):
        FollowUp.model_validate(payload(**change))


def test_serialized_contract_and_packaging_are_registered():
    schema = json.loads((ROOT / "schemas/follow_up.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    encoded = FollowUp.model_validate(payload()).model_dump(mode="json", by_alias=True)
    validator.validate(encoded)
    with pytest.raises(SchemaValidationError):
        validator.validate({**encoded, "token": "forbidden"})
    contract = json.loads((ROOT / ".mq/repo-contract.json").read_text())
    assert "mq.follow-up.v1" in contract["contracts"]
    generated = FollowUp.model_json_schema(by_alias=True)
    generated.update(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "https://mcamner.github.io/mq-agent/schemas/follow_up.schema.json",
            "title": "mq.follow-up.v1",
        }
    )
    assert schema == generated, "committed schema drifted from runtime model"
    import tomllib

    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    includes = config["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert (
        includes["schemas/follow_up.schema.json"]
        == "mq_agent/schemas/follow_up.schema.json"
    )


def test_no_observation_can_become_a_workflow_resume_permission():
    job = FollowUp.model_validate(
        payload(workflow_run_id="run_20261210_001", state="paused", next_check_at=None)
    )
    resumed = transition(job, State.WATCHING, now=NOW)
    assert resumed.workflow_run_id == job.workflow_run_id
    assert "approval" not in resumed.model_dump()
    assert "checkpoint" not in resumed.model_dump()


def test_clock_rollback_and_completed_record_without_proof_are_rejected():
    job = FollowUp.model_validate(payload())
    with pytest.raises(FollowUpError, match="clock"):
        transition(job, State.PAUSED, now=NOW - timedelta(seconds=1))
    with pytest.raises(FollowUpError, match="timezone"):
        completion_satisfied(job, now=NOW.replace(tzinfo=None))
    with pytest.raises(ValidationError, match="completion evidence"):
        FollowUp.model_validate(
            payload(state="completed", next_check_at=None, last_observation=None)
        )


def test_immutable_records_and_duplicate_check_identities():
    job = FollowUp.model_validate(payload())
    with pytest.raises(ValidationError):
        job.owner = "other"
    with pytest.raises(ValidationError):
        job.target.head_sha = "c" * 40
    with pytest.raises(ValidationError, match="duplicate"):
        FollowUp.model_validate(
            payload(last_observation=observation(required_checks=["test", "test"]))
        )
