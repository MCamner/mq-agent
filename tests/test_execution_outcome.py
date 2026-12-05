from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from typer.testing import CliRunner

from mq_agent.core.swarm import AgentManifest, SwarmConfig, SwarmRunner
from mq_agent.main import app
from mq_agent.tools import execution_outcome

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_NAME = "execution_outcome.schema.json"


def _schema() -> dict:
    return json.loads((ROOT / "schemas" / SCHEMA_NAME).read_text(encoding="utf-8"))


def _outcome(**overrides) -> dict:
    outcome = execution_outcome.build_execution_outcome(
        runtime="swarm",
        task_class="audit",
        result="PASS",
        exit_status="ok",
        latency_ms=1200,
        route={"selected": "swarm", "policy": "static", "confidence": None},
        context={"sources": ["repo-card", "codegraph"], "size": 18200},
        agents=[{"name": "audit", "status": "ok", "latency_ms": 1100}],
    )
    outcome.update(overrides)
    return outcome


def _config(agent_name: str = "audit") -> SwarmConfig:
    return SwarmConfig(
        name="audit",
        description="test swarm",
        manifests=[
            AgentManifest(
                name=agent_name,
                purpose="test",
                safety_class="read-only",
                allowed_tools=[],
            )
        ],
    )


def _records(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def test_outcome_history_reader_validates_rotations_and_fingerprints(tmp_path) -> None:
    base = tmp_path / "execution-outcomes.jsonl"
    old = _outcome(run_id="run-old")
    current = _outcome(run_id="run-current")
    Path(f"{base}.1").write_text(json.dumps(old) + "\n", encoding="utf-8")
    base.write_text(json.dumps(current) + "\n{not-json}\n", encoding="utf-8")

    records, issues = execution_outcome.read_execution_outcomes(base)

    assert [record["run_id"] for record in records] == ["run-old", "run-current"]
    assert len(issues) == 1
    assert "execution-outcomes.jsonl:2" in issues[0]
    fingerprint = execution_outcome.execution_outcome_fingerprint(records[0])
    assert fingerprint.startswith("sha256:")
    assert len(fingerprint) == 71


# --- Phase 0: the contract -------------------------------------------------


def test_schema_is_a_valid_draft_2020_12_schema() -> None:
    Draft202012Validator.check_schema(_schema())


def test_built_outcome_is_schema_valid_and_carries_a_run_id() -> None:
    outcome = _outcome()

    Draft202012Validator(_schema()).validate(outcome)
    assert outcome["schema"] == "mq.execution-outcome.v1"
    assert outcome["run_id"]
    assert outcome["route"]["selected"] == "swarm"


def test_complete_quality_evidence_requires_measured_complete_pass() -> None:
    historical = _outcome()
    complete = execution_outcome.build_execution_outcome(
        runtime="agent",
        task_class="repo-review",
        result="PASS",
        exit_status="ok",
        latency_ms=1,
        completeness={"status": "complete", "steps": [{"step": 1, "status": "complete"}]},
    )
    failed = execution_outcome.build_execution_outcome(
        runtime="agent",
        task_class="repo-review",
        result="FAIL",
        exit_status="error",
        latency_ms=1,
        completeness={"status": "complete", "steps": [{"step": 1, "status": "complete"}]},
    )

    assert execution_outcome.execution_is_complete(historical) is False
    assert execution_outcome.execution_is_complete_success(historical) is False
    assert execution_outcome.execution_is_complete(complete) is True
    assert execution_outcome.execution_is_complete_success(complete) is True
    assert execution_outcome.execution_is_complete(failed) is True
    assert execution_outcome.execution_is_complete_success(failed) is False


def test_partial_execution_cannot_be_built_as_pass() -> None:
    with pytest.raises(ValidationError):
        execution_outcome.build_execution_outcome(
            runtime="agent",
            task_class="repo-review",
            result="PASS",
            exit_status="ok",
            latency_ms=1,
            completeness={
                "status": "partial",
                "steps": [{"step": 1, "status": "unmeasured"}],
            },
        )


def test_execution_completeness_projects_full_fan_out_as_complete() -> None:
    completeness = execution_outcome.execution_completeness_from_steps(
        [
            {
                "status": "success",
                "source_item_count": 3,
                "executed_call_count": 3,
                "fan_out_complete": True,
            },
            {
                "status": "success",
                "source_item_count": None,
                "executed_call_count": None,
                "fan_out_complete": None,
            },
        ]
    )

    assert completeness == {
        "status": "complete",
        "steps": [
            {
                "step": 1,
                "status": "complete",
                "source_item_count": 3,
                "executed_call_count": 3,
            },
            {"step": 2, "status": "complete"},
        ],
    }


def test_execution_completeness_projects_capped_fan_out_as_partial() -> None:
    completeness = execution_outcome.execution_completeness_from_steps(
        [
            {
                "status": "success",
                "source_item_count": 133,
                "executed_call_count": 25,
                "fan_out_complete": False,
            }
        ]
    )

    assert completeness == {
        "status": "partial",
        "steps": [
            {
                "step": 1,
                "status": "partial",
                "source_item_count": 133,
                "executed_call_count": 25,
            }
        ],
    }


def test_execution_completeness_empty_plan_is_partial() -> None:
    assert execution_outcome.execution_completeness_from_steps([]) == {
        "status": "partial",
        "steps": [],
    }


# `route` is deprecated as routing truth (ADR-010 D6) but not removed: records
# written before that decision still carry it and must stay valid. Deprecating a
# field and invalidating the data already stored under it are different things.
def test_a_historical_record_carrying_route_still_validates() -> None:
    outcome = _outcome()

    Draft202012Validator(_schema()).validate(outcome)
    assert set(outcome["route"]) == {"selected", "policy", "confidence"}


def test_route_is_marked_deprecated_in_the_contract() -> None:
    assert _schema()["properties"]["route"].get("deprecated") is True


# Counters the runtime does not measure are absent, never zero: a zero would be
# read as "no retries happened" instead of "nobody counted".
def test_unmeasured_counters_are_absent_rather_than_zero() -> None:
    outcome = _outcome()

    assert "retries" not in outcome
    assert "tool_calls" not in outcome
    assert "tokens" not in outcome
    assert "cost" not in outcome


def test_measured_counters_are_kept() -> None:
    outcome = execution_outcome.build_execution_outcome(
        runtime="swarm",
        task_class="ci",
        result="FAIL",
        exit_status="error",
        latency_ms=10,
        retries=2,
        tool_calls=7,
    )

    assert outcome["retries"] == 2
    assert outcome["tool_calls"] == 7


def test_an_unknown_task_class_is_recorded_as_unclassified() -> None:
    outcome = execution_outcome.build_execution_outcome(
        runtime="swarm",
        task_class="something-an-operator-invented",
        result="PASS",
        exit_status="ok",
        latency_ms=5,
    )

    assert outcome["task_class"] == "unclassified"
    Draft202012Validator(_schema()).validate(outcome)


def test_a_record_that_breaks_the_contract_is_rejected(tmp_path) -> None:
    with pytest.raises(ValidationError):
        execution_outcome.record_execution_outcome(
            {"schema": "mq.execution-outcome.v1"}, tmp_path / "out.jsonl"
        )


def test_the_route_contract_is_not_accepted_as_an_execution_record() -> None:
    route_record = json.loads(
        (ROOT / "schemas" / "model_route_outcome.schema.json").read_text(encoding="utf-8")
    )
    assert route_record["properties"]["schema"]["const"] == "mq.model-route-outcome.v1"

    validator = Draft202012Validator(_schema())
    assert not validator.is_valid({"schema": "mq.model-route-outcome.v1"})


def test_record_appends_one_line_per_outcome(tmp_path) -> None:
    destination = tmp_path / "execution-outcomes.jsonl"

    execution_outcome.record_execution_outcome(_outcome(), destination)
    execution_outcome.record_execution_outcome(_outcome(), destination)

    assert len(_records(destination)) == 2


def test_record_rotates_before_the_store_exceeds_the_configured_bound(
    tmp_path, monkeypatch
) -> None:
    destination = tmp_path / "execution-outcomes.jsonl"
    first = _outcome()
    line_size = len((json.dumps(first, ensure_ascii=False) + "\n").encode("utf-8"))
    monkeypatch.setenv("MQ_AGENT_OUTCOME_MAX_BYTES", str(line_size + 10))

    execution_outcome.record_execution_outcome(first, destination)
    execution_outcome.record_execution_outcome(_outcome(), destination)

    assert len(_records(destination)) == 1
    assert len(_records(destination.with_suffix(".jsonl.1"))) == 1


def test_contract_has_no_prompt_or_arbitrary_event_detail_field(tmp_path) -> None:
    with pytest.raises(ValidationError):
        execution_outcome.record_execution_outcome(
            _outcome(events=[{"kind": "budget", "detail": "raw prompt content"}]),
            tmp_path / "out.jsonl",
        )


# --- Phase 1: one emit point ----------------------------------------------


def test_a_real_swarm_run_appends_exactly_one_record(tmp_path, monkeypatch) -> None:
    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))
    runner = SwarmRunner(client=None)
    monkeypatch.setattr(SwarmRunner, "_run_agent", lambda *a, **k: {"ok": True})

    result = runner.run(_config(), path=".")

    records = _records(destination)
    assert result.passed is True
    assert len(records) == 1
    assert records[0]["runtime"] == "swarm"
    assert records[0]["task_class"] == "audit"
    assert records[0]["result"] == "PASS"
    assert records[0]["latency_ms"] >= 0
    assert [a["name"] for a in records[0]["agents"]] == ["audit"]


