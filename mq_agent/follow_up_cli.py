"""`mq-agent follow-up`: register and watch PR/CI tasks, read-only towards GitHub.

`create`, `pause`, `resume` and `cancel` write only the local store. `run`
performs one bounded cycle and exits; schedule it externally if wanted.
"""

from __future__ import annotations

import getpass
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import typer
from pydantic import ValidationError

from .follow_up import Completion, FollowUp, FollowUpError, State
from .follow_up_cycle import MAX_OBSERVATIONS_PER_CYCLE, Observer, register, run_cycle, set_state
from .follow_up_github import GhCli, GhError, GitHubObserver
from .follow_up_store import FollowUpStore, FollowUpStoreError

follow_up_app = typer.Typer(
    help="Durable, read-only PR/CI follow-up (local store, bounded check cycle).",
    no_args_is_help=True,
)

JsonOpt = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]
OwnerOpt = Annotated[
    str | None, typer.Option("--owner", help="Owner label; defaults to the local user.")
]


def _now() -> datetime:
    return datetime.now(UTC)


def _owner() -> str:
    label = re.sub(r"[^A-Za-z0-9_.-]", "-", getpass.getuser()).lstrip("-_.")
    return (label or "operator")[:128]


def _observer() -> Observer:
    return GitHubObserver()


def _store() -> FollowUpStore:
    return FollowUpStore()


def _fail(message: str) -> typer.Exit:
    typer.echo(f"error: {message}", err=True)
    return typer.Exit(2)


def _json_default(value: Any) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, default=_json_default)


def _record(job: FollowUp) -> dict[str, Any]:
    return job.model_dump(mode="json", by_alias=True)


def _line(job: FollowUp) -> str:
    target = f"{job.target.repo}#{job.target.pull_request}@{job.target.head_sha[:7]}"
    nxt = job.next_check_at.isoformat() if job.next_check_at else "-"
    return (
        f"{job.task_id}  {job.state.value:<16} {target}  goal={job.completion.value}  "
        f"checks={job.checks_used}/{job.max_checks}  next={nxt}  deadline={job.deadline.isoformat()}"
    )


