"""CodeGraph measurement commands."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

codegraph_app = typer.Typer(
    help="Measure CodeGraph discovery against reading the source files in full.",
    no_args_is_help=True,
)


@codegraph_app.command("measure")
def measure_cmd(
    task: Annotated[str, typer.Argument(help="Short task description.")],
    symbol: Annotated[str, typer.Option("--symbol", help="Symbol to look up in CodeGraph.")],
    baseline: Annotated[
        list[str], typer.Option("--baseline", help="Repo-relative file the broad read covers. Repeatable.")
    ],
    repo: Annotated[Path, typer.Option("--repo", help="Repository with a CodeGraph index.")] = Path("."),
    verify_command: Annotated[
        str | None, typer.Option("--verify-command", help="Test command to run in the repository, without a shell.")
    ] = None,
    output: Annotated[Path | None, typer.Option("--output", help="Write the record to a new file.")] = None,
) -> None:
    """Measure one symbol lookup and emit a codegraph-measurement.v1 record."""
    from mq_agent.tools.codegraph_measure import MeasurementError, measure

    try:
        if output is not None and output.exists():
            raise MeasurementError(f"output file already exists: {output}")
        payload = measure(task, repo=repo, symbol=symbol, baseline=baseline, verify_command=verify_command)
        text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        if output is None:
            typer.echo(text, nl=False)
            return
        with output.open("x", encoding="utf-8") as handle:
            handle.write(text)
    except (MeasurementError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Wrote {output}")


@codegraph_app.command("validate")
def validate_cmd(
    file: Annotated[Path, typer.Argument(help="Measurement record to check.")],
) -> None:
    """Check a measurement file against the contract and its publishing rules."""
    from mq_agent.tools.codegraph_measure import record_problems

    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        typer.echo(f"{file}: {exc}", err=True)
        raise typer.Exit(1) from exc
    problems = record_problems(payload)
    for problem in problems:
        typer.echo(f"{file}: {problem}", err=True)
    if problems:
        raise typer.Exit(1)
    typer.echo(f"{file}: valid, {len(payload['measurements'])} measurement(s)")
