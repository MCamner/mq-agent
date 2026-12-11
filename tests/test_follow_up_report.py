"""Phase-2 report contract: pure, bounded, stable identity, no live-health claims."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from mq_agent.follow_up import FollowUp, Reason, State
from mq_agent.follow_up_report import (
    Delivery,
    FollowUpReport,
    build_report,
    report_id,
    should_notify,
)

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
HEAD = "a" * 40
MERGE = "b" * 40
ROOT = Path(__file__).resolve().parents[1]


def observation(**updates):
    return {
        "repo": "MCamner/mq-agent",
        "pull_request": 7,
        "head_sha": HEAD,
        "observed_at": NOW.isoformat(),
        "outcome": "checks_passed",
        "requirements_complete": True,
        "required_checks": ["smoke", "test"],
        "checks": [
            {"name": "smoke", "sha": HEAD, "result": "passed", "run_id": 11,
             "completed_at": NOW.isoformat()},
            {"name": "test", "sha": HEAD, "result": "passed", "run_id": 12,
             "completed_at": NOW.isoformat()},
        ],
        **updates,
    }


def job(**updates) -> FollowUp:
    return FollowUp.model_validate(
        {
            "schema": "mq.follow-up.v1",
            "task_id": "fu-1",
            "kind": "github_pr",
            "owner": "operator-1",
            "state": "completed",
            "target": {"repo": "MCamner/mq-agent", "pull_request": 7, "head_sha": HEAD},
            "completion": "pr_checks_passed",
            "created_at": NOW.isoformat(),
            "updated_at": NOW.isoformat(),
            "deadline": (NOW + timedelta(hours=1)).isoformat(),
            "max_checks": 10,
            "checks_used": 3,
            "last_observation": observation(),
            **updates,
        }
    )


def test_completed_report_carries_goal_revision_time_and_evidence():
    report = build_report(job(), reason=Reason.COMPLETION_VERIFIED, generated_at=NOW)
    assert report.kind == "final" and report.state == State.COMPLETED
    assert report.verified_revision == HEAD
    assert report.result_at == NOW and report.observed_at == NOW
    assert report.blocking_checks == ()
    urls = [item.url for item in report.evidence]
    assert "https://github.com/MCamner/mq-agent/pull/7" in urls
    assert f"https://github.com/MCamner/mq-agent/commit/{HEAD}" in urls
    assert "https://github.com/MCamner/mq-agent/runs/12" in urls
    assert should_notify(report)


def test_merge_goals_verify_the_merge_revision():
    merged = job(
        completion="pr_merged",
        last_observation=observation(outcome="pr_merged", pr_merged=True, merge_sha=MERGE),
    )
    report = build_report(merged, reason=Reason.COMPLETION_VERIFIED, generated_at=NOW)
    assert report.verified_revision == MERGE


def test_operator_report_lists_remaining_obstacles_and_no_verified_revision():
    blocked = job(
        state="needs_operator",
        last_observation=observation(
            outcome="checks_failed",
            checks=[
                {"name": "smoke", "sha": HEAD, "result": "passed", "run_id": 11,
                 "completed_at": NOW.isoformat()},
                {"name": "test", "sha": HEAD, "result": "failed", "run_id": 12,
                 "completed_at": NOW.isoformat()},
            ],
        ),
    )
    report = build_report(blocked, reason=Reason.CHECKS_FAILED, generated_at=NOW)
    assert report.kind == "needs_operator"
    assert report.verified_revision is None
    assert report.blocking_checks == ("test",)
    assert report.reason == Reason.CHECKS_FAILED
    assert should_notify(report)


def test_changed_head_report_carries_no_verdict_about_another_revision():
    # A snapshot of a different head is not evidence about the target.
    new = "c" * 40
    replaced = job(
        state="failed",
        last_observation=observation(
            head_sha=new,
            outcome="ci_cancelled",
            checks=[{"name": "test", "sha": new, "result": "cancelled", "run_id": 12,
                     "completed_at": NOW.isoformat()}],
        ),
    )
    report = build_report(replaced, reason=Reason.HEAD_CHANGED, generated_at=NOW)
    assert report.reason == Reason.HEAD_CHANGED
    assert report.outcome is None
    assert report.checks == () and report.blocking_checks == ()
    assert report.observed_at == NOW
    urls = [item.url for item in report.evidence]
    assert urls == [
        "https://github.com/MCamner/mq-agent/pull/7",
        f"https://github.com/MCamner/mq-agent/commit/{HEAD}",
    ]


@pytest.mark.parametrize(
    "reason",
    [
        Reason.REQUIREMENTS_UNKNOWN,
        Reason.NO_REQUIRED_CHECKS,
        Reason.UNSUPPORTED_CHECK_IDENTITY,
        Reason.AMBIGUOUS_CHECK_IDENTITY,
    ],
)
def test_unread_requirements_report_no_ci_outcome(reason):
    # The adapter stopped before it could read CI; its "running" is a placeholder.
    stopped = job(
        state="needs_operator",
        last_observation=observation(
            outcome="running", requirements_complete=False, required_checks=[], checks=[]
        ),
    )
    report = build_report(stopped, reason=reason, generated_at=NOW)
    assert report.outcome is None
    assert report.observed_at == NOW


def test_a_read_error_outcome_is_still_reported():
    # Not a CI verdict, but a true statement about the read: keep it.
    stopped = job(
        state="needs_operator",
        last_observation=observation(
            outcome="auth_required", requirements_complete=False, required_checks=[], checks=[]
        ),
    )
    report = build_report(stopped, reason=Reason.AUTH_REQUIRED, generated_at=NOW)
    assert report.outcome == "auth_required"


def test_a_merge_goal_keeps_its_not_merged_outcome():
    # pr_merged reads no CI, so its "running" means "not merged", not a placeholder.
    closed = job(
        state="failed",
        completion="pr_merged",
        last_observation=observation(
            outcome="running", requirements_complete=False, required_checks=[], checks=[]
        ),
    )
    report = build_report(closed, reason=Reason.PR_CLOSED_UNMERGED, generated_at=NOW)
    assert report.outcome == "running"


def test_operator_cancel_gets_a_report_but_no_notification():
    cancelled = job(state="cancelled", last_observation=None)
    report = build_report(cancelled, reason=Reason.OPERATOR_CANCEL, generated_at=NOW)
    assert report.kind == "final" and not should_notify(report)


def test_active_tasks_have_no_report():
    with pytest.raises(ValueError, match="no report"):
        build_report(
            job(state="watching", next_check_at=NOW.isoformat()),
            reason=Reason.OBSERVED,
            generated_at=NOW,
        )


def test_report_id_is_stable_per_state_change_and_differs_between_them():
    first = report_id(job())
    assert first == report_id(job()) and first.startswith("r") and len(first) == 33
    later = job(updated_at=(NOW + timedelta(minutes=1)).isoformat())
    assert report_id(later) != first
    assert report_id(job(state="failed")) != first
    # The id does not depend on generation time.
    a = build_report(job(), reason=None, generated_at=NOW)
    b = build_report(job(), reason=None, generated_at=NOW + timedelta(hours=1))
    assert a.report_id == b.report_id


def test_report_rejects_unbounded_or_inconsistent_content():
    wire = json.loads(
        build_report(job(), reason=None, generated_at=NOW).model_dump_json(by_alias=True)
    )
    with pytest.raises(ValidationError):
        FollowUpReport.model_validate({**wire, "summary": "free prose"})
    with pytest.raises(ValidationError):
        FollowUpReport.model_validate(
            {**wire, "evidence": [{"kind": "pull_request", "url": "https://evil.example/x"}]}
        )
    with pytest.raises(ValidationError):
        FollowUpReport.model_validate({**wire, "state": "failed"})  # revision only if completed


def test_delivery_status_invariants():
    base = {
        "schema": "mq.follow-up-delivery.v1",
        "delivery_id": "r" + "0" * 32 + ".macos_notification",
        "report_id": "r" + "0" * 32,
        "task_id": "fu-1",
        "channel": "macos_notification",
        "status": "pending",
        "created_at": NOW.isoformat(),
        "attempts": 0,
        "max_attempts": 5,
        "next_attempt_at": NOW.isoformat(),
    }
    Delivery.model_validate(base)
    with pytest.raises(ValidationError):
        Delivery.model_validate({**base, "next_attempt_at": None})
    with pytest.raises(ValidationError):
        Delivery.model_validate({**base, "status": "delivered", "next_attempt_at": None})
    with pytest.raises(ValidationError):
        Delivery.model_validate({**base, "attempts": 6})
    with pytest.raises(ValidationError):
        Delivery.model_validate({**base, "delivery_id": "r" + "1" * 32 + ".macos_notification"})


@pytest.mark.parametrize(
    "model,name,title",
    [
        (FollowUpReport, "follow_up_report", "mq.follow-up-report.v1"),
        (Delivery, "follow_up_delivery", "mq.follow-up-delivery.v1"),
    ],
)
def test_schemas_are_committed_packaged_and_registered(model, name, title):
    schema = json.loads((ROOT / f"schemas/{name}.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    generated = model.model_json_schema(by_alias=True)
    generated.update(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"https://mcamner.github.io/mq-agent/schemas/{name}.schema.json",
            "title": title,
        }
    )
    assert schema == generated, "committed schema drifted from runtime model"
    assert (
        f'"schemas/{name}.schema.json" = "mq_agent/schemas/{name}.schema.json"'
        in (ROOT / "pyproject.toml").read_text()
    )
    assert title in json.loads((ROOT / ".mq/repo-contract.json").read_text())["contracts"]
