"""Explicit, durable queue workers for Codex and Claude. No blind write retries."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import stat
import subprocess
import sys
import time
import uuid

from .task_queue import TaskQueue, TaskQueueError, _worker_busy
from .verify_changes import check_receipt
from .worker_adapters import (
    command,
    completed,
    engine_hash,
    executable_hash,
    failure_reason,
    prepare_adapter,
)
from .worker_process import execute

SCHEMA = "mq.agent-worker-status.v1"
ACTIVE = {"prepared", "dispatching", "running", "verifying", "uncertain"}


def stopped_state(reason: str | None) -> str:
    if reason in ("cancel", "task_cancelled"):
        return "cancelled"
    if reason in ("pause", "revoke", "task_paused"):
        return "paused"
    return "needs_operator"


def stamp(value: float | None = None) -> str:
    return datetime.fromtimestamp(
        time.time() if value is None else value, timezone.utc
    ).isoformat()


class AgentWorker:
    def __init__(self, queue: TaskQueue | None = None):
        self.queue = queue or TaskQueue()

    @contextmanager
    def lease(self, task_id: str):
        self.queue._validate_id(task_id)
        directory = self.queue.dir / "worker-locks"
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        info = directory.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise TaskQueueError("Worker lock directory must be private")
        fd = os.open(directory / task_id, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
            ):
                raise TaskQueueError("Worker lock must be a private regular file")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise TaskQueueError("Worker is busy; lease cannot be stolen") from exc
            yield
        finally:
            os.close(fd)

    def update(self, task_id: str, token: str, **fields) -> dict:
        with self.queue._transaction() as db:
            task = self.queue._load(db, task_id)
            worker = task.get("worker", {})
            if worker.get("token") != token:
                raise TaskQueueError("Worker authority changed")
            worker.update(fields)
            self.queue._save(db, task)
            return dict(worker)

    def prepare(
        self,
        task_id: str,
        *,
        agent: str,
        model: str,
        seconds: int,
        confirm: bool,
        max_cost_usd: float | None = None,
    ) -> dict:
        if not confirm:
            raise TaskQueueError("Explicit --confirm required to grant an agent run")
        if type(seconds) is not int or not 1 <= seconds <= 86400:
            raise TaskQueueError("seconds must be between 1 and 86400")
        with self.lease(task_id):
            task = self.queue.show(task_id)
            if _worker_busy(task):
                raise TaskQueueError("Worker is reserved; reconcile before a new grant")
            if seconds > task["budget_minutes"] * 60:
                raise TaskQueueError("Run exceeds task time budget")
            profile = prepare_adapter(agent, model, max_cost_usd)
            if task["status"] in ("queued", "paused", "handoff"):
                task = self.queue.claim(task_id, agent)
            self.queue._owned(task, agent, {"active"})
            self.queue._worktree(task, Path(task["worktree"]))
            command(profile, Path(task["worktree"]))
            # This private same-user grant authorizes exactly one dispatch.
            now = time.time()
            record = {
                **profile,
                "token": uuid.uuid4().hex,
                "state": "prepared",
                "reason": None,
                "scope": self.queue._diff_state(task),
                "base_commit": task["base_commit"],
                "created_at": stamp(now),
                "deadline": now + seconds,
                "seconds": seconds,
                "heartbeat_at": None,
                "lease_expires_at": now + 5,
                "control": None,
                "verification_status": None,
            }
            with self.queue._transaction() as db:
                current = self.queue._load(db, task_id)
                if (
                    current["status"] != "active"
                    or current["owner"] != agent
                    or _worker_busy(current)
                ):
                    raise TaskQueueError("Queue ownership changed")
                if "worker" in current:
                    current.setdefault("worker_history", []).append(current["worker"])
                current["worker"] = record
                self.queue._save(db, current)
            return record

    def _pulse(self, task_id: str, token: str) -> str | None:
        task = self.queue.show(task_id)
        worker = task["worker"]
        if worker["token"] != token:
            return "authority_changed"
        if worker.get("control"):
            return worker["control"]
        if task["status"] != "active" or task["owner"] != worker["agent"]:
            return "task_" + task["status"]
        if time.time() >= worker["deadline"]:
            return "timeout"
        now = time.time()
        self.update(
            task_id,
            token,
            heartbeat_at=stamp(now),
            lease_expires_at=min(now + 5, worker["deadline"]),
        )
        return None

    def _scope_valid(self, task: dict, worker: dict, *, after: bool = False) -> bool:
        try:
            root, _ = self.queue._worktree(task, Path(task["worktree"]))
            current = self.queue._diff_state(task)
            scope = worker.get("result_scope") if after else worker["scope"]
            return (
                scope is not None
                and all(
                    current[k] == scope[k]
                    for k in (
                        "head",
                        "branch",
                        "worktree",
                        "diff_sha256",
                        "changed_files",
                    )
                )
                and executable_hash(worker["executable"]) == worker["executable_sha256"]
                and engine_hash() == worker["engine_sha256"]
                and task["base_commit"] == worker["base_commit"]
                and root == Path(scope["worktree"])
            )
        except (OSError, ValueError, KeyError):
            return False

    def run(self, task_id: str, token: str, *, auto_verify: bool = True) -> dict:
        with self.lease(task_id):
            task = self.queue.show(task_id)
            worker = task.get("worker", {})
            if worker.get("token") != token or worker.get("state") != "prepared":
                raise TaskQueueError(
                    "Worker dispatch is not prepared; inspect recovery state"
                )
            reason = self._pulse(task_id, token)
            if reason or not self._scope_valid(task, worker):
                return self.update(
                    task_id,
                    token,
                    state=stopped_state(reason),
                    reason=reason or "scope_changed",
                )
            root = Path(task["worktree"])
            prompt = (
                "Perform only this bounded task in the current worktree. Do not commit, push, merge, "
                "deploy, change permissions, or change .mq/verification.json. Preserve existing work.\n"
                + task["goal"]
            ).encode()
            self.update(task_id, token, state="dispatching", started_at=stamp())
            try:
                self.update(task_id, token, state="running", pid=os.getpid())
                reason, code, output = execute(
                    command(worker, root),
                    root,
                    prompt,
                    max(0.001, worker["deadline"] - time.time()),
                    lambda: self._pulse(task_id, token),
                    launched=lambda pid: self.update(task_id, token, agent_pid=pid),
                )
            except KeyboardInterrupt:
                self.update(
                    task_id, token, state="needs_operator", reason="interrupted"
                )
                raise
            except (OSError, ValueError):
                return self.update(
                    task_id,
                    token,
                    state="needs_operator",
                    reason="agent_launch_or_state_error",
                )
            if reason or code != 0 or not completed(worker["agent"], output):
                state = stopped_state(reason)
                return self.update(
                    task_id,
                    token,
                    state=state,
                    reason=reason or failure_reason(worker["agent"], output),
                    exit_code=code,
                    finished_at=stamp(),
                )
            # Commits/branch changes are not part of this grant.
            latest = self.queue.show(task_id)
            result_scope = self.queue._diff_state(latest)
            if any(
                result_scope[k] != worker["scope"][k]
                for k in ("head", "branch", "worktree")
            ):
                return self.update(
                    task_id, token, state="needs_operator", reason="revision_changed"
                )
            self.update(
                task_id,
                token,
                state="awaiting_verification",
                result_scope=result_scope,
                agent_finished_at=stamp(),
                verification_status="MISSING",
            )
            if auto_verify:
                from .worker_verification import verify_worker

                if not verify_worker(self, task_id, token):
                    return self.queue.show(task_id)["worker"]
            return self._finish(task_id, token)

    def _finish(self, task_id: str, token: str) -> dict:
        task = self.queue.show(task_id)
        worker = task["worker"]
        from .worker_verification import trusted_config

        if not trusted_config(task):
            return self.update(
                task_id,
                token,
                state="needs_operator",
                reason="verification_config_changed",
            )
        if worker["token"] != token or not self._scope_valid(task, worker, after=True):
            return self.update(
                task_id, token, state="needs_operator", reason="scope_changed"
            )
        reason = self._pulse(task_id, token)
        if reason is not None:
            return self.update(
                task_id, token, state=stopped_state(reason), reason=reason
            )
        try:
            receipt = check_receipt(Path(task["worktree"]), base=task["base_commit"])
            if receipt["status"] != "PASS":
                return self.update(
                    task_id,
                    token,
                    state="awaiting_verification",
                    reason="verification_required",
                    verification_status=receipt["status"],
                )
            finished = self.queue.complete(
                task_id, worker["agent"], require_active=True, worker_token=token
            )
        except (ValueError, OSError):
            return self.update(
                task_id,
                token,
                state="needs_operator",
                reason="verification_or_queue_changed",
            )
        return finished["worker"]

    def start(self, task_id: str, **grant) -> dict:
        record = self.prepare(task_id, **grant)
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        try:
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "mq_agent.agent_worker",
                    str(self.queue.dir),
                    task_id,
                    record["token"],
                ],
                cwd=Path(__file__).resolve().parents[1],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
        except OSError:
            return self.update(
                task_id,
                record["token"],
                state="needs_operator",
                reason="supervisor_launch_failed",
            )
        return record

    def control(self, task_id: str, action: str) -> dict:
        if action not in ("pause", "cancel", "revoke"):
            raise TaskQueueError("Unknown worker control")
        with self.queue._transaction() as db:
            task = self.queue._load(db, task_id)
            worker = task.get("worker")
            if not worker or task["status"] in ("completed", "cancelled"):
                raise TaskQueueError("No controllable worker")
            worker["control"] = action
            task["status"] = "cancelled" if action == "cancel" else "paused"
            self.queue._save(db, task)
            return dict(worker)

    def recover(self, task_id: str) -> dict:
        with self.lease(task_id):
            task = self.queue.show(task_id)
            worker = task.get("worker")
            if not worker:
                raise TaskQueueError("No worker record")
            token = worker["token"]
            if worker["state"] in ("awaiting_verification",):
                return self._finish(task_id, token)
            if worker["state"] in ACTIVE:
                if worker["state"] == "prepared":
                    if time.time() < worker["lease_expires_at"]:
                        return worker
                    # No dispatch intent exists: the original, unextended grant may run once.
                else:
                    return self.update(
                        task_id,
                        token,
                        state="uncertain",
                        reason="inspect_side_effects_no_replay",
                    )
            else:
                return worker
        return self.run(task_id, token)

    def inspect(self, task_id: str) -> dict:
        task = self.queue.show(task_id)
        scope = self.queue._diff_state(task)
        return {
            "task_id": task_id,
            "head": scope["head"],
            "diff_sha256": scope["diff_sha256"],
            "changed_files": scope["changed_files"],
        }

    def resolve(
        self, task_id: str, *, confirm_stopped: bool, head: str, diff: str
    ) -> dict:
        if not confirm_stopped:
            raise TaskQueueError(
                "Inspect and stop all child processes, then --confirm-stopped"
            )
        with self.lease(task_id):
            task = self.queue.show(task_id)
            record = task.get("worker", {})
            if record.get("state") != "uncertain":
                raise TaskQueueError("Only an uncertain worker needs manual resolution")
            scope = self.queue._diff_state(task)
            if scope["head"] != head or scope["diff_sha256"] != diff:
                raise TaskQueueError("Reviewed source state changed")
            for field in ("agent_pid", "verification_pid"):
                pid = record.get(field)
                if pid:
                    try:
                        os.killpg(pid, 0)
                    except ProcessLookupError:
                        pass
                    else:
                        raise TaskQueueError(
                            "Recorded process group still exists; inspect externally"
                        )
            return self.update(
                task_id,
                record["token"],
                state="needs_operator",
                reason="operator_confirmed_stopped",
                resolved_at=stamp(),
            )

    def status(self, task_id: str | None = None) -> dict:
        try:
            tasks = [self.queue.show(task_id)] if task_id else self.queue.list()
            records = []
            for task in tasks:
                worker = task.get("worker")
                if worker:
                    records.append(
                        {
                            "task_id": task["id"],
                            "agent": worker["agent"],
                            "state": worker["state"],
                            "reason": worker.get("reason"),
                            "heartbeat_at": worker.get("heartbeat_at"),
                            "lease_current": worker["state"] in ACTIVE
                            and time.time() < worker["lease_expires_at"],
                            "deadline": stamp(worker["deadline"]),
                            "verification_status": worker.get("verification_status"),
                            "next_action": (
                                "recover"
                                if worker.get("control")
                                and worker["state"] == "awaiting_verification"
                                else "none"
                                if worker["state"] in ("completed", "cancelled")
                                else "new-grant"
                                if worker["state"] == "paused"
                                else "verify-changes"
                                if worker["state"] == "awaiting_verification"
                                else "inspect"
                                if worker["state"] in ("uncertain", "needs_operator")
                                else "wait"
                            ),
                        }
                    )
            return {
                "schema": SCHEMA,
                "available": True,
                "error": None,
                "tasks": records,
            }
        except (ValueError, OSError, KeyError, TypeError):
            return {
                "schema": SCHEMA,
                "available": False,
                "error": "worker_state_unavailable",
                "tasks": [],
            }


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        return 2
    worker = AgentWorker(TaskQueue(Path(args[0])))
    try:
        worker.run(args[1], args[2])
    except (ValueError, OSError):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
