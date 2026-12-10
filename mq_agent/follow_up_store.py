"""Durable follow-up store under ``~/.mq/follow-up/v1/``.

Records are validated on every read and write. A file that cannot be read as a
valid ``mq.follow-up.v1`` record is *unavailable* state: it is reported and left
in place for explicit recovery, never treated as an empty queue or reset.

The per-task lease is an exclusive ``flock`` on ``locks/<task_id>.lock``. The
operating system drops it when the holding process exits or is killed, so a
crashed worker never leaves a task stuck. A lease authorizes observation and
local state writes only; it never authorizes a tool write or workflow resume.
"""

from __future__ import annotations

import errno
import fcntl
import json
import os
import re
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic import ValidationError

from .follow_up import FollowUp, FollowUpEvent

ENV_ROOT = "MQ_FOLLOW_UP_ROOT"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_DIRS = ("tasks", "events", "locks")


class FollowUpStoreError(RuntimeError):
    """Stored follow-up state is unavailable or cannot be written safely."""


class LeaseBusy(FollowUpStoreError):
    """Another worker holds this task's lease."""


def default_root() -> Path:
    configured = os.environ.get(ENV_ROOT)
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".mq" / "follow-up" / "v1"


def _check_id(task_id: str) -> str:
    if not _ID.fullmatch(task_id or ""):
        raise FollowUpStoreError(f"invalid task id: {task_id!r}")
    return task_id


def _read_nofollow(path: Path) -> str:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as exc:
        if exc.errno == errno.ENOENT:
            raise FileNotFoundError(path) from exc
        raise FollowUpStoreError(f"unavailable: cannot open {path.name}: {exc.strerror}") from exc
    with os.fdopen(fd, encoding="utf-8") as handle:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise FollowUpStoreError(f"unavailable: {path.name} is not a regular file")
        try:
            return handle.read()
        except UnicodeDecodeError as exc:
            raise FollowUpStoreError(f"unavailable: {path.name} is not UTF-8") from exc


class FollowUpStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or default_root()
        self._held: set[str] = set()

    # -- layout -----------------------------------------------------------
    def _ensure(self) -> None:
        for path in (self.root, *(self.root / name for name in _DIRS)):
            if path.is_symlink():
                raise FollowUpStoreError(f"refusing symlink in store path: {path.name}")
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            info = path.stat()
            if info.st_uid != os.getuid():
                raise FollowUpStoreError(f"store directory not owned by this user: {path.name}")
            if info.st_mode & 0o077:
                os.chmod(path, 0o700)

    def _task_path(self, task_id: str) -> Path:
        return self.root / "tasks" / f"{_check_id(task_id)}.json"

    def _require_lease(self, task_id: str) -> None:
        if task_id not in self._held:
            raise FollowUpStoreError(f"write without lease for task {task_id}")

    # -- lease ------------------------------------------------------------
    @contextmanager
    def lease(self, task_id: str) -> Iterator[None]:
        _check_id(task_id)
        self._ensure()
        if task_id in self._held:
            raise LeaseBusy(f"lease already held in this process: {task_id}")
        path = self.root / "locks" / f"{task_id}.lock"
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LeaseBusy(f"task is held by another worker: {task_id}") from exc
            self._held.add(task_id)
            try:
                yield
            finally:
                self._held.discard(task_id)
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    # -- records ----------------------------------------------------------
    def task_ids(self) -> list[str]:
        self._ensure()
        ids = []
        for entry in (self.root / "tasks").iterdir():
            if entry.suffix == ".json" and _ID.fullmatch(entry.stem):
                ids.append(entry.stem)
        return sorted(ids)

    def exists(self, task_id: str) -> bool:
        self._ensure()
        path = self._task_path(task_id)
        return path.exists() or path.is_symlink()

    def load(self, task_id: str) -> FollowUp:
        self._ensure()
        path = self._task_path(task_id)
        try:
            text = _read_nofollow(path)
        except FileNotFoundError as exc:
            raise FollowUpStoreError(f"no such follow-up: {task_id}") from exc
        try:
            job = FollowUp.model_validate_json(text)
        except ValidationError as exc:
            raise FollowUpStoreError(
                f"unavailable: {task_id} is not a valid mq.follow-up.v1 record "
                f"({exc.error_count()} errors); file kept for recovery"
            ) from exc
        if job.task_id != task_id:
            raise FollowUpStoreError(f"unavailable: {path.name} holds task {job.task_id}")
        return job

    def create(self, job: FollowUp) -> None:
        self._require_lease(job.task_id)
        if self.exists(job.task_id):
            raise FollowUpStoreError(f"follow-up already exists: {job.task_id}")
        self._write(job)

    def save(self, job: FollowUp) -> None:
        self._require_lease(job.task_id)
        if not self.exists(job.task_id):
            raise FollowUpStoreError(f"no such follow-up: {job.task_id}")
        self._write(job)

    def _write(self, job: FollowUp) -> None:
        # Validate the exact bytes that will be stored, not just the object.
        text = job.model_dump_json(by_alias=True, indent=2) + "\n"
        FollowUp.model_validate_json(text)
        path = self._task_path(job.task_id)
        fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)

    # -- journal ----------------------------------------------------------
    def append_event(self, event: FollowUpEvent) -> None:
        self._require_lease(event.task_id)
        path = self.root / "events" / f"{_check_id(event.task_id)}.jsonl"
        line = event.model_dump_json(by_alias=True) + "\n"
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)

    def events(self, task_id: str) -> list[FollowUpEvent]:
        self._ensure()
        path = self.root / "events" / f"{_check_id(task_id)}.jsonl"
        try:
            text = _read_nofollow(path)
        except FileNotFoundError:
            return []
        events = []
        for number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                event = FollowUpEvent.model_validate(json.loads(line))
            except (ValueError, ValidationError) as exc:
                raise FollowUpStoreError(
                    f"unavailable: {task_id} journal line {number} is invalid"
                ) from exc
            if event.task_id != task_id:
                raise FollowUpStoreError(f"unavailable: {task_id} journal line {number} mismatch")
            events.append(event)
        return events
