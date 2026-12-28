"""Measure CodeGraph discovery against a broad read, as `codegraph-measurement.v1`.

mqobsidian owns the record format; mq-agent owns the execution. Every number in
`measured` is counted here. CodeGraph's exit status is not used as evidence: it
exits 0 for a miss and for a missing index, and answers an unknown name with the
closest symbol it has. A hit therefore needs the exact symbol name in one of the
baseline files.
"""
from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from mq_agent.tools.contract_validation import schema_path

SCHEMA_ID = "codegraph-measurement.v1"
SCHEMA_FILE = "codegraph_measurement.schema.json"
CODEGRAPH_TIMEOUT_SECONDS = 60
VERIFY_TIMEOUT_SECONDS = 900
SHELL_SUFFIXES = {".sh", ".bash", ".zsh"}

_DEFINITION = re.compile(r"^\*\*(?P<name>[^*\n]+)\*\* \([^)\n]*\)\n+\*\*Location:\*\* (?P<file>.+):\d+$", re.M)
_PRIVATE_PATH = re.compile(r"(?:^|[\s'\"=(])(?:/|~/|[A-Za-z]:\\)\S|/Users/|\\Users\\|\$HOME")


class MeasurementError(ValueError):
    """The measurement cannot be made or the record is not valid."""


def _private_paths(value: Any, where: str = "") -> list[str]:
    if isinstance(value, str):
        return [f"{where}: contains an absolute or private path"] if _PRIVATE_PATH.search(value) else []
    if isinstance(value, dict):
        return [hit for key, item in value.items() for hit in _private_paths(item, f"{where}.{key}".lstrip("."))]
    if isinstance(value, list):
        return [hit for index, item in enumerate(value) for hit in _private_paths(item, f"{where}[{index}]")]
    return []


def record_problems(payload: Any) -> list[str]:
    """Every reason the payload is not a publishable measurement record."""
    schema = json.loads(schema_path(SCHEMA_FILE).read_text(encoding="utf-8"))
    problems = [f"{error.json_path}: {error.message}" for error in Draft202012Validator(schema).iter_errors(payload)]
    if problems:
        return problems
    # Rules the canonical schema describes in prose but cannot express.
    if not payload["measurements"]:
        problems.append("measurements: must not be empty")
    for index, item in enumerate(payload["measurements"]):
        if item["correctness_claimed"] and item["verification"]["result"] != "pass":
            problems.append(f"measurements[{index}]: correctness_claimed requires verification.result == pass")
    return problems + _private_paths(payload)