def test_a_failing_swarm_run_still_records_and_classifies_the_failure(
    tmp_path, monkeypatch
) -> None:
    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))
    runner = SwarmRunner(client=None)

    # An unknown agent name makes _run_agent raise, which the swarm catches.
    result = runner.run(_config(agent_name="not-a-real-agent"), path=".")

    records = _records(destination)
    assert result.passed is False
    assert len(records) == 1
    assert records[0]["result"] == "FAIL"
    assert records[0]["exit_status"] == "error"
    assert records[0]["agents"][0]["status"] == "error"


def test_a_dry_run_records_nothing(tmp_path, monkeypatch) -> None:
    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))

    SwarmRunner(client=None).run(_config(), path=".", dry_run=True)

    assert _records(destination) == []


def test_telemetry_can_be_turned_off(tmp_path, monkeypatch) -> None:
    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))
    monkeypatch.setenv("MQ_AGENT_TELEMETRY", "off")
    monkeypatch.setattr(SwarmRunner, "_run_agent", lambda *a, **k: {"ok": True})

    result = SwarmRunner(client=None).run(_config(), path=".")

    assert result.passed is True
    assert _records(destination) == []


# Telemetry is an observer. A broken evidence store must never take a run with
# it — this is the rule that lets the emit points be added everywhere.
def test_a_failed_write_does_not_fail_the_run(tmp_path, monkeypatch, capsys) -> None:
    unwritable = tmp_path / "not-a-directory"
    unwritable.write_text("blocking file", encoding="utf-8")
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(unwritable / "out.jsonl"))
    monkeypatch.setattr(SwarmRunner, "_run_agent", lambda *a, **k: {"ok": True})

    result = SwarmRunner(client=None).run(_config(), path=".")

    assert result.passed is True
    assert len(result.results) == 1


