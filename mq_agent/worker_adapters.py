"""Constrained non-interactive CLI profiles; no shell strings or bypass modes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

from .task_queue import TaskQueueError


def executable_hash(path: str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def engine_hash() -> str:
    """Bind grants to the implementation that interprets their permissions."""
    root = Path(__file__).parent
    files = (
        "agent_worker.py",
        "worker_adapters.py",
        "worker_process.py",
        "worker_verification.py",
        "task_queue.py",
        "verify_changes.py",
    )
    return hashlib.sha256(
        "".join(executable_hash(str(root / name)) for name in files).encode()
    ).hexdigest()


def prepare_adapter(agent: str, model: str, max_cost_usd: float | None) -> dict:
    if agent not in ("codex", "claude"):
        raise TaskQueueError("Choose codex or claude")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", model):
        raise TaskQueueError("Explicit valid model required")
    if agent == "claude":
        if (
            isinstance(max_cost_usd, bool)
            or not isinstance(max_cost_usd, (int, float))
            or not 0 < max_cost_usd <= 100
        ):
            raise TaskQueueError(
                "Claude requires an explicit --max-cost-usd in (0,100]"
            )
    elif max_cost_usd is not None:
        raise TaskQueueError(
            "Codex CLI has no enforced dollar cap; use a time budget instead"
        )
    found = shutil.which(agent)
    if found is None:
        raise TaskQueueError(f"{agent} CLI is unavailable")
    binary = str(Path(found).resolve())
    probe = [binary, "exec", "--help"] if agent == "codex" else [binary, "--help"]
    try:
        result = subprocess.run(probe, capture_output=True, timeout=10, text=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise TaskQueueError("Agent CLI capability check unavailable") from exc
    required = (
        (
            "--json",
            "--ignore-user-config",
            "--ignore-rules",
            "--ephemeral",
            "--sandbox",
            "--disable",
        )
        if agent == "codex"
        else (
            "--safe-mode",
            "--restricted",
            "--tools",
            "--permission-prompts",
            "--max-budget-usd",
            "--output-format",
            "--no-session-persistence",
            "--strict-mcp-config",
            "--mcp-config",
            "--permission-mode",
            "--allowedTools",
        )
    )
    if result.returncode or not all(flag in result.stdout for flag in required):
        raise TaskQueueError(
            "Agent CLI lacks the required restricted profile; update it first"
        )
    return {
        "agent": agent,
        "model": model,
        "executable": binary,
        "executable_sha256": executable_hash(binary),
        "engine_sha256": engine_hash(),
        "permission_profile": "codex-workspace-write-v1"
        if agent == "codex"
        else "claude-file-tools-v1",
        "max_cost_usd": max_cost_usd,
    }


def command(profile: dict, worktree: Path) -> list[str]:
    binary, model = profile["executable"], profile["model"]
    if profile["agent"] == "codex":
        # Project configuration may start external MCP processes outside the native sandbox.
        if (worktree / ".codex/config.toml").exists():
            raise TaskQueueError(
                "Codex project configuration requires operator review; worker refuses it"
            )
        args = [
            binary,
            "--ask-for-approval",
            "never",
            "exec",
            "--ignore-user-config",
            "--ignore-rules",
            "--ephemeral",
            "--sandbox",
            "workspace-write",
            "--json",
            "-m",
            model,
            "-C",
            str(worktree),
        ]
        for feature in (
            "apps",
            "browser_use",
            "computer_use",
            "multi_agent",
            "plugins",
        ):
            args += ["--disable", feature]
        return [*args, "-"]
    tools = "Read,Edit,Write,Glob,Grep"
    return [
        binary,
        "--print",
        "--safe-mode",
        "--restricted",
        "--no-session-persistence",
        "--strict-mcp-config",
        "--mcp-config",
        '{"mcpServers":{}}',
        "--tools",
        tools,
        "--allowedTools",
        tools,
        "--permission-mode",
        "acceptEdits",
        "--permission-prompts",
        "none",
        "--model",
        model,
        "--max-budget-usd",
        str(profile["max_cost_usd"]),
        "--output-format",
        "json",
    ]


def completed(agent: str, output: bytes) -> bool:
    """Exit 0 alone is insufficient. Never retain model text or provider errors."""
    try:
        if agent == "claude":
            value = json.loads(output)
            return (
                isinstance(value, dict)
                and value.get("type") == "result"
                and value.get("subtype") == "success"
                and value.get("is_error") is False
                and not value.get("permission_denials")
            )
        events = [json.loads(line) for line in output.splitlines() if line.strip()]
        return (
            bool(events)
            and all(isinstance(item, dict) for item in events)
            and events[-1].get("type") == "turn.completed"
            and not any(item.get("type") in ("error", "turn.failed") for item in events)
        )
    except (ValueError, UnicodeError):
        return False


def failure_reason(agent: str, output: bytes) -> str:
    """Map a known CLI error code to a literal reason; never retain provider text."""
    if agent != "codex":
        return "agent_failed"
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(event, dict) or event.get("type") not in (
            "error",
            "turn.failed",
        ):
            continue
        payload: object = event
        # Codex nests an API JSON string inside error.message on turn.failed.
        for _ in range(6):
            if isinstance(payload, dict):
                if (
                    payload.get("code") == "model_not_found"
                    or payload.get("subreason") == "model_not_in_accessible_catalog"
                ):
                    return "model_unavailable"
                payload = payload.get("error", payload.get("message"))
            elif isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except ValueError:
                    break
            else:
                break
    return "agent_failed"
