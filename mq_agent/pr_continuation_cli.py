"""Explicit, bounded PR continuation, separate from read-only follow-up run."""
from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import typer

from .follow_up import FollowUp, completion_satisfied
from .follow_up_github import GhCli, GitHubObserver
from .pr_continuation import Approval, ApprovalStore, broker
from .tools.mcp_bridge import MCPBridge

continuation_app = typer.Typer(no_args_is_help=True,
    help='Explicit approved squash merge and separate main verification. Not run by the watcher.')


def _bridge() -> MCPBridge:
    return MCPBridge()


def _payload(value: Any) -> dict:
    """Read current FastMCP HTTP content/structured result, failing closed."""
    if isinstance(value, dict):
        if 'schema' in value or 'status' in value:
            return value
        if value.get('type') == 'text':
            return _payload(json.loads(value['text']))
        for key in ('structuredContent', 'content', 'result'):
            if key in value:
                return _payload(value[key])
    if isinstance(value, (tuple, list)):
        for item in reversed(value):
            try:
                return _payload(item)
            except (ValueError, KeyError, TypeError):
                pass
    raise ValueError('mq-mcp unavailable or unsupported response')


def _error(exc: Exception) -> None:
    # No provider output, credentials or filesystem paths in CLI errors.
    typer.echo(f'continuation refused ({type(exc).__name__}); inspect approval and service configuration', err=True)
    raise typer.Exit(2)


@continuation_app.command('approve')
def approve_cmd(
    repo: str = typer.Option(..., '--repo'),
    pr: int = typer.Option(..., '--pr', min=1),
    head: str = typer.Option(..., '--head', help='Exact reviewed head SHA, never inferred.'),
    hours: int = typer.Option(1, '--hours', min=1, max=24),
    approval_id: str | None = typer.Option(None, '--approval-id'),
    confirm: bool = typer.Option(False, '--confirm', help='Explicitly approve this squash merge.'),
) -> None:
    """Record an expiring local approval using live policy and authenticated operator."""
    if not confirm:
        typer.echo('Approval requires --confirm and an explicitly reviewed --head.', err=True)
        raise typer.Exit(2)
    try:
        snapshot = _payload(_bridge().call_tool('github_merge_preflight', {'repo': repo, 'pull_request': pr}))
        if (snapshot.get('schema') != 'mq.pr-merge-preflight.v1' or
            snapshot.get('repo') != repo or snapshot.get('pull_request') != pr or
            snapshot.get('head_sha') != head):
            raise ValueError('preflight target differs from reviewed revision')
        now = datetime.now(UTC)
        record = Approval(
            approval_id=approval_id or f'merge-{uuid.uuid4().hex}', operator=snapshot['operator'],
            repo=repo, pull_request=pr, head_sha=head, base=snapshot['base'],
            base_sha=snapshot['base_sha'], policy=snapshot['policy'],
            created_at=now, expires_at=now + timedelta(hours=hours),
        )
        ApprovalStore().create(record)
        typer.echo(record.model_dump_json(by_alias=True, indent=2))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        _error(exc)


@continuation_app.command('show')
def show_cmd(approval_id: str) -> None:
    """Show immutable target, intent, receipt and historical verification time."""
    try:
        typer.echo(ApprovalStore().load(approval_id).model_dump_json(by_alias=True, indent=2))
    except (ValueError, OSError, RuntimeError) as exc:
        _error(exc)


@continuation_app.command('revoke')
def revoke_cmd(approval_id: str) -> None:
    """Stop a waiting approval; an already in-flight attempt cannot be recalled."""
    try:
        record = ApprovalStore().revoke(approval_id, now=datetime.now(UTC))
        typer.echo(record.model_dump_json(by_alias=True, indent=2))
    except (ValueError, OSError, RuntimeError) as exc:
        _error(exc)


def _verify_main(record: Approval, store: ApprovalStore) -> dict:
    """Use the established observer and evidence predicate, never a merge receipt alone."""
    if record.merge_sha is None:
        return {'status': 'denied', 'reason': 'missing_merge_receipt'}
    now = datetime.now(UTC)
    job = FollowUp.model_validate({
        'schema': 'mq.follow-up.v1', 'task_id': record.approval_id, 'kind': 'github_pr',
        'owner': record.operator, 'state': 'registered',
        'target': {'repo': record.repo, 'pull_request': record.pull_request, 'head_sha': record.head_sha},
        'completion': 'main_verified', 'created_at': now, 'updated_at': now,
        'deadline': now + timedelta(minutes=5), 'max_checks': 1,
    })
    probe = GitHubObserver(GhCli(hostname='github.com')).probe(job, now)
    observation = probe.observation
    if observation.head_sha != record.head_sha:
        return {'status': 'denied', 'reason': 'head_changed'}
    if observation.pr_merged and observation.merge_sha != record.merge_sha:
        return {'status': 'denied', 'reason': 'merge_receipt_changed'}
    if observation.main_sha is not None and observation.main_sha != record.merge_sha:
        return {'status': 'main_changed', 'reason': 'current_main_differs_from_receipt'}
    if probe.reason:
        return {'status': 'main_pending', 'reason': probe.reason.value}
    checked = datetime.now(UTC)
    job = FollowUp.model_validate({**job.model_dump(by_alias=True), 'last_observation': observation})
    if completion_satisfied(job, now=checked):
        store.verified(record.approval_id, merge_sha=record.merge_sha, now=checked)
        return {'status': 'main_verified', 'merge_sha': record.merge_sha, 'verified_at': checked.isoformat()}
    return {'status': 'main_pending', 'reason': 'main_checks_not_verified'}


@continuation_app.command('execute')
def execute_cmd(
    approval_id: str,
    wait_seconds: int = typer.Option(0, '--wait-seconds', min=0, max=86400),
    interval: int = typer.Option(30, '--interval', min=5, max=300),
) -> None:
    """Explicitly attempt once; optionally wait for CI, then verify exact main.

    Repeating the command after a crash reconciles an attempt using GET only.
    Waiting holds no approval lock; revocation can stop the next write attempt.
    """
    end = time.monotonic() + wait_seconds
    store = ApprovalStore()
    try:
        while True:
            record = store.load(approval_id)
            if record.state == 'merged':
                result = _verify_main(record, store)
            else:
                result = _payload(_bridge().call_tool('github_merge_approved', {'approval_id': approval_id}))
                if result.get('status') not in {'waiting', 'denied', 'uncertain', 'merged'}:
                    raise ValueError('unsupported executor result')
                if result.get('status') == 'merged':
                    result = _verify_main(store.load(approval_id), store)
            if result.get('status') not in {'waiting', 'main_pending'} or time.monotonic() >= end:
                typer.echo(json.dumps(result, indent=2))
                if result.get('status') not in {'waiting', 'main_pending', 'main_verified'}:
                    raise typer.Exit(2)
                return
            time.sleep(min(interval, max(0, end - time.monotonic())))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        _error(exc)


@continuation_app.command('broker', hidden=True,
    context_settings={'allow_extra_args': True, 'ignore_unknown_options': True})
def broker_cmd(ctx: typer.Context) -> None:
    """Private local IPC; approval creation is deliberately not exposed via MCP."""
    raise typer.Exit(broker(ctx.args))
