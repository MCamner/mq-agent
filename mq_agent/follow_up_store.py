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
from typing import Annotated, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from .follow_up import FollowUp, FollowUpEvent
from .follow_up_report import Channel, Delivery, FollowUpReport

ENV_ROOT = "MQ_FOLLOW_UP_ROOT"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_DIRS = ("tasks", "events", "locks", "reports", "deliveries")
SETTINGS_LEASE = "settings"
_NAMESPACES = frozenset({"task", "delivery", "settings", "heartbeat"})
_M = TypeVar("_M", bound=BaseModel)


class Settings(BaseModel):
    """Local opt-in channels. Internal to the store; not a published contract."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)
    schema_id: Literal["mq.follow-up-settings.v1"] = Field(
        default="mq.follow-up-settings.v1", alias="schema"
    )
    # Channel -> time it was enabled. Reports older than that are not sent.
    channels: dict[Channel, AwareDatetime] = Field(default_factory=dict)
    # Set by the external scheduler's installer; absent means "not scheduled".
    scheduler: SchedulerRegistration | None = None


class SchedulerRegistration(BaseModel):
    """An external scheduler's promise to call `follow-up run` this often."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    interval_seconds: Annotated[int, Field(strict=True, ge=60, le=3600)]
    registered_at: AwareDatetime


class Heartbeat(BaseModel):
    """Start and end of the latest `follow-up run`; counts only, no content."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    # Lets a run finish only its own heartbeat when runs overlap.
    run_id: Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    observations: Annotated[int, Field(strict=True, ge=0)] | None = None
    deliveries_attempted: Annotated[int, Field(strict=True, ge=0)] | None = None
    problems: Annotated[int, Field(strict=True, ge=0)] | None = None


Settings.model_rebuild()


class FollowUpStoreError(RuntimeError):
    """Stored follow-up state is unavailable or cannot be written safely."""


class LeaseBusy(FollowUpStoreError):
    """Another worker holds this task's lease."""


def default_root() -> Path:
    configured = os.environ.get(ENV_ROOT)
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".mq" / "follow-up" / "v1"


