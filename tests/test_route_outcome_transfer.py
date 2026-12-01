"""`mq-agent route outcomes`: request a transfer and report drift, read-only by default.

mqobsidian's write gate does the work; mq-agent passes its own runtime store as
the source and the vault's history as the destination, and reports what came
back. A store that cannot be compared is `unavailable`, never in sync.
"""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from mq_agent.main import app
from mq_agent.tools import route_outcome_transfer as rt
from mq_agent.tools.contract_validation import schema_path

_cli = CliRunner()
_STATUS_SCHEMA = json.loads(schema_path("route_outcome_transfer_status.schema.json").read_text())


def _assert_contract(payload: dict) -> None:
    errors = [e.message for e in Draft202012Validator(_STATUS_SCHEMA).iter_errors(payload)]
    assert errors == [], errors


def _counts(**over: int) -> dict[str, int]:
    counts = {"examined": 3, "added": 0, "already_present": 3, "rejected": 0, "conflicts": 0,
              "source_only": 0, "destination_only": 0}
    counts.update(over)
    return counts


def _report(mode: str = "check", ok: bool = True, **over) -> dict:
    report = {"mode": mode, "ok": ok, "counts": _counts(), "rejected": [], "conflicts": [],
              "error": None}
    report.update(over)
    return report


class _FakeGate:
    def __init__(self, rc: int = 0, report: dict | None = None, stdout: str | None = None,
                 stderr: str = ""):
        self.calls: list[list[str]] = []
        self.rc, self.stderr = rc, stderr
        self.stdout = stdout if stdout is not None else json.dumps(report or _report())

    def __call__(self, vault: Path, args: list[str]):
        self.calls.append(args)
        return self.rc, self.stdout, self.stderr


def _record(root: Path, **over) -> dict:
    record = {"schema": "routing-transfer-status.v1", "source": "mqobsidian-routing-transfer",
              "attempted_at": "2026-12-01T15:00:00Z", "ok": True, "counts": _counts(added=1),
              "error": None}
    record.update(over)
    path = root / "routing" / "transfer-status.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")
    return record


def test_transfer_checks_by_default_with_the_runtime_store_as_source(tmp_path, monkeypatch) -> None:
    store = tmp_path / "runtime.jsonl"
    monkeypatch.setenv("MQ_AGENT_ROUTE_OUTCOMES", str(store))
    gate = _FakeGate()
    result = rt.transfer_outcomes(vault=tmp_path, gate=gate)
    assert gate.calls == [["--from-jsonl", str(store),
                           "--output", str(tmp_path / "routing" / "outcomes.jsonl"), "--json"]]
    assert result["ok"] is True and result["mode"] == "check"


def test_transfer_applies_only_when_asked(tmp_path) -> None:
    gate = _FakeGate(report=_report(mode="applied", counts=_counts(added=1)))
    result = rt.transfer_outcomes(vault=tmp_path, apply=True, gate=gate)
    assert gate.calls[0][-1] == "--apply"
    assert result["ok"] is True and result["report"]["counts"]["added"] == 1


def test_transfer_with_rejections_is_not_ok(tmp_path) -> None:
    report = _report(mode="applied", ok=False, counts=_counts(rejected=1),
                     rejected=[{"line": 2, "run_id": None, "reason": "not JSON"}])
    result = rt.transfer_outcomes(vault=tmp_path, apply=True, gate=_FakeGate(rc=1, report=report))
    assert result["ok"] is False and result["report"]["rejected"][0]["line"] == 2


def test_transfer_never_trusts_ok_against_a_failing_exit_code(tmp_path) -> None:
    result = rt.transfer_outcomes(vault=tmp_path, apply=True, gate=_FakeGate(rc=1, report=_report()))
    assert result["ok"] is False


def test_transfer_reports_output_that_is_not_json(tmp_path) -> None:
    result = rt.transfer_outcomes(vault=tmp_path, gate=_FakeGate(stdout="Traceback"))
    assert result["ok"] is False and "JSON" in result["error"]


def test_transfer_reports_a_missing_write_gate(tmp_path) -> None:
    result = rt.transfer_outcomes(vault=tmp_path)
    assert result["ok"] is False and result["rc"] == 127 and "not found" in result["error"]


