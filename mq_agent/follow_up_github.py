"""Read-only GitHub observer for ``github_pr`` follow-ups.

Every call is ``gh api <endpoint>`` with no method flag, i.e. a GET. Required
checks come from classic branch protection *and* branch rulesets; if either
cannot be read, requirement discovery is incomplete and the task stops for the
operator instead of guessing from whichever checks happen to be green.

Only required checks are stored in the observation. Provider error text is
classified into a closed set of kinds and then dropped; it is never persisted.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from .follow_up import CHECK_NAME_PATTERN, Completion, FollowUp, Observation, Outcome, Reason
from .follow_up_cycle import Probe

GH_TIMEOUT_SECONDS = 30
MAX_REQUIRED_CHECKS = 100
_CHECK_NAME = re.compile(CHECK_NAME_PATTERN)
_CHECK_NAME_MAX = 128
_FAILED = {"failure", "timed_out", "startup_failure"}
# Did not run to a verdict; not proof that tests ran or failed.
_NOT_RUN = {"cancelled", "skipped", "neutral", "stale", "action_required"}


class GhError(RuntimeError):
    """A classified gh failure; ``kind`` is the only part that is kept."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


class GhReader(Protocol):
    def get(self, endpoint: str) -> Any: ...


def _classify(stderr: str) -> str:
    text = stderr.lower()
    if "rate limit" in text or "http 429" in text:
        return "rate_limited"
    if "http 401" in text or "gh auth login" in text or "http 403" in text:
        return "auth"
    if "http 404" in text:
        return "not_found"
    return "network"


class GhCli:
    """GET-only ``gh api`` client with a timeout."""

    def __init__(self, timeout: float = GH_TIMEOUT_SECONDS, *, hostname: str | None = None) -> None:
        self.timeout = timeout
        self.hostname = hostname

    def get(self, endpoint: str) -> Any:
        argv = ["gh", "api", "-H", "Accept: application/vnd.github+json", endpoint]
        if self.hostname is not None:
            argv += ["--hostname", self.hostname]
        try:
            result = subprocess.run(
                argv, capture_output=True, text=True, check=False, timeout=self.timeout
            )
        except FileNotFoundError as exc:
            raise GhError("unavailable") from exc
        except subprocess.TimeoutExpired as exc:
            raise GhError("network") from exc
        if result.returncode != 0:
            raise GhError(_classify(result.stderr or result.stdout))
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise GhError("network") from exc


_ERROR_OUTCOMES: dict[str, tuple[Outcome, Reason | None]] = {
    "network": (Outcome.NETWORK_ERROR, None),
    "rate_limited": (Outcome.RATE_LIMITED, None),
    "auth": (Outcome.AUTH_REQUIRED, Reason.AUTH_REQUIRED),
    "not_found": (Outcome.AUTH_REQUIRED, Reason.TARGET_NOT_FOUND),
    "unavailable": (Outcome.AUTH_REQUIRED, Reason.GH_UNAVAILABLE),
}


