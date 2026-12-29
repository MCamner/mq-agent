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
from .follow_up_delivery import (
    default_notifiers,
    deliver_pending,
    disable_channel,
    enable_channel,
    enabled_channels,
)
from .follow_up_ops import (
    FollowUpStatus,
    build_status,
    record_run_finish,
    record_run_start,
    register_scheduler,
    unregister_scheduler,
)
from .follow_up_report import Channel, FollowUpReport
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
        reports = store.reports_for(task_id)
        deliveries = store.deliveries_for(task_id)
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    last = events[-1] if events else None
    report = reports[-1] if reports else None
    report_deliveries = [d for d in deliveries if report and d.report_id == report.report_id]
    if as_json:
        typer.echo(
            _dump(
                {
                    "record": _record(job),
                    "last_reason": last.reason.value if last else None,
                    "last_event_at": last.at.isoformat() if last else None,
                    "events": len(events),
                    "report_id": report.report_id if report else None,
                    "deliveries": {d.channel.value: d.status.value for d in report_deliveries},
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
    if report:
        sent = ", ".join(f"{d.channel.value}={d.status.value}" for d in report_deliveries)
        typer.echo(f"report: {report.report_id}  deliveries: {sent or 'none'}"
                   f"  (`follow-up report {task_id}`)")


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
    deliver: Annotated[
        bool, typer.Option("--deliver/--no-deliver", help="Attempt due notifications.")
    ] = True,
    as_json: JsonOpt = False,
) -> None:
    """Run one bounded check cycle over due tasks, then due deliveries, then exit.

    Exit 0 when everything was handled, 1 when a record was unavailable or a
    task could not be advanced safely. A failed notification is not an error
    of the run; see `follow-up deliveries`.
    """
    store = _store()
    # The heartbeat is best effort: failing to write it must not stop the work.
    run_id: str | None = None
    try:
        run_id = record_run_start(store, now=_now())
    except FollowUpStoreError as exc:
        typer.echo(f"warning: heartbeat not started: {exc}", err=True)
    try:
        summary = run_cycle(store, _observer(), max_observations=max_observations)
        delivered = deliver_pending(store, default_notifiers(store)) if deliver else None
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    if run_id is not None:
        try:
            record_run_finish(
                store, run_id=run_id, now=_now(), cycle=summary, deliveries=delivered
            )
        except FollowUpStoreError as exc:
            typer.echo(f"warning: heartbeat not finished: {exc}", err=True)
    summary["deliveries"] = delivered
    if as_json:
        typer.echo(_dump(summary))
    else:
        typer.echo(f"cycle {summary['started_at'].isoformat()}: "
                   f"{summary['observations']} observation(s)")
        for row in summary["results"]:
            typer.echo(f"  {row['task_id']}  {row['action']}  {_details(row, 'task_id')}")
        if delivered is not None:
            typer.echo(f"deliveries: {delivered['attempted']} attempt(s)")
            for row in delivered["results"]:
                typer.echo(f"  {row['delivery_id']}  {row['action']}  "
                           f"{_details(row, 'delivery_id')}")
    rows = summary["results"] + (delivered["results"] if delivered else [])
    if any(row["action"] in {"unavailable", "error"} or row.get("report_error") for row in rows):
        raise typer.Exit(1)


def _details(row: dict[str, Any], key: str) -> str:
    return " ".join(
        f"{name}={_json_default(value) if value is not None else '-'}"
        for name, value in row.items()
        if name not in {key, "action"}
    )


def _render_report(report: FollowUpReport) -> list[str]:
    target = f"{report.target.repo}#{report.target.pull_request}"
    lines = [
        f"follow-up report {report.report_id}  ({report.kind})",
        f"task: {report.task_id}  owner: {report.owner}",
        f"target: {target}  head {report.target.head_sha}",
        f"goal: {report.completion.value}",
        f"result: {report.state.value}  reason: "
        f"{report.reason.value if report.reason else 'unknown'}",
        f"as of {report.result_at.isoformat()} (historical; not current health)",
    ]
    if report.verified_revision:
        lines.append(f"verified revision: {report.verified_revision}")
    if report.observed_at:
        lines.append(f"evidence observed at: {report.observed_at.isoformat()}"
                     f"  outcome: {report.outcome.value if report.outcome else '-'}")
    for check in report.checks:
        lines.append(f"  {check.result:<9} {check.name}  {check.sha[:7]}  run={check.run_id}")
    if report.blocking_checks:
        lines.append("remaining obstacles: " + ", ".join(report.blocking_checks))
    lines.append(f"checks used: {report.checks_used}/{report.max_checks}"
                 f"  deadline: {report.deadline.isoformat()}")
    lines.append("evidence:")
    lines.extend(f"  {item.url}" for item in report.evidence)
    return lines


@follow_up_app.command("report")
def report_cmd(task_id: str, as_json: JsonOpt = False) -> None:
    """Show the latest report of a task. Reports are kept even if delivery fails."""
    try:
        reports = _store().reports_for(task_id)
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    if not reports:
        raise _fail(f"no report for {task_id}; reports exist only for stopped tasks")
    latest = reports[-1]
    if as_json:
        typer.echo(_dump(latest.model_dump(mode="json", by_alias=True)))
    else:
        typer.echo("\n".join(_render_report(latest)))


@follow_up_app.command("deliveries")
def deliveries_cmd(as_json: JsonOpt = False) -> None:
    """List notification deliveries and their receipts."""
    try:
        rows = _store().deliveries()
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    if as_json:
        typer.echo(_dump([d.model_dump(mode="json", by_alias=True) for d in rows]))
        return
    if not rows:
        typer.echo("no deliveries")
    for d in rows:
        when = d.delivered_at or d.next_attempt_at
        typer.echo(f"{d.task_id}  {d.channel.value}  {d.status.value:<9} "
                   f"attempts={d.attempts}/{d.max_attempts}  "
                   f"{'at' if d.delivered_at else 'next'}={when.isoformat() if when else '-'}"
                   f"  error={d.last_error or '-'}")


notify_app = typer.Typer(help="Opt-in notification channels (off by default).",
                         no_args_is_help=True)
follow_up_app.add_typer(notify_app, name="notify")


@notify_app.command("status")
def notify_status_cmd(as_json: JsonOpt = False) -> None:
    """Show which channels are enabled and since when."""
    try:
        channels = enabled_channels(_store())
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    data = {c.value: (channels[c].isoformat() if c in channels else None) for c in Channel}
    if as_json:
        typer.echo(_dump(data))
        return
    for name, since in data.items():
        typer.echo(f"{name}: {'enabled since ' + since if since else 'disabled'}")


@notify_app.command("enable")
def notify_enable_cmd(channel: Channel) -> None:
    """Enable a channel. Stops reported before the first enable are not sent."""
    try:
        enable_channel(_store(), channel, now=_now())
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    typer.echo(f"{channel.value}: enabled")


@notify_app.command("disable")
def notify_disable_cmd(channel: Channel) -> None:
    """Disable a channel. Pending deliveries are kept and sent if re-enabled."""
    try:
        disable_channel(_store(), channel)
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    typer.echo(f"{channel.value}: disabled")


def _status() -> FollowUpStatus:
    try:
        return build_status(_store(), now=_now())
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc


@follow_up_app.command("status")
def status_cmd(as_json: JsonOpt = False) -> None:
    """Structured overview for HAL and scripts (mq.follow-up-status.v1)."""
    status = _status()
    if as_json:
        typer.echo(_dump(status.model_dump(mode="json", by_alias=True)))
        return
    typer.echo(f"overall: {status.overall}  scheduler: {status.scheduler.state}")
    for task in status.tasks:
        nxt = task.next_check_at.isoformat() if task.next_check_at else "-"
        typer.echo(
            f"  {task.task_id}  {task.state.value:<16} {task.repo}#{task.pull_request}"
            f"  reason={task.last_reason.value if task.last_reason else '-'}  next={nxt}"
            f"  deliveries={','.join(f'{c.value}={v.value}' for c, v in task.deliveries.items()) or '-'}"
        )


@follow_up_app.command("doctor")
def doctor_cmd(as_json: JsonOpt = False) -> None:
    """Check scheduler heartbeat, records, operator requests and deliveries.

    A scheduler that was never registered is reported as disabled, not broken.
    Exit 1 only when something is broken.
    """
    status = _status()
    if as_json:
        typer.echo(
            _dump(
                {
                    "overall": status.overall,
                    "scheduler": status.scheduler.model_dump(mode="json"),
                    "heartbeat": status.heartbeat.model_dump(mode="json")
                    if status.heartbeat
                    else None,
                    "findings": [f.model_dump(mode="json") for f in status.findings],
                }
            )
        )
    else:
        sched = status.scheduler
        interval = f" every {sched.interval_seconds}s" if sched.interval_seconds else ""
        typer.echo(f"follow-up: {status.overall}")
        typer.echo(f"scheduler: {sched.state}{interval}")
        beat = status.heartbeat
        if beat:
            finished = beat.finished_at.isoformat() if beat.finished_at else "not finished"
            typer.echo(f"last run: started {beat.started_at.isoformat()}, {finished}")
        else:
            typer.echo("last run: never")
        for finding in status.findings:
            scope = f" {finding.task_id}" if finding.task_id else ""
            count = f" x{finding.count}" if finding.count else ""
            typer.echo(f"  [{finding.severity}] {finding.code}{scope}{count}")
    if status.overall == "broken":
        raise typer.Exit(1)


scheduler_app = typer.Typer(
    help="Record whether an external scheduler (e.g. launchd via mqlaunch) calls `run`.",
    no_args_is_help=True,
)
follow_up_app.add_typer(scheduler_app, name="scheduler")


@scheduler_app.command("register")
def scheduler_register_cmd(
    interval: Annotated[
        int, typer.Option("--interval", help="Seconds between runs, 60-3600.")
    ],
) -> None:
    """Called by a scheduler installer. Does not install anything itself."""
    if not 60 <= interval <= 3600:
        raise _fail("--interval must be between 60 and 3600 seconds")
    try:
        register_scheduler(_store(), interval_seconds=interval, now=_now())
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    typer.echo(f"scheduler registered: every {interval}s")


@scheduler_app.command("unregister")
def scheduler_unregister_cmd() -> None:
    """Called when the scheduler is disabled. Tasks and reports are kept."""
    try:
        unregister_scheduler(_store())
    except FollowUpStoreError as exc:
        raise _fail(str(exc)) from exc
    typer.echo("scheduler unregistered; tasks and reports are kept")


# Explicit continuation is never called by run_cycle or the scheduler.
from .pr_continuation_cli import continuation_app  # noqa: E402

follow_up_app.add_typer(continuation_app, name="continuation")