def _write_error(path: Path, exc: OSError, verb: str = "write") -> FollowUpStoreError:
    """A failed write (full disk, read-only volume) is a store error for this
    file, never an exception that aborts a whole run."""
    return FollowUpStoreError(
        f"unavailable: cannot {verb} {path.name}: {exc.strerror or exc}"
    )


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
            try:
                path.mkdir(mode=0o700, parents=True, exist_ok=True)
                info = path.stat()
                if info.st_uid != os.getuid():
                    raise FollowUpStoreError(
                        f"store directory not owned by this user: {path.name}"
                    )
                if info.st_mode & 0o077:
                    os.chmod(path, 0o700)
            except OSError as exc:
                raise _write_error(path, exc, "access") from exc

    def _task_path(self, task_id: str) -> Path:
        return self.root / "tasks" / f"{_check_id(task_id)}.json"

    def _require_lease(self, key: str, namespace: str = "task") -> None:
        if f"{namespace}:{key}" not in self._held:
            raise FollowUpStoreError(f"write without lease for {namespace} {key}")

    # -- lease ------------------------------------------------------------
    @contextmanager
    def lease(self, key: str, namespace: str = "task") -> Iterator[None]:
        """Exclusive lease on one task, delivery or the settings file.

        Namespaces use separate lock files ('@' never occurs in an id), so a
        task named like a delivery or "settings" cannot share their lock.
        """
        if namespace not in _NAMESPACES:
            raise FollowUpStoreError(f"unknown lease namespace: {namespace}")
        _check_id(key)
        self._ensure()
        held = f"{namespace}:{key}"
        if held in self._held:
            raise LeaseBusy(f"lease already held in this process: {held}")
        name = f"{key}.lock" if namespace == "task" else f"{namespace}@{key}.lock"
        lock_path = self.root / "locks" / name
        try:
            fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        except OSError as exc:
            raise _write_error(lock_path, exc) from exc
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LeaseBusy(f"{namespace} is held by another worker: {key}") from exc
            self._held.add(held)
            try:
                yield
            finally:
                self._held.discard(held)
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
        self._atomic_write(self._task_path(job.task_id), text)

    def _atomic_write(self, path: Path, text: str) -> None:
        try:
            fd, temp_name = tempfile.mkstemp(
                dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
            )
        except OSError as exc:
            raise _write_error(path, exc) from exc
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except BaseException as exc:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            if isinstance(exc, OSError):
                raise _write_error(path, exc) from exc
            raise
        # The new file is in place and is what every reader now sees. A failed
        # directory fsync only weakens durability across power loss; reporting
        # it as "cannot write" would claim an unsaved record that was saved.
        try:
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass

    def _load_model(self, path: Path, model: type[_M], label: str) -> _M:
        try:
            text = _read_nofollow(path)
        except FileNotFoundError as exc:
            raise FollowUpStoreError(f"no such {label}: {path.stem}") from exc
        try:
            return model.model_validate_json(text)
        except ValidationError as exc:
            raise FollowUpStoreError(
                f"unavailable: {label} {path.stem} is invalid "
                f"({exc.error_count()} errors); file kept for recovery"
            ) from exc

    def _ids(self, directory: str) -> list[str]:
        self._ensure()
        return sorted(
            entry.stem
            for entry in (self.root / directory).iterdir()
            if entry.suffix == ".json" and _ID.fullmatch(entry.stem)
        )

    # -- reports (immutable) ----------------------------------------------
    def create_report(self, report: FollowUpReport) -> bool:
        """Write a report once. Returns False if this stopping point exists."""
        self._require_lease(report.task_id)
        path = self.root / "reports" / f"{report.report_id}.json"
        if path.exists() or path.is_symlink():
            return False
        text = report.model_dump_json(by_alias=True, indent=2) + "\n"
        FollowUpReport.model_validate_json(text)
        self._atomic_write(path, text)
        return True

    def load_report(self, report_id: str) -> FollowUpReport:
        self._ensure()
        path = self.root / "reports" / f"{_check_id(report_id)}.json"
        report = self._load_model(path, FollowUpReport, "report")
        if report.report_id != report_id:
            raise FollowUpStoreError(f"unavailable: report file {report_id} holds another id")
        return report

    def report_ids(self) -> list[str]:
        return self._ids("reports")

    def reports_for(self, task_id: str) -> list[FollowUpReport]:
        """Reports of one task. Unreadable files are skipped here: their task is
        unknown, and one bad file must not hide every other task's reports.
        Whole-store views (`deliveries()`, `follow-up deliveries`) still fail closed."""
        reports = []
        for rid in self.report_ids():
            try:
                report = self.load_report(rid)
            except FollowUpStoreError:
                continue
            if report.task_id == task_id:
                reports.append(report)
        return sorted(reports, key=lambda r: r.result_at)

    # -- deliveries (separate from task state) ----------------------------
    def create_delivery(self, delivery: Delivery) -> bool:
        self._require_lease(delivery.task_id)
        path = self.root / "deliveries" / f"{delivery.delivery_id}.json"
        if path.exists() or path.is_symlink():
            return False
        self._write_delivery(path, delivery)
        return True

    def save_delivery(self, delivery: Delivery) -> None:
        self._require_lease(delivery.delivery_id, "delivery")
        path = self.root / "deliveries" / f"{delivery.delivery_id}.json"
        if not path.exists():
            raise FollowUpStoreError(f"no such delivery: {delivery.delivery_id}")
        self._write_delivery(path, delivery)

    def _write_delivery(self, path: Path, delivery: Delivery) -> None:
        text = delivery.model_dump_json(by_alias=True, indent=2) + "\n"
        Delivery.model_validate_json(text)
        self._atomic_write(path, text)

    def load_delivery(self, delivery_id: str) -> Delivery:
        self._ensure()
        path = self.root / "deliveries" / f"{_check_id(delivery_id)}.json"
        delivery = self._load_model(path, Delivery, "delivery")
        if delivery.delivery_id != delivery_id:
            raise FollowUpStoreError(f"unavailable: delivery file {delivery_id} holds another id")
        return delivery

    def delivery_ids(self) -> list[str]:
        return self._ids("deliveries")

    def deliveries(self) -> list[Delivery]:
        return [self.load_delivery(did) for did in self.delivery_ids()]

    def deliveries_for(self, task_id: str) -> list[Delivery]:
        found = []
        for did in self.delivery_ids():
            try:
                delivery = self.load_delivery(did)
            except FollowUpStoreError:
                continue
            if delivery.task_id == task_id:
                found.append(delivery)
        return found

    # -- settings ---------------------------------------------------------
    def load_settings(self) -> Settings:
        self._ensure()
        path = self.root / "settings.json"
        if not path.exists() and not path.is_symlink():
            return Settings()
        return self._load_model(path, Settings, "settings")

    def load_heartbeat(self) -> Heartbeat | None:
        self._ensure()
        path = self.root / "heartbeat.json"
        if not path.exists() and not path.is_symlink():
            return None
        return self._load_model(path, Heartbeat, "heartbeat")

    def save_heartbeat(self, heartbeat: Heartbeat) -> None:
        self._require_lease("heartbeat", "heartbeat")
        text = heartbeat.model_dump_json(indent=2) + "\n"
        Heartbeat.model_validate_json(text)
        self._atomic_write(self.root / "heartbeat.json", text)

    def save_settings(self, settings: Settings) -> None:
        self._require_lease(SETTINGS_LEASE, "settings")
        text = settings.model_dump_json(by_alias=True, indent=2) + "\n"
        Settings.model_validate_json(text)
        self._atomic_write(self.root / "settings.json", text)

    # -- journal ----------------------------------------------------------
    def append_event(self, event: FollowUpEvent) -> None:
        self._require_lease(event.task_id)
        path = self.root / "events" / f"{_check_id(event.task_id)}.jsonl"
        data = (event.model_dump_json(by_alias=True) + "\n").encode("utf-8")
        try:
            fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        except OSError as exc:
            raise _write_error(path, exc) from exc
        try:
            try:
                size = os.fstat(fd).st_size
                if size and os.pread(fd, 1, size - 1) != b"\n":
                    # A partial line from an earlier failure is still there;
                    # appending after it would corrupt the journal for good.
                    raise FollowUpStoreError(
                        f"unavailable: {path.name} ends in a partial line; repair it by hand"
                    )
            except OSError as exc:
                raise _write_error(path, exc) from exc
            try:
                written = 0
                while written < len(data):
                    written += os.write(fd, data[written:])
                os.fsync(fd)
            except OSError as exc:
                # Cut a half-written line off again, so the journal stays readable.
                try:
                    os.ftruncate(fd, size)
                except OSError:
                    raise FollowUpStoreError(
                        f"unavailable: cannot write {path.name}: {exc.strerror or exc}; "
                        "a partial line may remain"
                    ) from exc
                raise _write_error(path, exc) from exc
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