class _Stop(Exception):
    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason = reason


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class GitHubObserver:
    def __init__(
        self, gh: GhReader | None = None, *, clock: Callable[[], datetime] | None = None
    ) -> None:
        self.gh = gh or GhCli()
        self.clock = clock or (lambda: datetime.now(UTC))

    def probe(self, job: FollowUp, now: datetime) -> Probe:
        target = job.target
        try:
            return self._probe(job)
        except GhError as exc:
            outcome, reason = _ERROR_OUTCOMES.get(exc.kind, (Outcome.NETWORK_ERROR, None))
            observation = Observation(
                repo=target.repo,
                pull_request=target.pull_request,
                head_sha=target.head_sha,
                observed_at=self.clock(),
                outcome=outcome,
            )
            return Probe(observation, reason)

    def _required(self, repo: str, base: str) -> tuple[dict[str, set[int | None]], str]:
        """Required check contexts with their pinned app ids, and current base SHA."""
        branch = self.gh.get(f"repos/{repo}/branches/{base}")
        base_sha = str(branch["commit"]["sha"])
        if "protection" not in branch:
            raise _Stop(Reason.REQUIREMENTS_UNKNOWN)
        required: dict[str, set[int | None]] = {}
        protection = branch["protection"] or {}
        rsc = protection.get("required_status_checks") or {}
        if protection.get("enabled") and rsc.get("enforcement_level", "everyone") != "off":
            for item in rsc.get("checks") or []:
                required.setdefault(str(item["context"]), set()).add(item.get("app_id"))
        for rule in self.gh.get(f"repos/{repo}/rules/branches/{base}") or []:
            if rule.get("type") != "required_status_checks":
                continue
            for item in (rule.get("parameters") or {}).get("required_status_checks") or []:
                required.setdefault(str(item["context"]), set()).add(item.get("integration_id"))
        return required, base_sha

    def _probe(self, job: FollowUp) -> Probe:
        target = job.target
        repo = target.repo
        pr = self.gh.get(f"repos/{repo}/pulls/{target.pull_request}")
        head = str(pr["head"]["sha"])
        base = str(pr["base"]["ref"])
        merged = bool(pr.get("merged"))
        merge_sha = str(pr["merge_commit_sha"]) if merged else None
        stop: Reason | None = None
        if head != target.head_sha:
            stop = Reason.HEAD_CHANGED
        elif pr.get("state") == "closed" and not merged:
            stop = Reason.PR_CLOSED_UNMERGED

        def observation(outcome: Outcome, **extra: Any) -> Observation:
            return Observation(
                repo=repo,
                pull_request=target.pull_request,
                head_sha=head,
                observed_at=self.clock(),
                outcome=outcome,
                pr_merged=merged,
                merge_sha=merge_sha,
                **extra,
            )

        if job.completion == Completion.PR_MERGED:
            # A merge goal is not a CI claim; requirement discovery is not needed.
            outcome = Outcome.PR_MERGED if merged else Outcome.RUNNING
            return Probe(observation(outcome), stop)
        if stop == Reason.HEAD_CHANGED:
            # The new head's CI is no evidence about the target; do not read it.
            return Probe(observation(Outcome.RUNNING), stop)

        try:
            required, base_sha = self._required(repo, base)
        except _Stop as exc:
            return Probe(observation(Outcome.RUNNING), stop or exc.reason)
        main_sha = base_sha if merged else None
        sha = merge_sha if job.completion == Completion.MAIN_VERIFIED and merge_sha else head
        if not required:
            return Probe(observation(Outcome.RUNNING, main_sha=main_sha),
                         stop or Reason.NO_REQUIRED_CHECKS)
        names = sorted(required)
        if len(names) > MAX_REQUIRED_CHECKS or not all(
            len(n) <= _CHECK_NAME_MAX and _CHECK_NAME.fullmatch(n) for n in names
        ):
            return Probe(observation(Outcome.RUNNING, main_sha=main_sha),
                         stop or Reason.UNSUPPORTED_CHECK_IDENTITY)
        if any(len({p for p in pins if p is not None}) > 1 for pins in required.values()):
            return Probe(observation(Outcome.RUNNING, main_sha=main_sha),
                         stop or Reason.AMBIGUOUS_CHECK_IDENTITY)

        listing = self.gh.get(f"repos/{repo}/commits/{sha}/check-runs?per_page=100&filter=latest")
        runs = listing.get("check_runs") or []
        if int(listing.get("total_count", len(runs))) > len(runs):
            return Probe(observation(Outcome.RUNNING, main_sha=main_sha),
                         stop or Reason.REQUIREMENTS_UNKNOWN)

        checks: list[dict[str, Any]] = []
        states: list[str] = []
        for name in names:
            pins = {p for p in required[name] if p is not None}
            matches = [
                r for r in runs
                if r.get("name") == name and (not pins or (r.get("app") or {}).get("id") in pins)
            ]
            if len(matches) > 1:
                return Probe(observation(Outcome.RUNNING, main_sha=main_sha),
                             stop or Reason.AMBIGUOUS_CHECK_IDENTITY)
            if not matches:
                states.append("missing")
                continue
            found = matches[0]
            status = found.get("status")
            conclusion = found.get("conclusion")
            if status != "completed":
                result = "pending"
                states.append("running" if status == "in_progress" else "queued")
            elif conclusion == "success":
                result = "passed"
                states.append("passed")
            elif conclusion in _FAILED:
                result = "failed"
                states.append("failed")
            else:
                result = "cancelled" if conclusion == "cancelled" else "skipped"
                states.append("not_run")
            checks.append(
                {
                    "name": name,
                    "sha": str(found["head_sha"]),
                    "result": result,
                    "run_id": int(found["id"]),
                    "completed_at": _parse_time(found.get("completed_at"))
                    if status == "completed"
                    else None,
                }
            )

        missing = [n for n, state in zip(names, states, strict=True) if state == "missing"]
        if missing:
            # Required contexts may also be satisfied by the legacy commit
            # Statuses API, which v1 does not evaluate. Say so; never wait blind.
            combined = self.gh.get(f"repos/{repo}/commits/{sha}/status") or {}
            reported = {str(item.get("context")) for item in combined.get("statuses") or []}
            if reported.intersection(missing):
                return Probe(observation(Outcome.RUNNING, main_sha=main_sha),
                             stop or Reason.UNSUPPORTED_CHECK_IDENTITY)

        if "failed" in states:
            outcome = Outcome.CHECKS_FAILED
        elif "not_run" in states:
            outcome = Outcome.CI_CANCELLED
        elif all(s == "passed" for s in states):
            outcome = Outcome.CHECKS_PASSED
        elif "running" in states:
            outcome = Outcome.RUNNING
        else:
            outcome = Outcome.QUEUED
        return Probe(
            observation(
                outcome,
                requirements_complete=True,
                required_checks=tuple(names),
                checks=tuple(checks),
                main_sha=main_sha,
            ),
            stop,
        )
