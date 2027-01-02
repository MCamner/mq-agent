"""Explicit queue worker grants and read-only operator status."""

from __future__ import annotations

import json
from typing import Annotated

import typer

from .agent_worker import AgentWorker
from .task_queue import TaskQueueError

worker_app = typer.Typer(
    help="Run explicit bounded Codex/Claude jobs; no blind retries.",
    no_args_is_help=True,
)
Task = Annotated[str, typer.Argument(help="Existing queue task id.")]
Json = Annotated[bool, typer.Option("--json")]


def emit(value: dict, as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(value, indent=2))
    elif "tasks" in value:
        if not value["available"]:
            typer.echo("Worker status unavailable")
        for task in value["tasks"]:
            typer.echo(
                f"{task['task_id']} {task['agent']} {task['state']} {task['reason'] or '-'} → {task['next_action']}"
            )
    elif "state" in value:
        typer.echo(f"{value['state']}: {value.get('reason') or '-'}")
    else:
        typer.echo(json.dumps(value, indent=2))


def call(method: str, as_json: bool, *args, **kwargs):
    try:
        result = getattr(AgentWorker(), method)(*args, **kwargs)
    except (TaskQueueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    emit(result, as_json)
    return result


@worker_app.command("start")
def start_cmd(
    task_id: Task,
    agent: Annotated[str, typer.Option("--agent", help="codex or claude")],
    model: Annotated[
        str,
        typer.Option("--model", help="Explicit provider model, no automatic selection"),
    ],
    seconds: Annotated[int, typer.Option("--seconds", min=1, max=86400)],
    confirm: Annotated[
        bool,
        typer.Option(
            "--confirm", help="Grant one bounded agent and confined verification run"
        ),
    ] = False,
    max_cost_usd: Annotated[
        float | None,
        typer.Option(
            "--max-cost-usd", help="Claude client-side cap; unavailable for Codex"
        ),
    ] = None,
    json_output: Json = False,
) -> None:
    """Start a detached worker; continues after this command/chat exits."""
    call(
        "start",
        json_output,
        task_id,
        agent=agent,
        model=model,
        seconds=seconds,
        confirm=confirm,
        max_cost_usd=max_cost_usd,
    )


@worker_app.command("run")
def run_cmd(
    task_id: Task,
    agent: Annotated[str, typer.Option("--agent")],
    model: Annotated[str, typer.Option("--model")],
    seconds: Annotated[int, typer.Option("--seconds", min=1, max=86400)],
    confirm: Annotated[bool, typer.Option("--confirm")] = False,
    max_cost_usd: Annotated[float | None, typer.Option("--max-cost-usd")] = None,
    json_output: Json = False,
) -> None:
    """Run a newly confirmed grant in the foreground."""
    try:
        worker = AgentWorker()
        grant = worker.prepare(
            task_id,
            agent=agent,
            model=model,
            seconds=seconds,
            confirm=confirm,
            max_cost_usd=max_cost_usd,
        )
        result = worker.run(task_id, grant["token"])
    except KeyboardInterrupt:
        raise typer.Exit(130)
    except (TaskQueueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    emit(result, json_output)
    if result["state"] != "completed":
        raise typer.Exit(2)


@worker_app.command("status")
def status_cmd(
    task_id: Annotated[str | None, typer.Argument()] = None, json_output: Json = False
) -> None:
    """Read worker state without creating, reconciling or executing jobs."""
    call("status", json_output, task_id)


@worker_app.command("recover")
def recover_cmd(task_id: Task, json_output: Json = False) -> None:
    """Reconcile completed agent work; uncertain attempts never replay."""
    call("recover", json_output, task_id)


@worker_app.command("inspect")
def inspect_cmd(task_id: Task, json_output: Json = False) -> None:
    """Read the current head/diff identity for an operator's recovery review."""
    call("inspect", json_output, task_id)


@worker_app.command("pause")
def pause_cmd(task_id: Task, json_output: Json = False) -> None:
    """Request pause; supervisor stops its process group before releasing lease."""
    call("control", json_output, task_id, "pause")


@worker_app.command("cancel")
def cancel_cmd(task_id: Task, json_output: Json = False) -> None:
    """Cancel the task; an uncertain worker still retains its reservation."""
    call("control", json_output, task_id, "cancel")


@worker_app.command("revoke")
def revoke_cmd(task_id: Task, json_output: Json = False) -> None:
    """Revoke the current grant and request pause."""
    call("control", json_output, task_id, "revoke")


@worker_app.command("resolve")
def resolve_cmd(
    task_id: Task,
    head: Annotated[str, typer.Option("--reviewed-head")],
    diff: Annotated[str, typer.Option("--reviewed-diff")],
    confirm_stopped: Annotated[bool, typer.Option("--confirm-stopped")] = False,
    json_output: Json = False,
) -> None:
    """After external inspection/stopping, release an uncertain worker reservation."""
    call(
        "resolve",
        json_output,
        task_id,
        confirm_stopped=confirm_stopped,
        head=head,
        diff=diff,
    )
