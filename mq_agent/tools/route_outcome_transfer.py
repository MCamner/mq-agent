"""Request and inspect the transfer of routing outcomes into mqobsidian's history.

mqobsidian owns the durable history and its write gate
(`scripts/record-routing-outcome.py --from-jsonl`). mq-agent owns the runtime
store. This module passes that store to the gate as the source and reports what
the gate says; it never writes the vault file itself.

`transfer_status` runs only the gate's check. A check that cannot run (gate
missing, store unreadable, same file, bad output) is `unavailable`, never
`in-sync`. Records only in history do not count as drift: history may legitimately
hold what a rotated runtime store no longer does.
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mq_agent.memory.inbox_pipeline import resolve_vault
from mq_agent.tools.model_routing import _outcome_path

GateRunner = Callable[[Path, list[str]], tuple[int, str, str]]

_GATE = Path("scripts/record-routing-outcome.py")
_HISTORY = Path("routing/outcomes.jsonl")
_TRANSFER_RECORD = Path("routing/transfer-status.json")
_TIMEOUT = 120


def run_write_gate(vault: Path, args: list[str]) -> tuple[int, str, str]:
    """Run mqobsidian's routing-outcome write gate. A missing gate is rc 127."""
    gate = vault / _GATE
    if not gate.is_file():
        return 127, "", f"mqobsidian write gate not found at {_GATE}"
    try:
        result = subprocess.run(
            [sys.executable, str(gate), *args], capture_output=True, text=True, timeout=_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)
    return result.returncode, result.stdout, result.stderr


def _gate(vault: Path, *, apply: bool, gate: GateRunner | None) -> tuple[int, dict | None, str]:
    runner = gate or run_write_gate  # resolved per call so the seam can be substituted
    args = ["--from-jsonl", str(_outcome_path()), "--output", str(vault / _HISTORY), "--json"]
    if apply:
        args.append("--apply")
    rc, out, err = runner(vault, args)
    if rc == 127:
        return rc, None, err.strip() or "mqobsidian write gate not found"
    try:
        report = json.loads(out)
        if not isinstance(report, dict):
            raise ValueError("not an object")
    except ValueError as exc:
        detail = err.strip().splitlines()[-1] if err.strip() else ""
        return rc, None, f"write gate did not return JSON: {exc}" + (f"; {detail}" if detail else "")
    return rc, report, ""


def transfer_outcomes(*, vault: str | Path | None = None, apply: bool = False,
                      gate: GateRunner | None = None) -> dict[str, Any]:
    """Ask mqobsidian's gate to compare (default) or transfer (`apply`) the runtime store."""
    v = resolve_vault(vault)
    rc, report, error = _gate(v, apply=apply, gate=gate)
    if report is not None and report.get("error"):
        error = str(report["error"])
    return {
        "ok": rc == 0 and report is not None and report.get("ok") is True and not error,
        "mode": "applied" if apply else "check",
        "rc": rc,
        "report": report,
        "error": error,
    }


def _last_transfer(vault: Path) -> dict[str, Any]:
    from mq_agent.tools.contract_validation import validate_contract

    path = vault / _TRANSFER_RECORD
    if not path.is_file():
        return {"state": "absent", "record": None, "error": None}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise ValueError("record must be a JSON object")
        validate_contract("routing_transfer_status.schema.json", record)
    except Exception as exc:  # noqa: BLE001 - an unreadable record is reported, not raised
        message = getattr(exc, "message", None) or str(exc)
        return {"state": "invalid", "record": None, "error": message.splitlines()[0][:300]}
    return {"state": "recorded", "record": record, "error": None}


def transfer_status(*, vault: str | Path | None = None, gate: GateRunner | None = None,
                    now: Callable[[], datetime] | None = None) -> dict[str, Any]:
    """Read-only drift between the runtime store and durable history. Never raises."""
    v = resolve_vault(vault)
    current = (now or (lambda: datetime.now(UTC)))().astimezone(UTC)
    rc, report, gate_error = _gate(v, apply=False, gate=gate)
    error: str | None = gate_error or None
    counts = report.get("counts") if report is not None else None
    if report is not None and report.get("error"):
        error = str(report["error"])
    if not isinstance(counts, dict) or error:
        state, counts = "unavailable", None
        error = error or f"write gate check failed (rc {rc})"
    elif counts["source_only"] or counts["rejected"] or counts["conflicts"]:
        state, error = "drift", None
    else:
        state, error = "in-sync", None
    return {
        "schema": "mq.route-outcome-transfer-status.v1",
        "checked_at": current.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "state": state,
        "counts": counts,
        "error": _without_paths(error, v) if error else None,
        "last_transfer": _last_transfer(v),
    }


def _without_paths(text: str, vault: Path) -> str:
    """Keep machine-specific locations out of a report that may be shown or shared."""
    for location in (str(_outcome_path()), str(vault), str(Path.home())):
        text = text.replace(location, "<local>")
    return text