@follow_up_app.command("create")
def create_cmd(
    repo: Annotated[str, typer.Option("--repo", help="owner/repo")],
    pr: Annotated[int, typer.Option("--pr", help="Pull request number")],
    head: Annotated[
        str | None,
        typer.Option("--head", help="Exact 40-char head SHA; read from GitHub if omitted."),
    ] = None,
    completion: Annotated[
        Completion, typer.Option("--completion", help="What counts as done.")
    ] = Completion.PR_CHECKS_PASSED,
    hours: Annotated[int, typer.Option("--hours", help="Deadline, 1-168 hours.")] = 24,
    max_checks: Annotated[
        int | None,
        typer.Option("--max-checks", help="Check budget; default fits the deadline."),
    ] = None,
    task_id: Annotated[str | None, typer.Option("--task-id")] = None,
    owner: OwnerOpt = None,
    workflow_run: Annotated[
        str | None, typer.Option("--workflow-run", help="Optional workflow run id reference.")
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """Register a PR follow-up and start watching it (explicit local write)."""
    if not 1 <= hours <= 168:
        raise _fail("--hours must be between 1 and 168")
    now = _now()
    if head is None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", repo):
            raise _fail(f"invalid repo: {repo!r}")
        try:
            head = str(GhCli().get(f"repos/{repo}/pulls/{pr}")["head"]["sha"])
        except GhError as exc:
            raise _fail(f"cannot read PR head from GitHub ({exc.kind}); pass --head") from exc
        except (KeyError, TypeError) as exc:
            raise _fail("unexpected GitHub PR response without head SHA; pass --head") from exc
    task = task_id or f"fu-{now.strftime('%Y%m%dT%H%M%SZ')}-{pr}"
    try:
        job = register(
            _store(),
            task_id=task,
            owner=owner or _owner(),
            repo=repo,
            pull_request=pr,
            head_sha=head,
            completion=completion.value,
            deadline=now + timedelta(hours=hours),
            # One check per two minutes, the shortest regular polling interval.
            max_checks=max_checks if max_checks is not None else hours * 30,
            now=now,
            workflow_run_id=workflow_run,
        )
    except ValidationError as exc:
        raise _fail(f"invalid follow-up: {exc.errors()[0]['loc']} {exc.errors()[0]['msg']}") from exc
    except (FollowUpError, FollowUpStoreError) as exc:
        raise _fail(str(exc)) from exc
    typer.echo(_dump(_record(job)) if as_json else _line(job))


@follow_up_app.command("list")
def list_cmd(as_json: JsonOpt = False) -> None:
    """List stored follow-ups. Unreadable records are listed as unavailable."""
    store = _store()
    rows: list[dict[str, Any]] = []
    broken = False
    try:
        ids = store.task_ids()
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    for task_id in ids:
        try:
            job = store.load(task_id)
        except FollowUpStoreError as exc:
            broken = True
            rows.append({"task_id": task_id, "state": "unavailable", "error": str(exc)})
            if not as_json:
                typer.echo(f"{task_id}  unavailable  {exc}")
            continue
        rows.append(_record(job))
        if not as_json:
            typer.echo(_line(job))
    if as_json:
        typer.echo(_dump(rows))
    elif not rows:
        typer.echo("no follow-ups")
    if broken:
        raise typer.Exit(1)


@follow_up_app.command("show")
def show_cmd(task_id: str, as_json: JsonOpt = False) -> None:
    """Show one follow-up, its last observation and the latest stop reason."""
    store = _store()
    try:
        job = store.load(task_id)
        events = store.events(task_id)
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    last = events[-1] if events else None
    if as_json:
        typer.echo(
            _dump(
                {
                    "record": _record(job),
                    "last_reason": last.reason.value if last else None,
                    "last_event_at": last.at.isoformat() if last else None,
                    "events": len(events),
                }
            )
        )
        return
    typer.echo(_line(job))
    if last:
        typer.echo(f"last event: {last.at.isoformat()}  {last.from_state} -> {last.to_state}"
                   f"  reason={last.reason.value}")
    if job.state == State.NEEDS_OPERATOR and last:
        typer.echo(f"needs operator: {last.reason.value}; fix it, then `follow-up resume {task_id}`")
    obs = job.last_observation
    if obs:
        typer.echo(f"last observation: {obs.observed_at.isoformat()}  outcome={obs.outcome.value}"
                   f"  head={obs.head_sha[:7]}  required={len(obs.required_checks)}")
        for check in obs.checks:
            typer.echo(f"  {check.result:<9} {check.name}  run={check.run_id}")


def _operator(task_id: str, destination: State, owner: str | None) -> None:
    try:
        job = set_state(_store(), task_id, destination, owner=owner or _owner(), now=_now())
    except (FollowUpError, FollowUpStoreError, PermissionError) as exc:
        raise _fail(str(exc)) from exc
    typer.echo(_line(job))


@follow_up_app.command("pause")
def pause_cmd(task_id: str, owner: OwnerOpt = None) -> None:
    """Stop observing until resumed. The deadline keeps running."""
    _operator(task_id, State.PAUSED, owner)


@follow_up_app.command("resume")
def resume_cmd(task_id: str, owner: OwnerOpt = None) -> None:
    """Resume observation of a paused or operator-blocked task (not a workflow)."""
    _operator(task_id, State.WATCHING, owner)


@follow_up_app.command("cancel")
def cancel_cmd(task_id: str, owner: OwnerOpt = None) -> None:
    """Cancel permanently; the record is kept."""
    _operator(task_id, State.CANCELLED, owner)


@follow_up_app.command("run")
def run_cmd(
    max_observations: Annotated[
        int, typer.Option("--max-observations", min=1, max=100)
    ] = MAX_OBSERVATIONS_PER_CYCLE,
    as_json: JsonOpt = False,
) -> None:
    """Run one bounded check cycle over due tasks, then exit.

    Exit 0 when every task was handled, 1 when a record was unavailable or a
    task could not be advanced safely.
    """
    try:
        summary = run_cycle(_store(), _observer(), max_observations=max_observations)
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    if as_json:
        typer.echo(_dump(summary))
    else:
        typer.echo(f"cycle {summary['started_at'].isoformat()}: "
                   f"{summary['observations']} observation(s)")
        for row in summary["results"]:
            detail = " ".join(
                f"{key}={_json_default(value) if value is not None else '-'}"
                for key, value in row.items()
                if key not in {"task_id", "action"}
            )
            typer.echo(f"  {row['task_id']}  {row['action']}  {detail}")
    if any(row["action"] in {"unavailable", "error"} for row in summary["results"]):
        raise typer.Exit(1)