def test_emit_never_raises_even_on_an_invalid_record(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(tmp_path / "out.jsonl"))

    assert execution_outcome.emit_execution_outcome(runtime="swarm", result="NOPE") is None


# --- packaging: the schema must travel with the wheel ----------------------


# The module reads the schema from `mq_agent/schemas/` when installed and falls
# back to the repo root when running from a checkout. Without a force-include
# the installed path does not exist, `emit_execution_outcome` swallows the
# FileNotFoundError, and every installed runtime silently records nothing.
def test_the_schema_is_force_included_in_the_wheel() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert f'"schemas/{SCHEMA_NAME}" = "mq_agent/schemas/{SCHEMA_NAME}"' in pyproject


def test_a_record_missing_a_required_execution_field_is_rejected(tmp_path) -> None:
    complete = _outcome()

    for field in ("runtime", "result", "exit_status", "latency_ms", "run_id"):
        incomplete = {k: v for k, v in complete.items() if k != field}
        with pytest.raises(ValidationError):
            execution_outcome.record_execution_outcome(incomplete, tmp_path / "out.jsonl")


def test_an_agent_that_never_ran_reports_no_latency(tmp_path, monkeypatch) -> None:
    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))
    config = _config()
    config.manifests[0].requires_approve = True

    SwarmRunner(client=None).run(config, path=".", approve=False)

    agent = _records(destination)[0]["agents"][0]
    assert agent["status"] == "skipped"
    assert "latency_ms" not in agent


# Several tests drive a real swarm run. Without isolation each pytest run
# appends records to the operator's real store that are indistinguishable from
# real runs — corrupted evidence, not untidiness.
def test_the_suite_never_writes_to_the_operators_real_store() -> None:
    path = execution_outcome.outcome_path()

    assert Path.home() not in path.parents


