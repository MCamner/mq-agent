"""Private, single-use approval authority for explicit PR continuation.

The MCP executor holds a broker transaction across the GitHub request. The
watcher never imports this module. A durable attempt is never dispatched twice.
"""
from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Iterator, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .follow_up import Identifier, PositiveInt, Repo, Sha
from .follow_up_store import FollowUpStore, _check_id, _read_nofollow

Fingerprint = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Login = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}$")]


class Approval(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, populate_by_name=True)
    schema_id: Literal['mq.pr-merge-approval.v1'] = Field(default='mq.pr-merge-approval.v1', alias='schema')
    approval_id: Identifier
    operator: Login
    repo: Repo
    pull_request: PositiveInt
    head_sha: Sha
    base: Literal['main'] = 'main'
    base_sha: Sha
    policy: Fingerprint
    action: Literal['squash_merge'] = 'squash_merge'
    created_at: AwareDatetime
    expires_at: AwareDatetime
    state: Literal['approved', 'revoked', 'attempted', 'merged'] = 'approved'
    attempted_at: AwareDatetime | None = None
    merge_sha: Sha | None = None
    main_verified_at: AwareDatetime | None = None

    @model_validator(mode='after')
    def consistent(self) -> Approval:
        if not self.created_at < self.expires_at <= self.created_at + timedelta(hours=24):
            raise ValueError('approval lifetime must be positive and at most 24 hours')
        if (self.state in {'attempted', 'merged'}) != (self.attempted_at is not None):
            raise ValueError('attempt state must carry durable intent')
        if self.attempted_at is not None and not self.created_at <= self.attempted_at < self.expires_at:
            raise ValueError('attempt outside approved lifetime')
        if (self.state == 'merged') != (self.merge_sha is not None):
            raise ValueError('merged state must carry merge receipt')
        if self.main_verified_at is not None and (self.state != 'merged' or self.attempted_at is None or self.main_verified_at < self.attempted_at):
            raise ValueError('verification requires a completed merge attempt')
        return self


def authorize(record: Approval, *, operator: str, policy: str, now: datetime) -> None:
    if record.state != 'approved':
        raise ValueError(f'approval is {record.state}; no new write is permitted')
    if operator != record.operator or policy != record.policy:
        raise ValueError('operator or policy changed; new approval required')
    if not record.created_at <= now < record.expires_at:
        raise ValueError('approval expired or clock rolled back')


class ApprovalStore:
    def __init__(self, root: Path | None = None):
        self.root = root or Path(os.environ.get(
            'MQ_PR_CONTINUATION_ROOT', str(Path.home() / '.mq' / 'pr-continuation' / 'v1')
        )).expanduser()
        self.files = FollowUpStore(self.root)

    def path(self, approval_id: str) -> Path:
        return self.root / 'tasks' / f'{_check_id(approval_id)}.json'

    def load(self, approval_id: str) -> Approval:
        self.files._ensure()
        path = self.path(approval_id)
        info = path.lstat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('approval is not private to this user')
        record = Approval.model_validate_json(_read_nofollow(path))
        if record.approval_id != approval_id:
            raise ValueError('approval id differs from file identity')
        return record

    def _write(self, record: Approval) -> None:
        record = Approval.model_validate(record.model_dump())
        self.files._atomic_write(self.path(record.approval_id), record.model_dump_json(by_alias=True, indent=2))
        # Authorization fails if intent durability cannot be confirmed.
        fd = os.open(self.path(record.approval_id).parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def create(self, record: Approval) -> None:
        with self.files.lease(record.approval_id):
            if self.path(record.approval_id).exists() or self.path(record.approval_id).is_symlink():
                raise ValueError('approval already exists')
            self._write(record)

    def revoke(self, approval_id: str, *, now: datetime) -> Approval:
        with self.files.lease(approval_id):
            record = self.load(approval_id)
            if now < record.created_at or record.state not in {'approved', 'revoked'}:
                raise ValueError('cannot revoke an in-flight or completed attempt')
            record = Approval.model_validate({**record.model_dump(), 'state': 'revoked'})
            self._write(record)
            return record

    @contextmanager
    def transaction(self, approval_id: str, *, operator: str, policy: str,
                    now: datetime) -> Iterator[Approval]:
        with self.files.lease(approval_id):
            record = self.load(approval_id)
            authorize(record, operator=operator, policy=policy, now=now)
            attempted = Approval.model_validate({**record.model_dump(),
                                                'state': 'attempted', 'attempted_at': now})
            self._write(attempted)
            yield attempted

    def receipt(self, approval_id: str, *, merge_sha: str) -> Approval:
        with self.files.lease(approval_id):
            record = self.load(approval_id)
            return self._receipt(record, merge_sha)

    def verified(self, approval_id: str, *, merge_sha: str, now: datetime) -> None:
        with self.files.lease(approval_id):
            record = self.load(approval_id)
            if record.state != 'merged' or record.merge_sha != merge_sha:
                raise ValueError('verification does not match merge receipt')
            record = Approval.model_validate({**record.model_dump(), 'main_verified_at': now})
            self._write(record)

    def _receipt(self, record: Approval, merge_sha: str) -> Approval:
        if record.state not in {'attempted', 'merged'}:
            raise ValueError('receipt without durable attempt')
        if record.merge_sha is not None and record.merge_sha != merge_sha:
            raise ValueError('conflicting merge receipt')
        record = Approval.model_validate({**record.model_dump(),
                                         'state': 'merged', 'merge_sha': merge_sha})
        self._write(record)
        return record


def broker(argv: list[str] | None = None) -> int:
    """Fixed-command local IPC for mq-mcp, not an MCP approval-creation tool.

    The transaction keeps its lock until the executor closes stdin or sends a
    bounded receipt. EOF/crash leaves attempted state; recovery is GET-only.
    """
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['show', 'transaction', 'receipt'])
    parser.add_argument('approval_id')
    parser.add_argument('--operator')
    parser.add_argument('--policy')
    parser.add_argument('--merge-sha')
    args = parser.parse_args(argv)
    store = ApprovalStore()
    try:
        if args.command == 'show':
            print(store.load(args.approval_id).model_dump_json(by_alias=True))
        elif args.command == 'receipt':
            print(store.receipt(args.approval_id, merge_sha=args.merge_sha).model_dump_json(by_alias=True))
        else:
            with store.transaction(args.approval_id, operator=args.operator,
                                   policy=args.policy, now=datetime.now(UTC)) as record:
                print(record.model_dump_json(by_alias=True), flush=True)
                line = sys.stdin.readline(1024)
                if line:
                    payload = json.loads(line)
                    if set(payload) != {'merge_sha'}:
                        raise ValueError('unexpected receipt')
                    store._receipt(record, payload['merge_sha'])
        return 0
    except (ValueError, OSError, RuntimeError):
        print('continuation authority refused or unavailable', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(broker())