def _codegraph(root: Path, *args: str) -> str:
    executable = shutil.which("codegraph")
    if executable is None:
        raise MeasurementError("CodeGraph CLI is not installed or not on PATH")
    try:
        done = subprocess.run(
            [executable, *args], cwd=root, capture_output=True, text=True,
            timeout=CODEGRAPH_TIMEOUT_SECONDS, check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise MeasurementError(f"codegraph {args[0]} did not complete: {exc}") from exc
    if done.returncode != 0:
        detail = (done.stderr.strip() or done.stdout.strip())[:240]
        raise MeasurementError(f"codegraph {args[0]} failed with exit {done.returncode}: {detail}")
    return done.stdout


def _require_current_index(root: Path) -> None:
    try:
        status = json.loads(_codegraph(root, "status", "--json"))
    except json.JSONDecodeError as exc:
        raise MeasurementError("codegraph status did not return JSON") from exc
    if not isinstance(status, dict) or not status.get("initialized"):
        raise MeasurementError(f"no CodeGraph index in {root}")
    if status.get("worktreeMismatch"):
        raise MeasurementError("the CodeGraph index belongs to another worktree")
    pending = status.get("pendingChanges")
    if not isinstance(pending, dict) or any(pending.values()):
        raise MeasurementError("the CodeGraph index is stale; run `codegraph sync` first")


def _repo_name(root: Path) -> str:
    """The repository's own directory name, also when root is a linked worktree."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True, check=False,
        )
    except OSError:
        return root.name
    common = Path(done.stdout.strip())
    return common.parent.name if done.returncode == 0 and common.name == ".git" else root.name


def _baseline(root: Path, files: list[str]) -> tuple[list[str], int]:
    """Baseline files as repo-relative paths, and their total line count."""
    names: list[str] = []
    lines = 0
    for name in files:
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise MeasurementError(f"baseline is not a file in the repository: {name}")
        relative = path.relative_to(root).as_posix()
        if relative in names:
            continue
        names.append(relative)
        lines += len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    if not lines:
        raise MeasurementError("the baseline files are empty")
    return names, lines


def _task_type(names: list[str]) -> str:
    suffixes = {Path(name).suffix for name in names}
    if suffixes <= {".py"}:
        return "python"
    if suffixes <= SHELL_SUFFIXES:
        return "unsupported-shell"
    raise MeasurementError(f"{SCHEMA_ID} has no task type for this baseline: {', '.join(names)}")


def _verify(root: Path, command: str) -> str:
    try:
        done = subprocess.run(
            shlex.split(command), cwd=root, capture_output=True, text=True,
            timeout=VERIFY_TIMEOUT_SECONDS, check=False,
        )
    except (subprocess.TimeoutExpired, OSError, ValueError, IndexError) as exc:
        raise MeasurementError(f"the verification command did not complete: {exc}") from exc
    return "pass" if done.returncode == 0 else "fail"


def measure(
    task: str, *, repo: Path, symbol: str, baseline: list[str], verify_command: str | None = None,
) -> dict[str, Any]:
    """Run one lookup and count it against reading the baseline files in full."""
    root = repo.expanduser().resolve()
    if not root.is_dir():
        raise MeasurementError(f"repository not found: {repo}")
    if not symbol.strip() or symbol.startswith("-"):
        raise MeasurementError(f"not a symbol name: {symbol!r}")
    # Before anything runs: a record that cannot be published is not worth making.
    leaks = _private_paths({"task": task, "symbol": symbol, "verify_command": verify_command})
    if leaks:
        raise MeasurementError("; ".join(leaks))
    names, baseline_lines = _baseline(root, baseline)
    task_type = _task_type(names)
    _require_current_index(root)

    output = _codegraph(root, "node", symbol)
    wanted = re.split(r"::|[./]", symbol)[-1]
    hit = any(m["name"] == wanted and m["file"] in names for m in _DEFINITION.finditer(output))
    codegraph_lines = len(output.splitlines()) if hit else 0
    result = _verify(root, verify_command) if verify_command else "not-run"

    name = _repo_name(root)
    payload = {
        "schema": SCHEMA_ID,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "measurements": [{
            "task": task,
            "task_type": task_type,
            "repos": [name],
            "queries": [f"codegraph node {shlex.quote(symbol)} -p {name}"],
            "returned_symbols": [symbol] if hit else [],
            "measured": {
                "codegraph_lines": codegraph_lines,
                "baseline_lines": baseline_lines,
                "source_reads": 0 if hit else len(names),
            },
            "baseline": {"description": f"Read in full: {', '.join(names)}"},
            "inferred": {
                "reduction_pct": round(100 * (1 - codegraph_lines / baseline_lines), 1) if hit else None,
                "note": "Computed from first-read line counts; not a token or runtime measurement."
                if hit else "Not applicable: CodeGraph did not return the symbol.",
            },
            "verification": {"command": verify_command or "n/a", "result": result},
            "fallback": {
                "used": not hit,
                "reason": "" if hit else "CodeGraph did not return this symbol from a baseline file; "
                "the baseline files must be read.",
            },
            "correctness_claimed": hit and result == "pass",
        }],
    }
    problems = record_problems(payload)
    if problems:
        raise MeasurementError("; ".join(problems))
    return payload