# --- Phase 2: the remaining entrypoints ------------------------------------
#
# One execution is one operator action, and the outermost level owns the
# record. Agents are instrumented at the CLI, never in the agent classes: the
# same AuditAgent runs standalone and inside a swarm, and a swarm record
# already carries per-agent results. Executor.run_plan is never instrumented —
# it is only ever reached from inside an agent.

cli = CliRunner()


@pytest.fixture()
def store(tmp_path, monkeypatch) -> Path:
    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))
    monkeypatch.setattr("mq_agent.main._client", lambda **_: None)
    return destination


def test_a_standalone_audit_records_one_agent_execution(store, monkeypatch) -> None:
    monkeypatch.setattr(
        "mq_agent.agents.audit_agent.AuditAgent.run",
        lambda *a, **k: {"summary": "s", "steps": [], "passed": True, "verification": {}},
    )

    result = cli.invoke(app, ["audit", ".", "--json"])

    assert result.exit_code == 0
    records = _records(store)
    assert len(records) == 1
    assert records[0]["runtime"] == "agent"
    assert records[0]["task_class"] == "audit"
    assert records[0]["result"] == "PASS"


# The record answers "could the run be carried out", not "is the repo healthy".
# An audit that finds problems ran perfectly well; conflating the two would
# make every future success rate a measure of the repos, not of the runtime.
def test_an_agent_that_finds_problems_still_records_a_passing_execution(
    store, monkeypatch
) -> None:
    monkeypatch.setattr(
        "mq_agent.agents.audit_agent.AuditAgent.run",
        lambda *a, **k: {
            "summary": "s",
            "steps": [],
            "passed": False,
            "verification": {"failures": [{"step": "x", "note": "n"}]},
        },
    )

    cli.invoke(app, ["audit", "."])

    assert _records(store)[0]["result"] == "PASS"


def test_a_crashing_agent_records_a_failed_execution(store, monkeypatch) -> None:
    def boom(*a, **k):
        raise RuntimeError("agent exploded")

    monkeypatch.setattr("mq_agent.agents.audit_agent.AuditAgent.run", boom)

    result = cli.invoke(app, ["audit", "."])

    assert result.exit_code != 0
    assert isinstance(result.exception, RuntimeError)
    records = _records(store)
    assert len(records) == 1
    assert records[0]["result"] == "FAIL"
    assert records[0]["exit_status"] == "error"


# On an agent `--dry-run` means "make no writes", not "run nothing": the agent
# still plans, reads the repo and executes its read-only steps. Skipping the
# record would leave the most common `release-check` and `fix-ci` invocation
# invisible — both default to dry_run=True.
def test_an_agent_dry_run_still_records_because_it_still_runs(store, monkeypatch) -> None:
    monkeypatch.setattr(
        "mq_agent.agents.audit_agent.AuditAgent.run",
        lambda *a, **k: {"summary": "s", "steps": [], "passed": True, "verification": {}},
    )

    cli.invoke(app, ["audit", ".", "--dry-run", "--json"])

    assert len(_records(store)) == 1


