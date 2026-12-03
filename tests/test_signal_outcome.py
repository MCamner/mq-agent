"""Signal must distinguish static checklist scores from completed AI analysis."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
import json

import pytest
from typer.testing import CliRunner

from mq_agent.agents import signal_agent
from mq_agent.core.state import PlanStep
from mq_agent.main import app


STATIC = {
    "available": True, "name": "demo", "project_type": "Python project",
    "readme_score": {"score": 100, "max_score": 100, "missing": [], "present": []},
    "publish_checklist": {"score": 16, "total": 16, "status": "pass", "next_action": "Static checklist passed"},
    "focus_areas": ["Foundation looks healthy"],
}


def plan(invalid=False):
    return [
        PlanStep(index=0, description="Scan", tool="repo_scan", args={"path": "."}),
        PlanStep(index=1, description="Analyse", tool="repo_analyze", args={} if invalid else {"path": "."},
                 for_each={"step": 0, "as": "path"} if invalid else None),
    ]


def agent(monkeypatch, plans):
    monkeypatch.setattr(signal_agent, "repo_signal_json", lambda path: deepcopy(STATIC))
    planner = Mock(model="fixture")
    planner.create_plan.side_effect = plans
    verifier = Mock()
    verifier.verify_plan.return_value = {"all_passed": True, "results": [], "failures": []}
    monkeypatch.setattr(signal_agent, "Planner", lambda client: planner)
    monkeypatch.setattr(signal_agent, "Verifier", lambda client: verifier)
    scan = Mock(return_value="Repo: demo")
    analyse = Mock(return_value="Analysis report")
    # Match the real scalar signatures so preflight can inspect the contracts.
    def repo_scan(path="."):
        return scan(path)
    def repo_analyze(path="."):
        return analyse(path)
    monkeypatch.setattr(signal_agent, "TOOL_REGISTRY", {"repo_scan": repo_scan, "repo_analyze": repo_analyze})
    return signal_agent.SignalAgent(Mock()), planner, verifier, scan, analyse


def test_invalid_dependency_is_replanned_before_any_tool_runs(monkeypatch):
    a, planner, _, scan, analyse = agent(monkeypatch, [plan(True), plan()])
    result = a.run(".")
    assert planner.create_plan.call_count == 2
    assert "plan_errors" in planner.create_plan.call_args.args[0].context
    assert scan.call_count == analyse.call_count == 1
    assert result["analysis"]["status"] == "passed"


def test_repeated_invalid_plan_fails_without_executing_tools(monkeypatch):
    a, planner, _, scan, analyse = agent(monkeypatch, [plan(True), plan(True)])
    result = a.run(".")
    assert planner.create_plan.call_count == 2
    scan.assert_not_called()
    analyse.assert_not_called()
    assert result["scores"]["overall"] == 100
    assert result["analysis"]["status"] == "failed"
    assert not result["verification"]["all_passed"]
    assert "for_each" in str(result["analysis"])


def test_verification_failure_overrides_successful_execution(monkeypatch):
    a, _, verifier, _, _ = agent(monkeypatch, [plan()])
    verifier.verify_plan.return_value = {"all_passed": False, "results": [], "failures": [{"step": "Analyse", "passed": False, "note": "Unsupported conclusion"}]}
    assert a.run(".")["analysis"]["status"] == "failed"


def test_dry_run_does_not_verify_simulated_results(monkeypatch):
    a, _, verifier, scan, analyse = agent(monkeypatch, [plan()])
    result = a.run(".", dry_run=True)
    scan.assert_not_called()
    analyse.assert_not_called()
    verifier.verify_plan.assert_not_called()
    assert result["analysis"]["status"] == "dry-run"


def payload():
    return {
        "available": True, "repo": "demo", "project_type": "Python project",
        "scores": {"overall": 100, "readme": 100, "readme_max": 100, "publish": 16, "publish_total": 16},
        "readme": {"missing": []}, "publish": {"status": "pass", "next_action": "Static checklist passed"},
        "focus_areas": ["Foundation looks healthy"],
        "steps": [{"description": "Analyse", "tool": "repo_analyze", "status": "failed", "result": None, "error": "unresolved-dependency"}],
        "verification": {"all_passed": False, "results": [], "failures": [{"step": "Analyse", "passed": False, "note": "unresolved-dependency"}]},
        "analysis": {"status": "failed", "plan_errors": []},
    }


def cli_setup(monkeypatch, tmp_path, result):
    from mq_agent import main
    monkeypatch.setattr("mq_agent.tools.signal_tools.signal_available", lambda: True)
    monkeypatch.setattr(main, "_client", lambda: Mock())
    monkeypatch.setattr(main, "_require_recordable_runtime", lambda: None)
    monkeypatch.setattr(signal_agent, "SignalAgent", lambda client: SimpleNamespace(planner=SimpleNamespace(model="fixture"), run=lambda *a, **k: result))
    store = tmp_path / "outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(store))
    return store


@pytest.mark.parametrize("json_out", [False, True])
def test_failed_analysis_has_nonzero_exit_and_fail_telemetry(monkeypatch, tmp_path, json_out):
    store = cli_setup(monkeypatch, tmp_path, payload())
    result = CliRunner().invoke(app, ["signal", "."] + (["--json"] if json_out else []))
    assert result.exit_code == 1, result.output
    if json_out:
        assert json.loads(result.output)["analysis"]["status"] == "failed"
    else:
        assert "AI analysis failed" in result.output
        assert "Repo looks healthy" not in result.output
        assert "Static" in result.output
    record = json.loads(store.read_text().splitlines()[-1])
    assert record["result"] == "FAIL"


def test_brain_payload_includes_ai_failure_even_when_static_score_is_perfect(monkeypatch, tmp_path):
    from mq_agent import main
    from mq_agent.core import receiver_launch
    cli_setup(monkeypatch, tmp_path, payload())
    monkeypatch.setattr(receiver_launch, "ensure_receiver", lambda: SimpleNamespace(usable=True))
    monkeypatch.setattr(main, "_mq_mcp_receiver_observation", lambda receiver: None)
    brain = Mock()
    monkeypatch.setattr(main, "_brain_record_review", brain)
    result = CliRunner().invoke(app, ["signal", ".", "--brain"])
    assert result.exit_code == 1, result.output
    evidence = brain.call_args.args[2]
    assert evidence["analysis"]["status"] == "failed"
    assert evidence["verification"]["all_passed"] is False
    assert any(f["severity"] == "error" and "unresolved-dependency" in f["message"] for f in evidence["findings"])


def test_successful_analysis_still_succeeds(monkeypatch, tmp_path):
    data = payload()
    data["steps"][0].update(status="success", error=None)
    data["analysis"]["status"] = "passed"
    data["verification"].update(all_passed=True, failures=[])
    cli_setup(monkeypatch, tmp_path, data)
    result = CliRunner().invoke(app, ["signal", "."])
    assert result.exit_code == 0, result.output
    assert "AI analysis passed" in result.output


def test_empty_plan_is_not_a_successful_analysis(monkeypatch):
    a, _, verifier, scan, analyse = agent(monkeypatch, [[], []])
    result = a.run(".")
    assert result["analysis"]["status"] == "failed"
    assert "no steps" in str(result["analysis"])
    scan.assert_not_called()
    analyse.assert_not_called()
    verifier.verify_plan.assert_not_called()


def test_verifier_cannot_turn_a_skipped_step_into_completed_analysis(monkeypatch):
    a, _, _, _, _ = agent(monkeypatch, [[PlanStep(index=0, description="Read", tool="read_file", args={"path": "x"})]])
    # The safety gate refuses this call; a permissive verifier is insufficient.
    monkeypatch.setitem(signal_agent.TOOL_REGISTRY, "read_file", lambda path: "data")
    monkeypatch.setattr(signal_agent.SafetyGate, "check", lambda self, step: (False, "blocked"))
    assert a.run(".")["analysis"]["status"] == "failed"


def test_cli_dry_run_writes_no_execution_record(monkeypatch, tmp_path):
    data = payload()
    data["steps"][0].update(status="success", error=None)
    data["analysis"]["status"] = "dry-run"
    store = cli_setup(monkeypatch, tmp_path, data)
    result = CliRunner().invoke(app, ["signal", ".", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "not executed" in result.output
    assert not store.exists()
