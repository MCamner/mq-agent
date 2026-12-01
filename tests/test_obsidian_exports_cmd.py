"""`mq-agent obsidian exports status`: read-only consumer readiness.

The verdict comes from the real consumer (`load_canonical_exports`); status only
reports it. It never raises and never writes, and an absent or malformed refresh
record is reported as such, never as success.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from mq_agent.main import app
from mq_agent.memory import inbox_pipeline as ip
from mq_agent.tools.contract_validation import schema_path
from tests.test_obsidian_inbox_contract import NOW, _write_bundle

_cli = CliRunner()
_STATUS_SCHEMA = json.loads(schema_path("obsidian_export_status.schema.json").read_text())


def _clock() -> datetime:
    return NOW


def _assert_contract(payload: dict) -> None:
    errors = [e.message for e in Draft202012Validator(_STATUS_SCHEMA).iter_errors(payload)]
    assert errors == [], errors


def _write_record(root: Path, **over) -> dict:
    record = {
        "schema": "export-refresh-status.v1", "source": "mqobsidian-export",
        "attempted_at": "2026-07-15T23:59:30Z", "ok": True, "problems": [],
        "bundle_generated_at": "2026-07-15T23:59:30Z",
    }
    record.update(over)
    path = root / "memory" / "local" / "export-refresh.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")
    return record


def test_fresh_bundle_is_consumer_ready(tmp_path: Path) -> None:
    _write_bundle(tmp_path, age=10)
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["consumer_ready"] is True and status["reason"] is None
    assert status["max_manifest_age_seconds"] == 60
    ages = {s["key"]: s["age_seconds"] for s in status["surfaces"]}
    assert ages == {"index": 10, "inbox": 10, "scores": 10, "evidence": 10, "promotion-policy": 10}


def test_stale_bundle_is_reported_not_raised(tmp_path: Path) -> None:
    _write_bundle(tmp_path, age=61)
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["consumer_ready"] is False
    assert "stale" in status["reason"]
    # The consumer itself still fails closed: status reports, it does not relax.
    try:
        ip.load_canonical_exports(vault=tmp_path, now=_clock)
    except ip.ExportContractError:
        pass
    else:  # pragma: no cover
        raise AssertionError("consumer accepted a stale bundle")


def test_future_dated_bundle_is_not_ready(tmp_path: Path) -> None:
    _write_bundle(tmp_path, now=NOW + timedelta(hours=1))
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["consumer_ready"] is False and "future-dated" in status["reason"]


def test_drifted_surface_is_not_ready(tmp_path: Path) -> None:
    _write_bundle(tmp_path, drift="scores")
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["consumer_ready"] is False and "drifted" in status["reason"]


def test_missing_index_is_not_ready_and_has_no_surfaces(tmp_path: Path) -> None:
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["consumer_ready"] is False
    assert status["surfaces"] == [] and status["max_manifest_age_seconds"] is None


def test_malformed_surface_is_not_ready(tmp_path: Path) -> None:
    _write_bundle(tmp_path)
    (tmp_path / "exports" / "inbox.json").write_text("{not json", encoding="utf-8")
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["consumer_ready"] is False and "inbox" in status["reason"]


def test_absent_refresh_record_is_absent_not_ok(tmp_path: Path) -> None:
    _write_bundle(tmp_path)
    status = ip.export_status(vault=tmp_path, now=_clock)
    assert status["last_refresh"] == {"state": "absent", "record": None, "error": None}


def test_recorded_refresh_is_reported(tmp_path: Path) -> None:
    _write_bundle(tmp_path)
    record = _write_record(tmp_path)
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["last_refresh"] == {"state": "recorded", "record": record, "error": None}


def test_failed_refresh_is_reported_with_its_problems(tmp_path: Path) -> None:
    _write_bundle(tmp_path, age=61)
    record = _write_record(tmp_path, ok=False, problems=["inbox-manifest.json: bad"],
                           bundle_generated_at="2026-07-15T23:58:59Z")
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["consumer_ready"] is False
    assert status["last_refresh"]["state"] == "recorded"
    assert status["last_refresh"]["record"] == record


def test_record_that_breaks_its_contract_is_invalid(tmp_path: Path) -> None:
    _write_bundle(tmp_path)
    _write_record(tmp_path, ok=True, problems=["contradiction"])
    status = ip.export_status(vault=tmp_path, now=_clock)
    _assert_contract(status)
    assert status["last_refresh"]["state"] == "invalid"
    assert status["last_refresh"]["record"] is None and status["last_refresh"]["error"]


def test_unreadable_record_is_invalid(tmp_path: Path) -> None:
    _write_bundle(tmp_path)
    path = tmp_path / "memory" / "local" / "export-refresh.json"
    path.parent.mkdir(parents=True)
    path.write_text("[]", encoding="utf-8")
    status = ip.export_status(vault=tmp_path, now=_clock)
    assert status["last_refresh"]["state"] == "invalid"


def test_status_writes_nothing(tmp_path: Path) -> None:
    _write_bundle(tmp_path, age=61)
    before = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*"))
    ip.export_status(vault=tmp_path, now=_clock)
    assert sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*")) == before


def test_cli_json_exits_zero_even_when_not_ready(tmp_path: Path, monkeypatch) -> None:
    _write_bundle(tmp_path, age=99999, now=datetime.now(timezone.utc))
    monkeypatch.setenv("MQ_OBSIDIAN_DIR", str(tmp_path))
    result = _cli.invoke(app, ["obsidian", "exports", "status", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    _assert_contract(payload)
    assert payload["consumer_ready"] is False and "stale" in payload["reason"]


def test_cli_human_output_names_the_verdict(tmp_path: Path, monkeypatch) -> None:
    _write_bundle(tmp_path, age=0, now=datetime.now(timezone.utc))
    monkeypatch.setenv("MQ_OBSIDIAN_DIR", str(tmp_path))
    result = _cli.invoke(app, ["obsidian", "exports", "status"])
    assert result.exit_code == 0, result.output
    assert "consumer ready: yes" in result.stdout
    assert "last refresh: absent" in result.stdout


# --- refresh: explicit, delegated to mqobsidian's `memory_cli export` ---------

class _FakeExportCLI:
    def __init__(self, rc: int = 0, payload: dict | None = None, stdout: str | None = None,
                 stderr: str = ""):
        self.calls: list[list[str]] = []
        self.rc, self.stderr = rc, stderr
        self.stdout = stdout if stdout is not None else json.dumps(payload or {})

    def __call__(self, vault: Path, args: list[str]):
        self.calls.append(args)
        return self.rc, self.stdout, self.stderr


_APPLIED_OK = {
    "ok": True, "mode": "applied", "problems": [],
    "record": {"schema": "export-refresh-status.v1", "source": "mqobsidian-export",
               "attempted_at": "2026-12-01T00:00:00Z", "ok": True, "problems": [],
               "bundle_generated_at": "2026-12-01T00:00:00Z"},
}


def test_refresh_checks_by_default(tmp_path: Path) -> None:
    cli = _FakeExportCLI(payload={"ok": True, "mode": "check", "problems": []})
    result = ip.refresh_exports(vault=tmp_path, cli_runner=cli)
    assert cli.calls == [["export", "--json"]]
    assert result["ok"] is True and result["mode"] == "check" and result["record"] is None


def test_refresh_applies_only_when_asked(tmp_path: Path) -> None:
    cli = _FakeExportCLI(payload=_APPLIED_OK)
    result = ip.refresh_exports(vault=tmp_path, apply=True, cli_runner=cli)
    assert cli.calls == [["export", "--json", "--apply"]]
    assert result["ok"] is True and result["record"] == _APPLIED_OK["record"]


def test_refresh_failure_carries_mqobsidians_problems(tmp_path: Path) -> None:
    payload = {"ok": False, "mode": "applied", "problems": ["inbox-manifest.json: bad"],
               "record": {**_APPLIED_OK["record"], "ok": False,
                          "problems": ["inbox-manifest.json: bad"]}}
    result = ip.refresh_exports(vault=tmp_path, apply=True,
                                cli_runner=_FakeExportCLI(rc=1, payload=payload))
    assert result["ok"] is False and result["problems"] == ["inbox-manifest.json: bad"]


def test_refresh_rejects_output_that_is_not_json(tmp_path: Path) -> None:
    result = ip.refresh_exports(vault=tmp_path, apply=True,
                                cli_runner=_FakeExportCLI(rc=0, stdout="built 5 surfaces"))
    assert result["ok"] is False and "JSON" in result["error"]


def test_refresh_never_trusts_ok_against_a_failing_exit_code(tmp_path: Path) -> None:
    cli = _FakeExportCLI(rc=1, payload=_APPLIED_OK)
    result = ip.refresh_exports(vault=tmp_path, apply=True, cli_runner=cli)
    assert result["ok"] is False


def test_refresh_reports_a_missing_mqobsidian_cli(tmp_path: Path) -> None:
    result = ip.refresh_exports(vault=tmp_path, apply=True)
    assert result["ok"] is False and result["rc"] == 127 and "not found" in result["error"]


def test_cli_refresh_without_confirm_only_checks(tmp_path: Path, monkeypatch) -> None:
    cli = _FakeExportCLI(payload={"ok": True, "mode": "check", "problems": []})
    monkeypatch.setattr("mq_agent.memory.inbox_pipeline.run_mqobsidian_cli", cli)
    result = _cli.invoke(app, ["obsidian", "exports", "refresh", "--vault", str(tmp_path), "--json"])
    assert result.exit_code == 0, result.output
    assert cli.calls == [["export", "--json"]]
    assert json.loads(result.stdout)["mode"] == "check"


def test_cli_refresh_with_confirm_applies_and_exits_one_on_failure(tmp_path: Path, monkeypatch) -> None:
    payload = {"ok": False, "mode": "applied", "problems": ["synthetic"],
               "record": {**_APPLIED_OK["record"], "ok": False, "problems": ["synthetic"]}}
    cli = _FakeExportCLI(rc=1, payload=payload)
    monkeypatch.setattr("mq_agent.memory.inbox_pipeline.run_mqobsidian_cli", cli)
    result = _cli.invoke(app, ["obsidian", "exports", "refresh", "--confirm", "--vault", str(tmp_path)])
    assert result.exit_code == 1
    assert cli.calls == [["export", "--json", "--apply"]]
    assert "synthetic" in result.stdout
