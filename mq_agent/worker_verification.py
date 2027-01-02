"""Run existing repo-owned verification inside a macOS file/network boundary."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import time

from .verify_changes import CONFIG, _receipt_path, check_receipt
from .worker_process import execute


def confined_check(root: Path, command: list[str], timeout: int) -> dict:
    """Keep ordinary check descendants in the outer supervisor's kill group."""
    started = time.monotonic()
    env = dict(os.environ, MACOS_SCRIPTS_HOME=str(root))
    try:
        process = subprocess.Popen(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return {"status": "ERROR", "exit_code": None, "duration_seconds": 0}
    try:
        code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        # Abort this verifier; the outer supervisor kills its whole group,
        # including check grandchildren, before allowing another queue transition.
        raise TimeoutError("Confined verification check timed out") from exc
    return {
        "status": "PASS" if code == 0 else "FAIL",
        "exit_code": code,
        "duration_seconds": round(time.monotonic() - started, 3),
    }


def trusted_config(task: dict) -> bool:
    from .task_queue import _git

    path = Path(task["worktree"]) / CONFIG
    try:
        return (
            not path.is_symlink()
            and path.read_bytes()
            == _git(
                Path(task["worktree"]),
                "show",
                f"{task['base_commit']}:{CONFIG}",
                strip=False,
            ).encode()
        )
    except (ValueError, OSError):
        return False


def verify_worker(worker, task_id: str, token: str) -> bool:
    task = worker.queue.show(task_id)
    record = task["worker"]
    root = Path(task["worktree"])
    if not trusted_config(task):
        worker.update(
            task_id, token, state="needs_operator", reason="verification_config_changed"
        )
        return False
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists():
        worker.update(
            task_id,
            token,
            state="awaiting_verification",
            reason="verification_sandbox_unavailable",
        )
        return False
    receipt = _receipt_path(root)
    receipt.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    worker.update(task_id, token, state="verifying")
    with tempfile.TemporaryDirectory(prefix="mq-worker-verify-") as name:
        scratch = Path(name).resolve()
        engine = Path(__file__).resolve().parents[1]
        reads = [
            "/System",
            "/usr",
            "/bin",
            "/sbin",
            "/Library/Developer",
            "/Applications/Xcode.app",
            str(Path(sys.prefix).resolve()),
            str(Path(sys.base_prefix).resolve()),
            str(engine),
            str(root),
            str(scratch),
            str(receipt.parent),
            str(Path(task["git_common_dir"])),
        ]
        literals = ["/", "/dev/null", "/dev/urandom", "/dev/random"]
        uv = shutil.which("uv")
        if uv:
            literals.append(str(Path(uv).resolve()))
        quote = json.dumps
        profile = "\n".join(
            [
                "(version 1)",
                "(deny default)",
                "(allow process*)",
                "(allow sysctl-read)",
                "(allow file-read-metadata)",
                "(allow file-read* "
                + " ".join(f"(subpath {quote(path)})" for path in reads)
                + " "
                + " ".join(f"(literal {quote(path)})" for path in literals)
                + ")",
                "(allow file-write* "
                + " ".join(
                    f"(subpath {quote(str(path))})"
                    for path in (root, scratch, receipt.parent)
                )
                + ' (literal "/dev/null"))',
            ]
        )
        # No model credentials or user configuration enter verification processes.
        paths = [
            "/Library/Developer/CommandLineTools/usr/bin",
            "/usr/bin",
            "/bin",
            "/usr/sbin",
            "/sbin",
        ]
        if uv:
            tools = scratch / "bin"
            tools.mkdir()
            (tools / "uv").symlink_to(Path(uv).resolve())
            paths.insert(0, str(tools))
        env = {
            "PATH": os.pathsep.join(paths),
            "HOME": str(scratch),
            "TMPDIR": str(scratch),
            "UV_CACHE_DIR": str(scratch / "uv"),
            "UV_OFFLINE": "1",
            "PYTHONPATH": str(engine),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        }
        code = (
            "import sys; from pathlib import Path; import mq_agent.verify_changes as v; "
            "from mq_agent.worker_verification import confined_check; v._run=confined_check; "
            'r=v.verify(Path(sys.argv[1]),base=sys.argv[2]); sys.exit(0 if r["status"]=="PASS" else 1)'
        )
        command = [
            "/usr/bin/sandbox-exec",
            "-p",
            profile,
            sys.executable,
            "-c",
            code,
            str(root),
            task["base_commit"],
        ]
        try:
            reason, exit_code, _ = execute(
                command,
                root,
                b"",
                max(0.001, record["deadline"] - time.time()),
                lambda: worker._pulse(task_id, token),
                env=env,
                launched=lambda pid: worker.update(
                    task_id, token, verification_pid=pid
                ),
            )
        except (OSError, ValueError):
            reason, exit_code = "verification_unavailable", None
        if reason or exit_code != 0:
            from .agent_worker import stopped_state

            state = (
                stopped_state(reason)
                if reason
                in (
                    "pause",
                    "revoke",
                    "cancel",
                    "task_paused",
                    "task_cancelled",
                    "timeout",
                )
                else "awaiting_verification"
            )
            try:
                verification = check_receipt(root, base=task["base_commit"])["status"]
            except (OSError, ValueError):
                verification = "UNAVAILABLE"
            worker.update(
                task_id,
                token,
                state=state,
                reason=reason or "verification_failed",
                verification_status=verification,
            )
            return False
    worker.update(task_id, token, state="awaiting_verification", reason=None)
    return True