# The task runner is the opposite case: a dry run never calls the tool, so
# nothing executed and there is no outcome to record.
def test_a_task_dry_run_records_nothing(store, tmp_path, monkeypatch) -> None:
    task_file = tmp_path / "tasks" / "demo.yaml"
    task_file.parent.mkdir()
    task_file.write_text(
        "name: demo\nsteps:\n  - name: s\n    tool: repo_summary\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    cli.invoke(app, ["task", "run", "demo", "--dry-run", "--json"])

    assert _records(store) == []


# repo-signal missing aborts before the agent is constructed. The execution
# never started, so it has no outcome — a SKIPPED record would claim a run was
# measured and found empty.
def test_an_entrypoint_that_never_starts_records_nothing(store, monkeypatch) -> None:
    monkeypatch.setattr("mq_agent.tools.signal_tools.signal_available", lambda: False)

    result = cli.invoke(app, ["signal", "."])

    assert result.exit_code == 1
    assert _records(store) == []


# The same principle, one config check later. `_client()` aborts when
# OPENAI_API_KEY is unset, and it used to be called *inside* the record, so a
# missing key was written to the operator's store as a `docs` run that started,
# failed, and took no time:
#
#     {"task_class": "docs", "result": "FAIL", "exit_status": "error",
#      "latency_ms": 0}
#
# Three such records were produced on 2026-09-04 and are indistinguishable from
# a real execution failure except by the zero latency. Credentials are what a
# run needs to start, so resolving them belongs before the record opens.
@pytest.fixture()
def store_without_credentials(tmp_path, monkeypatch) -> Path:
    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))
    monkeypatch.setenv("MQ_AGENT_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return destination


@pytest.mark.parametrize(
    ("argv", "never_called"),
    [
        (["docs-audit", ".", "--json"], "mq_agent.agents.docs_agent.DocsAgent.audit"),
        (["audit", ".", "--json"], "mq_agent.agents.audit_agent.AuditAgent.run"),
        (
            ["release-check", ".", "--json"],
            "mq_agent.agents.release_agent.ReleaseAgent.run_check",
        ),
        (["fix-ci", ".", "--json"], "mq_agent.agents.ci_agent.CIAgent.diagnose"),
    ],
)
def test_a_missing_api_key_records_no_execution(
    store_without_credentials, monkeypatch, argv, never_called
) -> None:
    def _must_not_run(*args, **kwargs):
        raise AssertionError("the agent ran without credentials")

    monkeypatch.setattr(never_called, _must_not_run)

    result = cli.invoke(app, argv)

    assert result.exit_code == 1
    assert _records(store_without_credentials) == []


def test_a_missing_api_key_records_no_signal_execution(
    store_without_credentials, monkeypatch
) -> None:
    monkeypatch.setattr("mq_agent.tools.signal_tools.signal_available", lambda: True)
    monkeypatch.setattr(
        "mq_agent.agents.signal_agent.SignalAgent.run",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran without credentials")),
    )

    result = cli.invoke(app, ["signal", "."])

    assert result.exit_code == 1
    assert _records(store_without_credentials) == []


# The local equivalent of a missing key. With Ollama not running, the planner's
# first model call raised URLError mid-run: the operator got a raw traceback
# instead of an error, and the store got a FAIL record for a run that never had
# the model it needed. A reachable local server is a precondition, so it is
# checked where the key is — before the record opens.
@pytest.fixture()
def store_without_local_model(tmp_path, monkeypatch) -> Path:
    import urllib.error

    from mq_agent.core import local_llm

    destination = tmp_path / "execution-outcomes.jsonl"
    monkeypatch.setenv("MQ_AGENT_EXECUTION_OUTCOMES", str(destination))
    monkeypatch.setenv("MQ_AGENT_PROVIDER", "ollama")
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.setattr(
        local_llm.urllib.request,
        "urlopen",
        lambda *a, **k: (_ for _ in ()).throw(
            urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))
        ),
    )
    return destination


@pytest.mark.parametrize(
    ("argv", "never_called"),
    [
        (["docs-audit", ".", "--json"], "mq_agent.agents.docs_agent.DocsAgent.audit"),
        (["audit", ".", "--json"], "mq_agent.agents.audit_agent.AuditAgent.run"),
        # "tests" has no release-check.sh, so the check would be planned. A
        # repo with its own gate needs no model and is not refused.
        (
            ["release-check", "tests", "--json"],
            "mq_agent.agents.release_agent.ReleaseAgent.run_check",
        ),
        (["fix-ci", ".", "--json"], "mq_agent.agents.ci_agent.CIAgent.diagnose"),
    ],
)
def test_an_unreachable_local_model_records_no_execution(
    store_without_local_model, monkeypatch, argv, never_called
) -> None:
    def _must_not_run(*args, **kwargs):
        raise AssertionError("the agent ran without a reachable local model")

    monkeypatch.setattr(never_called, _must_not_run)

    result = cli.invoke(app, argv)

    assert result.exit_code == 1
    assert "Ollama is not reachable at http://127.0.0.1:11434" in result.output
    assert "Traceback" not in result.output
    assert _records(store_without_local_model) == []


