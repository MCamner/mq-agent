"""Read-only GitHub observer with a fake gh client; no network."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mq_agent.follow_up import FollowUp, Outcome, Reason
from mq_agent.follow_up_github import GhCli, GhError, GitHubObserver

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
HEAD = "a" * 40
MERGE = "b" * 40
REPO = "MCamner/mq-agent"
APP = 15368


def job(completion: str = "pr_checks_passed") -> FollowUp:
    return FollowUp.model_validate(
        {
            "schema": "mq.follow-up.v1",
            "task_id": "fu-1",
            "kind": "github_pr",
            "owner": "operator-1",
            "state": "watching",
            "target": {"repo": REPO, "pull_request": 7, "head_sha": HEAD},
            "completion": completion,
            "created_at": NOW.isoformat(),
            "updated_at": NOW.isoformat(),
            "deadline": (NOW + timedelta(hours=1)).isoformat(),
            "max_checks": 5,
            "next_check_at": NOW.isoformat(),
        }
    )


def run(name: str, *, sha: str = HEAD, status: str = "completed",
        conclusion: str | None = "success", app: int = APP, run_id: int = 1) -> dict:
    return {
        "id": run_id,
        "name": name,
        "head_sha": sha,
        "status": status,
        "conclusion": conclusion if status == "completed" else None,
        "completed_at": NOW.isoformat().replace("+00:00", "Z") if status == "completed" else None,
        "app": {"id": app},
    }


class FakeGh:
    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def get(self, endpoint: str) -> Any:
        self.calls.append(endpoint)
        value = self.responses[endpoint]
        if isinstance(value, Exception):
            raise value
        return value


def world(
    *,
    runs: list[dict] | None = None,
    merged: bool = False,
    state: str = "open",
    head: str = HEAD,
    classic: list[dict] | None = None,
    rules: list[dict] | None = None,
    main_sha: str = MERGE,
    protection: dict | None | str = "default",
    check_sha: str = HEAD,
) -> dict[str, Any]:
    if protection == "default":
        protection = {
            "enabled": True,
            "required_status_checks": {
                "enforcement_level": "everyone",
                "checks": classic if classic is not None else [{"context": "test", "app_id": APP}],
            },
        }
    branch: dict[str, Any] = {"commit": {"sha": main_sha}}
    if protection is not None:
        branch["protection"] = protection
    runs = runs if runs is not None else [run("test"), run("smoke")]
    return {
        f"repos/{REPO}/pulls/7": {
            "state": state,
            "merged": merged,
            "merge_commit_sha": MERGE if merged else None,
            "head": {"sha": head},
            "base": {"ref": "main"},
        },
        f"repos/{REPO}/branches/main": branch,
        f"repos/{REPO}/rules/branches/main": rules or [],
        f"repos/{REPO}/commits/{check_sha}/check-runs?per_page=100&filter=latest": {
            "total_count": len(runs),
            "check_runs": runs,
        },
        f"repos/{REPO}/commits/{check_sha}/status": {"statuses": []},
    }


def probe(responses: dict[str, Any], completion: str = "pr_checks_passed"):
    gh = FakeGh(responses)
    result = GitHubObserver(gh, clock=lambda: NOW).probe(job(completion), NOW)
    return result, gh


def test_green_required_checks_on_the_target_head():
    result, gh = probe(world())
    obs = result.observation
    assert result.reason is None
    assert obs.outcome == Outcome.CHECKS_PASSED
    assert obs.requirements_complete and obs.required_checks == ("test",)
    # Only required checks are stored; "smoke" is optional here.
    assert [c.name for c in obs.checks] == ["test"]
    assert all(not call.startswith("-") for call in gh.calls)


def test_ruleset_requirements_are_added_to_classic_protection():
    rules: list[dict[str, Any]] = [
        {"type": "deletion"},
        {
            "type": "required_status_checks",
            "parameters": {"required_status_checks": [{"context": "smoke"}]},
        },
    ]
    result, _ = probe(world(rules=rules))
    assert set(result.observation.required_checks) == {"test", "smoke"}


@pytest.mark.parametrize(
    "runs,outcome",
    [
        ([run("test", conclusion="failure")], Outcome.CHECKS_FAILED),
        ([run("test", conclusion="timed_out")], Outcome.CHECKS_FAILED),
        ([run("test", conclusion="cancelled")], Outcome.CI_CANCELLED),
        ([run("test", conclusion="skipped")], Outcome.CI_CANCELLED),
        ([run("test", status="in_progress")], Outcome.RUNNING),
        ([run("test", status="queued")], Outcome.QUEUED),
        ([], Outcome.QUEUED),
        ([run("test", app=999)], Outcome.QUEUED),
    ],
)
def test_check_results_map_to_source_outcomes(runs, outcome):
    result, _ = probe(world(runs=runs))
    assert result.observation.outcome == outcome
    assert result.reason is None


def test_ambiguous_and_unsupported_identities_stop_for_operator():
    twice = [run("test", run_id=1), run("test", run_id=2)]
    result, _ = probe(world(runs=twice))
    assert result.reason == Reason.AMBIGUOUS_CHECK_IDENTITY

    odd = [{"context": "build: ✓", "app_id": APP}]
    result, _ = probe(world(classic=odd))
    assert result.reason == Reason.UNSUPPORTED_CHECK_IDENTITY


def test_requirements_must_be_discoverable_and_nonempty():
    result, _ = probe(world(protection=None))
    assert result.reason == Reason.REQUIREMENTS_UNKNOWN
    assert not result.observation.requirements_complete

    result, _ = probe(world(protection={"enabled": False}))
    assert result.reason == Reason.NO_REQUIRED_CHECKS

    partial = world()
    key = f"repos/{REPO}/commits/{HEAD}/check-runs?per_page=100&filter=latest"
    partial[key] = {"total_count": 150, "check_runs": [run("test")]}
    result, _ = probe(partial)
    assert result.reason == Reason.REQUIREMENTS_UNKNOWN


def test_pr_merged_goal_does_not_need_check_discovery():
    result, gh = probe(world(merged=True, state="closed", protection=None), "pr_merged")
    assert result.reason is None
    assert result.observation.outcome == Outcome.PR_MERGED
    assert result.observation.merge_sha == MERGE
    assert not any("check-runs" in call for call in gh.calls)


def test_main_verified_reads_checks_on_the_merge_revision():
    responses = world(merged=True, state="closed", check_sha=MERGE,
                      runs=[run("test", sha=MERGE)])
    result, _ = probe(responses, "main_verified")
    obs = result.observation
    assert obs.outcome == Outcome.CHECKS_PASSED
    assert obs.pr_merged and obs.merge_sha == MERGE and obs.main_sha == MERGE
    assert obs.head_sha == HEAD


def test_changed_head_and_closed_pr_are_reported():
    result, _ = probe(world(head="c" * 40, check_sha="c" * 40, runs=[run("test", sha="c" * 40)]))
    assert result.reason == Reason.HEAD_CHANGED
    assert result.observation.head_sha == "c" * 40

    result, _ = probe(world(state="closed"))
    assert result.reason == Reason.PR_CLOSED_UNMERGED


@pytest.mark.parametrize("completion", ["pr_checks_passed", "main_verified"])
def test_changed_head_stops_without_reading_the_new_heads_checks(completion):
    # The new head's CI says nothing about the target; do not fetch or keep it.
    new = "c" * 40
    responses = world(head=new, check_sha=new,
                      runs=[run("test", sha=new, conclusion="cancelled")])
    result, gh = probe(responses, completion)
    assert result.reason == Reason.HEAD_CHANGED
    assert gh.calls == [f"repos/{REPO}/pulls/7"]
    obs = result.observation
    assert obs.head_sha == new
    assert obs.checks == () and obs.required_checks == ()
    assert obs.outcome == Outcome.RUNNING


@pytest.mark.parametrize(
    "kind,outcome,reason",
    [
        ("network", Outcome.NETWORK_ERROR, None),
        ("rate_limited", Outcome.RATE_LIMITED, None),
        ("auth", Outcome.AUTH_REQUIRED, Reason.AUTH_REQUIRED),
        ("not_found", Outcome.AUTH_REQUIRED, Reason.TARGET_NOT_FOUND),
        ("unavailable", Outcome.AUTH_REQUIRED, Reason.GH_UNAVAILABLE),
    ],
)
def test_provider_errors_become_bounded_observations(kind, outcome, reason):
    responses = world()
    responses[f"repos/{REPO}/pulls/7"] = GhError(kind)
    result, _ = probe(responses)
    assert result.observation.outcome == outcome
    assert result.reason == reason
    assert result.observation.head_sha == HEAD


@pytest.mark.parametrize(
    "stderr,returncode,kind",
    [
        ("gh: API rate limit exceeded (HTTP 403)", 1, "rate_limited"),
        ("HTTP 429: Too Many Requests", 1, "rate_limited"),
        ("HTTP 401: Bad credentials", 1, "auth"),
        ("To get started with GitHub CLI, please run:  gh auth login", 4, "auth"),
        ("HTTP 403: Resource not accessible", 1, "auth"),
        ("HTTP 404: Not Found", 1, "not_found"),
        ("HTTP 502: Bad Gateway", 1, "network"),
        ("dial tcp: lookup api.github.com: no such host", 1, "network"),
    ],
)
def test_gh_cli_classifies_failures(monkeypatch, stderr, returncode, kind):
    def fake_run(argv, **kwargs):
        assert argv[:2] == ["gh", "api"]
        assert "--method" not in argv and "-X" not in argv
        return subprocess.CompletedProcess(argv, returncode, stdout="", stderr=stderr)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(GhError) as info:
        GhCli().get("repos/x/y/pulls/1")
    assert info.value.kind == kind


def test_gh_cli_missing_or_slow(monkeypatch):
    def missing(argv, **kwargs):
        raise FileNotFoundError("gh")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(GhError) as info:
        GhCli().get("repos/x/y/pulls/1")
    assert info.value.kind == "unavailable"

    def slow(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs.get("timeout", 1))

    monkeypatch.setattr(subprocess, "run", slow)
    with pytest.raises(GhError) as info:
        GhCli().get("repos/x/y/pulls/1")
    assert info.value.kind == "network"


def test_matrix_job_names_with_commas_are_supported():
    name = "test (ubuntu-latest, 3.12)"
    result, _ = probe(world(classic=[{"context": name, "app_id": APP}], runs=[run(name)]))
    assert result.reason is None
    assert result.observation.outcome == Outcome.CHECKS_PASSED


def test_overlong_required_name_is_unsupported_not_an_adapter_crash():
    name = "x" * 200
    result, _ = probe(world(classic=[{"context": name, "app_id": APP}], runs=[run(name)]))
    assert result.reason == Reason.UNSUPPORTED_CHECK_IDENTITY


def test_required_context_reported_as_commit_status_is_unsupported():
    responses = world(classic=[{"context": "ci/jenkins", "app_id": None}], runs=[])
    responses[f"repos/{REPO}/commits/{HEAD}/status"] = {
        "statuses": [{"context": "ci/jenkins", "state": "success"}]
    }
    result, _ = probe(responses)
    assert result.reason == Reason.UNSUPPORTED_CHECK_IDENTITY


def test_missing_required_check_without_status_is_queued():
    responses = world(runs=[])
    responses[f"repos/{REPO}/commits/{HEAD}/status"] = {"statuses": []}
    result, _ = probe(responses)
    assert result.reason is None
    assert result.observation.outcome == Outcome.QUEUED