def test_status_in_sync(tmp_path) -> None:
    record = _record(tmp_path)
    status = rt.transfer_status(vault=tmp_path, gate=_FakeGate())
    _assert_contract(status)
    assert status["state"] == "in-sync"
    assert status["counts"]["source_only"] == 0
    assert status["last_transfer"] == {"state": "recorded", "record": record, "error": None}


def test_status_drift_when_records_wait_for_transfer(tmp_path) -> None:
    gate = _FakeGate(report=_report(counts=_counts(source_only=1)))
    status = rt.transfer_status(vault=tmp_path, gate=gate)
    _assert_contract(status)
    assert status["state"] == "drift" and status["counts"]["source_only"] == 1


def test_status_drift_when_records_would_be_rejected_or_conflict(tmp_path) -> None:
    for counts in (_counts(rejected=1), _counts(conflicts=1)):
        gate = _FakeGate(rc=1, report=_report(ok=False, counts=counts))
        status = rt.transfer_status(vault=tmp_path, gate=gate)
        _assert_contract(status)
        assert status["state"] == "drift"


def test_destination_only_records_do_not_count_as_drift(tmp_path) -> None:
    gate = _FakeGate(report=_report(counts=_counts(destination_only=4)))
    status = rt.transfer_status(vault=tmp_path, gate=gate)
    assert status["state"] == "in-sync" and status["counts"]["destination_only"] == 4


def test_status_is_unavailable_when_the_check_cannot_run(tmp_path) -> None:
    aborted = _report(ok=False, counts=None, error="source store not found: runtime.jsonl")
    for gate in (_FakeGate(rc=2, report=aborted), _FakeGate(stdout="boom"), None):
        status = rt.transfer_status(vault=tmp_path, gate=gate)
        _assert_contract(status)
        assert status["state"] == "unavailable", gate
        assert status["counts"] is None and status["error"]


def test_status_runs_only_the_check(tmp_path) -> None:
    gate = _FakeGate()
    rt.transfer_status(vault=tmp_path, gate=gate)
    assert all("--apply" not in call for call in gate.calls)


def test_absent_and_invalid_transfer_records(tmp_path) -> None:
    status = rt.transfer_status(vault=tmp_path, gate=_FakeGate())
    assert status["last_transfer"] == {"state": "absent", "record": None, "error": None}
    _record(tmp_path, ok=True, counts=_counts(rejected=1))  # breaks its own contract
    status = rt.transfer_status(vault=tmp_path, gate=_FakeGate())
    _assert_contract(status)
    assert status["last_transfer"]["state"] == "invalid" and status["last_transfer"]["error"]


def test_status_never_carries_paths(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MQ_AGENT_ROUTE_OUTCOMES", str(tmp_path / "runtime.jsonl"))
    status = rt.transfer_status(vault=tmp_path, gate=_FakeGate())
    assert str(tmp_path) not in json.dumps(status)


def test_cli_status_json_exits_zero_when_unavailable(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MQ_OBSIDIAN_DIR", str(tmp_path))
    result = _cli.invoke(app, ["route", "outcomes", "status", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    _assert_contract(payload)
    assert payload["state"] == "unavailable"


def test_cli_transfer_without_confirm_only_checks(tmp_path, monkeypatch) -> None:
    gate = _FakeGate()
    monkeypatch.setattr(rt, "run_write_gate", gate)
    result = _cli.invoke(app, ["route", "outcomes", "transfer", "--vault", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert all("--apply" not in call for call in gate.calls)
    assert "check only" in result.stdout


def test_cli_transfer_with_confirm_applies_and_exits_one_on_rejection(tmp_path, monkeypatch) -> None:
    report = _report(mode="applied", ok=False, counts=_counts(rejected=1),
                     rejected=[{"line": 7, "run_id": "r-7", "reason": "REASON-SENTINEL"}])
    gate = _FakeGate(rc=1, report=report)
    monkeypatch.setattr(rt, "run_write_gate", gate)
    result = _cli.invoke(app, ["route", "outcomes", "transfer", "--confirm", "--vault", str(tmp_path)])
    assert result.exit_code == 1
    assert gate.calls[0][-1] == "--apply"
    assert "REASON-SENTINEL" in result.stdout