def test_release_plan_needs_no_local_model(store_without_local_model) -> None:
    # The plan is static; it must not start failing because Ollama is down.
    result = cli.invoke(app, ["release-plan", "--json"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["steps"]


def test_docs_audit_records_partial_when_executor_fan_out_is_capped(
    store, monkeypatch
) -> None:
    monkeypatch.setattr(
        "mq_agent.agents.docs_agent.DocsAgent.audit",
        lambda *a, **k: {
            "steps": [
                {
                    "status": "success",
                    "source_item_count": 133,
                    "executed_call_count": 25,
                    "fan_out_complete": False,
                }
            ],
            "verification": {"all_passed": True, "failures": []},
        },
    )

    result = cli.invoke(app, ["docs-audit", ".", "--json"])

    assert result.exit_code == 1
    payload = json.loads(result.output)
    assert payload["completeness"]["status"] == "partial"
    record = _records(store)[0]
    assert record["result"] == "FAIL"
    assert record["exit_status"] == "error"
    assert record["completeness"] == payload["completeness"]


def test_docs_audit_records_complete_when_every_planned_call_ran(
    store, monkeypatch
) -> None:
    monkeypatch.setattr(
        "mq_agent.agents.docs_agent.DocsAgent.audit",
        lambda *a, **k: {
            "steps": [
                {
                    "status": "success",
                    "source_item_count": 2,
                    "executed_call_count": 2,
                    "fan_out_complete": True,
                }
            ],
            "verification": {"all_passed": True, "failures": []},
        },
    )

    result = cli.invoke(app, ["docs-audit", ".", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["completeness"]["status"] == "complete"
    record = _records(store)[0]
    assert record["result"] == "PASS"
    assert record["exit_status"] == "ok"
    assert record["completeness"] == payload["completeness"]


@pytest.mark.parametrize(
    ("argv", "task_class"),
    [
        (["docs-audit", ".", "--json"], "docs"),
        (["release-check", ".", "--json", "--dry-run"], "release"),
        (["fix-ci", ".", "--json", "--dry-run"], "ci"),
    ],
)
def test_each_entrypoint_names_its_own_task_class(store, monkeypatch, argv, task_class) -> None:
    monkeypatch.setattr(
        "mq_agent.agents.docs_agent.DocsAgent.audit",
        lambda *a, **k: {"steps": [], "verification": {"all_passed": True},
         "completeness": {"status": "partial", "steps": []}},
    )
    monkeypatch.setattr(
        "mq_agent.agents.release_agent.ReleaseAgent.run_check",
        lambda *a, **k: {"steps": [], "ready": True, "verification": {}},
    )
    monkeypatch.setattr(
        "mq_agent.agents.ci_agent.CIAgent.diagnose",
        lambda *a, **k: {"ci_context": {}, "steps": [], "mode": "read-only"},
    )

    cli.invoke(app, argv)

    records = _records(store)
    assert len(records) == 1
    assert records[0]["task_class"] == task_class
    assert records[0]["runtime"] == "agent"


# A swarm runs the same agents. If the agent classes emitted, one `swarm run
# ci` would write five records and every later rate would count a wide swarm
# as more runs than a narrow one.
def test_a_swarm_still_records_exactly_one_execution(store, monkeypatch) -> None:
    monkeypatch.setattr(SwarmRunner, "_run_agent", lambda *a, **k: {"ok": True})
    config = SwarmConfig(
        name="ci",
        description="two agents",
        manifests=[
            AgentManifest(name=n, purpose="p", safety_class="read-only", allowed_tools=[])
            for n in ("ci", "audit")
        ],
    )

    SwarmRunner(client=None).run(config, path=".")

    records = _records(store)
    assert len(records) == 1
    assert records[0]["runtime"] == "swarm"
    assert [a["name"] for a in records[0]["agents"]] == ["ci", "audit"]


# The swarm was the only writer of `execution.route`, and it wrote the swarm's
# own name — the same string the record carries as `task_class`. ADR-010 D6
# stops that: production ends before the field is ever removed, so nothing new
# claims routing truth at the execution layer.
def test_a_swarm_run_no_longer_claims_a_route(store, monkeypatch) -> None:
    monkeypatch.setattr(SwarmRunner, "_run_agent", lambda *a, **k: {"ok": True})
    config = SwarmConfig(
        name="ci",
        description="one agent",
        manifests=[
            AgentManifest(name="ci", purpose="p", safety_class="read-only", allowed_tools=[])
        ],
    )

    SwarmRunner(client=None).run(config, path=".")

    record = _records(store)[0]
    assert "route" not in record
    # The value it used to write is still on the record, in the field that
    # actually means it.
    assert record["task_class"] == "ci"


def test_no_emitter_writes_a_route_at_the_execution_layer(store, monkeypatch) -> None:
    monkeypatch.setattr(SwarmRunner, "_run_agent", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(
        "mq_agent.agents.audit_agent.AuditAgent.run",
        lambda *a, **k: {"summary": "s", "steps": [], "passed": True, "verification": {}},
    )
    config = SwarmConfig(
        name="audit",
        description="one agent",
        manifests=[
            AgentManifest(name="audit", purpose="p", safety_class="read-only", allowed_tools=[])
        ],
    )

    SwarmRunner(client=None).run(config, path=".")
    cli.invoke(app, ["audit", ".", "--json"])

    records = _records(store)
    assert len(records) == 2
    assert all("route" not in record for record in records)


def test_a_task_run_records_the_task_runner(store, monkeypatch, tmp_path) -> None:
    from mq_agent.core import task_runner

    monkeypatch.setattr(
        task_runner,
        "run_task",
        lambda task, dry_run=False: [
            task_runner.StepResult(step="s", tool="t", status="ok", output="o")
        ],
    )
    task_file = tmp_path / "tasks" / "demo.yaml"
    task_file.parent.mkdir()
    task_file.write_text(
        "name: demo\nsteps:\n  - name: s\n    tool: repo_summary\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    cli.invoke(app, ["task", "run", "demo", "--json"])

    records = _records(store)
    assert len(records) == 1
    assert records[0]["runtime"] == "task-runner"
    assert records[0]["task_class"] == "task"
    assert records[0]["result"] == "PASS"


# A failing task step is an execution failure, unlike an audit finding: the
# runtime could not carry out what it was asked to do.
def test_a_failing_task_step_records_a_failed_execution(store, monkeypatch, tmp_path) -> None:
    from mq_agent.core import task_runner

    monkeypatch.setattr(
        task_runner,
        "run_task",
        lambda task, dry_run=False: [
            task_runner.StepResult(step="s", tool="t", status="error", output="boom")
        ],
    )
    task_file = tmp_path / "tasks" / "demo.yaml"
    task_file.parent.mkdir()
    task_file.write_text(
        "name: demo\nsteps:\n  - name: s\n    tool: repo_summary\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    cli.invoke(app, ["task", "run", "demo", "--json"])

    records = _records(store)
    assert len(records) == 1
    assert records[0]["result"] == "FAIL"
    assert records[0]["exit_status"] == "error"


# run_task is reachable as a registered tool, so an agent can reach it. Only
# the entrypoint records; instrumenting run_task itself would nest a record
# inside an agent execution.
def test_a_task_reached_through_the_tool_registry_records_nothing(store, tmp_path, monkeypatch) -> None:
    from mq_agent.tools.repo_tools import run_task_tool

    task_file = tmp_path / "tasks" / "demo.yaml"
    task_file.parent.mkdir()
    task_file.write_text(
        "name: demo\nsteps:\n  - name: s\n    tool: repo_summary\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    run_task_tool("demo")

    assert _records(store) == []


# --- Phase 3: runtime provenance -------------------------------------------
#
# The record said which class of work ran but not what carried it out. These
# tests pin the two halves of that: the model is the one the run actually
# used, and nothing invents a route. Routing is advisory today — `inspect_route`
# and `shadow_route` have no caller outside the `route` CLI commands — so an
# execution that claims a route would be claiming a decision nothing made.

AGENT_ENTRYPOINTS = [
    (["audit", ".", "--json"], "mq_agent.agents.audit_agent.AuditAgent.run",
     {"summary": "s", "steps": [], "passed": True, "verification": {}}),
    (["docs-audit", ".", "--json"], "mq_agent.agents.docs_agent.DocsAgent.audit",
     {"steps": [], "verification": {"all_passed": True},
         "completeness": {"status": "partial", "steps": []}}),
    # "tests" has no release-check.sh: only a planned check calls a model.
    (["release-check", "tests", "--json", "--dry-run"],
     "mq_agent.agents.release_agent.ReleaseAgent.run_check",
     {"steps": [], "ready": True, "verification": {}}),
    (["fix-ci", ".", "--json", "--dry-run"], "mq_agent.agents.ci_agent.CIAgent.diagnose",
     {"ci_context": {}, "steps": [], "mode": "read-only"}),
]


def test_an_agent_execution_records_the_model_it_actually_used(store, monkeypatch) -> None:
    monkeypatch.setenv("MQ_AGENT_MODEL", "gpt-4o-provenance-test")
    monkeypatch.setattr(
        "mq_agent.agents.audit_agent.AuditAgent.run",
        lambda *a, **k: {"summary": "s", "steps": [], "passed": True, "verification": {}},
    )

    cli.invoke(app, ["audit", ".", "--json"])

    assert _records(store)[0]["model"] == "gpt-4o-provenance-test"


# The recorded value must come from the configuration the runtime reads, not
# from a second resolution that could drift away from it.
def test_the_recorded_model_is_the_one_the_runtime_resolves(store, monkeypatch) -> None:
    from typing import cast

    from openai import OpenAI

    from mq_agent.core.planner import Planner

    monkeypatch.setattr(
        "mq_agent.agents.audit_agent.AuditAgent.run",
        lambda *a, **k: {"summary": "s", "steps": [], "passed": True, "verification": {}},
    )

    cli.invoke(app, ["audit", ".", "--json"])

    # The planner never calls the client here; it is built only to read the
    # model it would use, which is the same resolution the CLI records.
    assert _records(store)[0]["model"] == Planner(cast(OpenAI, None)).model


@pytest.mark.parametrize(("argv", "target", "payload"), AGENT_ENTRYPOINTS)
def test_every_agent_entrypoint_records_its_model(
    store, monkeypatch, argv, target, payload
) -> None:
    monkeypatch.setenv("MQ_AGENT_MODEL", "gpt-4o-provenance-test")
    monkeypatch.setattr(target, lambda *a, **k: payload)

    cli.invoke(app, argv)

    records = _records(store)
    assert len(records) == 1
    assert records[0]["model"] == "gpt-4o-provenance-test"


# A run can call more than one model — the verifier has its own, overridable
# separately. The contract has a single `model` slot, so it names the primary
# execution model and leaves the second role out rather than blending the two
# or silently recording whichever was resolved last.
def test_the_recorded_model_is_the_primary_one_not_the_verifiers(store, monkeypatch) -> None:
    monkeypatch.setenv("MQ_AGENT_MODEL", "primary-model")
    monkeypatch.setenv("MQ_AGENT_VERIFIER_MODEL", "verifier-model")
    monkeypatch.setattr(
        "mq_agent.agents.audit_agent.AuditAgent.run",
        lambda *a, **k: {"summary": "s", "steps": [], "passed": True, "verification": {}},
    )

    cli.invoke(app, ["audit", ".", "--json"])

    record = _records(store)[0]
    assert record["model"] == "primary-model"
    assert record["model"] != "verifier-model"


# The model is set before the run starts, so a failure still says what it was
# attempted with. A FAIL with no model would be the least useful evidence.
def test_a_failed_run_still_records_the_model_it_attempted(store, monkeypatch) -> None:
    monkeypatch.setenv("MQ_AGENT_MODEL", "gpt-4o-provenance-test")

    def _boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr("mq_agent.agents.audit_agent.AuditAgent.run", _boom)

    cli.invoke(app, ["audit", ".", "--json"])

    record = _records(store)[0]
    assert record["result"] == "FAIL"
    assert record["model"] == "gpt-4o-provenance-test"


# An entrypoint that calls no model has no model to report. Absent, not a
# placeholder — the same rule the counters follow.
def test_a_task_run_records_no_model(store, monkeypatch, tmp_path) -> None:
    from mq_agent.core import task_runner

    monkeypatch.setattr(
        task_runner,
        "run_task",
        lambda task, dry_run=False: [
            task_runner.StepResult(step="s", tool="t", status="ok", output="o")
        ],
    )
    task_file = tmp_path / "tasks" / "demo.yaml"
    task_file.parent.mkdir()
    task_file.write_text(
        "name: demo\nsteps:\n  - name: s\n    tool: repo_summary\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    cli.invoke(app, ["task", "run", "demo", "--json"])

    assert "model" not in _records(store)[0]


@pytest.mark.parametrize(("argv", "target", "payload"), AGENT_ENTRYPOINTS)
def test_no_cli_execution_claims_a_route(store, monkeypatch, argv, target, payload) -> None:
    monkeypatch.setattr(target, lambda *a, **k: payload)

    cli.invoke(app, argv)

    assert "route" not in _records(store)[0]


# `signal` is the fifth agent entrypoint. It is not in AGENT_ENTRYPOINTS
# because it refuses to start unless repo-signal is installed.
def test_the_signal_entrypoint_records_its_model(store, monkeypatch) -> None:
    monkeypatch.setenv("MQ_AGENT_MODEL", "gpt-4o-provenance-test")
    monkeypatch.setattr("mq_agent.tools.signal_tools.signal_available", lambda: True)
    monkeypatch.setattr(
        "mq_agent.agents.signal_agent.SignalAgent.run",
        lambda *a, **k: {
            "scores": {"overall": 80},
            "readme": {},
            "publish": {},
            "steps": [],
        },
    )

    cli.invoke(app, ["signal", ".", "--json"])

    record = _records(store)[0]
    assert record["task_class"] == "signal"
    assert record["model"] == "gpt-4o-provenance-test"
    assert "route" not in record
