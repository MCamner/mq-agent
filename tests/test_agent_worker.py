"""Durable worker boundaries using real Git and fake provider CLIs only."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from mq_agent.task_queue import TaskQueue, TaskQueueError
from mq_agent.agent_worker import AgentWorker
from mq_agent.verify_changes import verify


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


@pytest.fixture
def setup(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "worker@example.invalid")
    git(repo, "config", "user.name", "Worker Fixture")
    (repo / ".mq").mkdir()
    (repo / "value.txt").write_text("before\n")
    (repo / "check.sh").write_text("exit 0\n")
    (repo / ".mq/verification.json").write_text(
        json.dumps(
            {
                "schema": "mq.verification-config.v1",
                "checks": [
                    {
                        "id": "check",
                        "runner": "bash",
                        "targets": ["check.sh"],
                        "paths": ["*"],
                        "timeout_seconds": 2,
                    }
                ],
            }
        )
    )
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "fixture")
    bins = tmp_path / "bin"
    bins.mkdir()
    code = f"""#!{sys.executable}
import json,sys
from pathlib import Path
if '--help' in sys.argv:
 print('--json --ignore-user-config --ignore-rules --ephemeral --sandbox --disable --safe-mode --restricted --tools --permission-prompts --max-budget-usd --output-format --no-session-persistence --strict-mcp-config --mcp-config --permission-mode --allowedTools')
else:
 sys.stdin.read()
 p=Path('calls.txt')
 p.write_text(p.read_text()+'call\\n' if p.exists() else 'call\\n')
 Path('value.txt').write_text('after\\n')
 print(json.dumps({{'type':'result','subtype':'success','is_error':False}}) if 'claude' in sys.argv[0] else json.dumps({{'type':'turn.completed'}}))
"""
    for agent in ("codex", "claude"):
        file = bins / agent
        file.write_text(code)
        file.chmod(0o700)
    monkeypatch.setenv("PATH", str(bins) + os.pathsep + os.environ["PATH"])
    queue = TaskQueue(tmp_path / "queue")
    return repo, queue, AgentWorker(queue)


def grant(setup, agent="codex", **kwargs):
    repo, queue, worker = setup
    task = queue.add("Update the fixture", repo)
    record = worker.prepare(
        task["id"],
        agent=agent,
        model="fixture-model",
        seconds=30,
        confirm=True,
        max_cost_usd=1 if agent == "claude" else None,
        **kwargs,
    )
    return task["id"], record


def test_without_confirmation_no_worktree_or_provider_launch(setup):
    repo, queue, worker = setup
    task = queue.add("Do work", repo)
    with pytest.raises(TaskQueueError, match="confirm"):
        worker.prepare(
            task["id"], agent="codex", model="fixture", seconds=10, confirm=False
        )
    assert queue.show(task["id"])["status"] == "queued"


@pytest.mark.parametrize("agent", ["codex", "claude"])
def test_both_agents_edit_only_claimed_worktree_and_need_fresh_receipt(setup, agent):
    repo, queue, worker = setup
    task_id, record = grant(setup, agent)
    result = worker.run(task_id, record["token"], auto_verify=False)
    assert result["state"] == "awaiting_verification", result
    task = queue.show(task_id)
    root = Path(task["worktree"])
    assert (root / "value.txt").read_text() == "after\n"
    assert (repo / "value.txt").read_text() == "before\n"
    assert verify(root, base=task["base_commit"])["status"] == "PASS"
    assert worker.recover(task_id)["state"] == "completed"
    assert queue.show(task_id)["status"] == "completed"
    assert (root / "calls.txt").read_text() == "call\n"


def test_second_grant_cannot_steal_prepared_job(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    with pytest.raises(TaskQueueError, match="reserved"):
        worker.prepare(
            task_id, agent="codex", model="fixture", seconds=30, confirm=True
        )
    with pytest.raises(TaskQueueError, match="Worker"):
        queue.complete(task_id, "codex")


def test_crash_after_dispatch_is_never_replayed(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    worker.update(task_id, record["token"], state="dispatching")
    assert worker.recover(task_id)["state"] == "uncertain"
    assert not (Path(queue.show(task_id)["worktree"]) / "calls.txt").exists()
    with pytest.raises(TaskQueueError, match="reserved"):
        queue.claim(task_id, "codex")


def test_cancelled_uncertain_job_keeps_worktree_reserved(setup):
    repo, queue, worker = setup
    task_id, record = grant(setup)
    worker.update(task_id, record["token"], state="dispatching")
    worker.recover(task_id)
    task = queue.cancel(task_id, owner="codex")
    other = queue.add("Other", repo)
    with pytest.raises(TaskQueueError, match="reserved"):
        queue.claim(other["id"], "claude", Path(task["worktree"]))


def test_changed_head_or_executable_refuses_dispatch(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    root = Path(queue.show(task_id)["worktree"])
    (root / "changed.txt").write_text("changed")
    assert worker.run(task_id, record["token"])["reason"] == "scope_changed"
    assert not (root / "calls.txt").exists()


@pytest.mark.skipif(
    sys.platform != "darwin", reason="confined automatic verification is macOS-only"
)
@pytest.mark.parametrize("agent", ["codex", "claude"])
def test_automatic_verification_completes_both_adapters(setup, agent):
    _, queue, worker = setup
    task_id, record = grant(setup, agent)
    result = worker.run(task_id, record["token"])
    assert result["state"] == "completed", result["reason"]
    assert queue.show(task_id)["verification"]["status"] == "PASS"


def test_expired_grant_never_dispatches(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    worker.update(task_id, record["token"], deadline=0)
    assert worker.run(task_id, record["token"])["reason"] == "timeout"
    assert not (Path(queue.show(task_id)["worktree"]) / "calls.txt").exists()


def test_changed_executable_never_dispatches(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    with Path(record["executable"]).open("a") as stream:
        stream.write("# changed\n")
    assert worker.run(task_id, record["token"])["reason"] == "scope_changed"


def test_pause_and_revoke_before_launch_do_not_run_agent(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    worker.control(task_id, "revoke")
    result = worker.run(task_id, record["token"])
    assert result["reason"] == "revoke"
    assert not (Path(queue.show(task_id)["worktree"]) / "calls.txt").exists()


def test_stale_verification_never_completes(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    worker.run(task_id, record["token"], auto_verify=False)
    task = queue.show(task_id)
    root = Path(task["worktree"])
    verify(root, base=task["base_commit"])
    (root / "value.txt").write_text("external change\n")
    assert worker.recover(task_id)["state"] == "needs_operator"
    assert queue.show(task_id)["status"] != "completed"


def test_forged_verification_configuration_is_not_executed(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    worker.run(task_id, record["token"], auto_verify=False)
    root = Path(queue.show(task_id)["worktree"])
    (root / ".mq/verification.json").write_text("{}")
    assert worker.recover(task_id)["reason"] == "verification_config_changed"


def test_status_is_read_only_and_hides_provider_paths_and_prompts(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    before = queue.show(task_id)
    value = worker.status(task_id)
    assert value["schema"] == "mq.agent-worker-status.v1"
    assert value["tasks"][0]["state"] == "prepared"
    text = json.dumps(value)
    assert record["executable"] not in text
    assert before["goal"] not in text
    assert record["token"] not in text
    assert queue.show(task_id) == before


def test_protocol_requires_success_not_exit_zero_alone():
    from mq_agent.worker_adapters import completed

    assert not completed("codex", b'{"type":"turn.failed"}')
    assert not completed("codex", b"not-json")
    assert not completed(
        "claude", b'{"type":"result","subtype":"success","is_error":true}'
    )
    assert not completed(
        "claude", b'{"type":"result","subtype":"error_max_budget_usd","is_error":false}'
    )


def test_dollar_cap_not_promised_for_codex_and_required_for_claude(setup):
    from mq_agent.worker_adapters import prepare_adapter

    with pytest.raises(TaskQueueError, match="dollar cap"):
        prepare_adapter("codex", "fixture", 1)
    with pytest.raises(TaskQueueError, match="max-cost-usd"):
        prepare_adapter("claude", "fixture", None)


def test_lease_is_exclusive_across_processes(setup):
    _, queue, worker = setup
    task_id, _ = grant(setup)
    code = (
        "from pathlib import Path; from mq_agent.agent_worker import AgentWorker; "
        "from mq_agent.task_queue import TaskQueue; import sys; "
        "w=AgentWorker(TaskQueue(Path(sys.argv[1]))); "
        "\nwith w.lease(sys.argv[2]): pass"
    )
    with worker.lease(task_id):
        child = subprocess.run(
            [sys.executable, "-c", code, str(queue.dir), task_id], capture_output=True
        )
    assert child.returncode != 0
    assert b"lease cannot be stolen" in child.stderr


def test_process_timeout_output_limit_and_journal_failure_clean_up(tmp_path):
    from mq_agent.worker_process import execute
    import time

    start = time.monotonic()
    result = execute(
        [sys.executable, "-c", "import time; time.sleep(20)"],
        tmp_path,
        b"",
        0.2,
        lambda: None,
    )
    assert result[0] == "timeout"
    assert time.monotonic() - start < 3
    result = execute(
        [sys.executable, "-c", 'print("x"*10000)'],
        tmp_path,
        b"",
        3,
        lambda: None,
        max_output=100,
    )
    assert result[0] == "output_limit"
    pid = []

    def fail(value):
        pid.append(value)
        raise OSError("journal unavailable")

    with pytest.raises(OSError, match="journal"):
        execute(
            [sys.executable, "-c", "import time; time.sleep(20)"],
            tmp_path,
            b"",
            3,
            lambda: None,
            launched=fail,
        )
    with pytest.raises(ProcessLookupError):
        os.kill(pid[0], 0)


@pytest.mark.parametrize("agent", ["codex", "claude"])
def test_detached_worker_completes_after_launcher_exits(setup, agent):
    import time

    repo, queue, worker = setup
    task = queue.add("Update fixture", repo)
    worker.start(
        task["id"],
        agent=agent,
        model="fixture",
        seconds=30,
        confirm=True,
        max_cost_usd=1 if agent == "claude" else None,
    )
    end = time.monotonic() + 15
    while time.monotonic() < end:
        state = queue.show(task["id"])["worker"]["state"]
        if state in ("completed", "needs_operator", "paused", "cancelled") or (
            sys.platform != "darwin" and state == "awaiting_verification"
        ):
            break
        time.sleep(0.1)
    expected = "completed" if sys.platform == "darwin" else "awaiting_verification"
    assert state == expected, queue.show(task["id"])["worker"]["reason"]


def test_revocation_stops_running_child_and_updates_heartbeat(setup):
    import time

    _, queue, worker = setup
    task_id, record = grant(setup)
    # Replace the fixture before creating a new grant so the binary binding remains valid.
    binary = Path(record["executable"])
    binary.write_text(
        binary.read_text().replace(
            " sys.stdin.read()", " import time\n time.sleep(20)\n sys.stdin.read()"
        )
    )
    from mq_agent.worker_adapters import executable_hash

    worker.update(
        task_id, record["token"], executable_sha256=executable_hash(str(binary))
    )
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    child = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "mq_agent.agent_worker",
            str(queue.dir),
            task_id,
            record["token"],
        ],
        env=env,
    )
    try:
        end = time.monotonic() + 5
        while time.monotonic() < end and not queue.show(task_id)["worker"].get(
            "agent_pid"
        ):
            time.sleep(0.05)
        live = queue.show(task_id)["worker"]
        assert live["heartbeat_at"] and live.get("agent_pid")
        with pytest.raises(TaskQueueError, match="busy"):
            worker.recover(task_id)
        worker.control(task_id, "revoke")
        child.wait(timeout=5)
        stopped = queue.show(task_id)["worker"]
        assert stopped["state"] == "paused"
        with pytest.raises(ProcessLookupError):
            os.kill(stopped["agent_pid"], 0)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()


def test_cli_status_and_explicit_grant_requirements(setup, monkeypatch):
    from typer.testing import CliRunner
    from mq_agent.main import app
    from mq_agent import worker_cli

    _, _, worker = setup
    monkeypatch.setattr(worker_cli, "AgentWorker", lambda: worker)
    runner = CliRunner()
    result = runner.invoke(app, ["queue", "worker", "status", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["tasks"] == []
    task_id, _ = grant(setup)
    result = runner.invoke(
        app,
        [
            "queue",
            "worker",
            "start",
            task_id,
            "--agent",
            "codex",
            "--model",
            "fixture",
            "--seconds",
            "10",
        ],
    )
    assert result.exit_code == 2 and "confirm" in result.output


def test_undispatched_prepared_grant_recovers_once_without_extension(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    worker.update(task_id, record["token"], lease_expires_at=0)
    result = worker.recover(task_id)
    expected = "completed" if sys.platform == "darwin" else "awaiting_verification"
    assert result["state"] == expected
    assert result["deadline"] == record["deadline"]
    assert (Path(queue.show(task_id)["worktree"]) / "calls.txt").read_text() == "call\n"


def test_status_matches_packaged_contract(setup):
    from jsonschema import Draft202012Validator, FormatChecker

    _, _, worker = setup
    task_id, _ = grant(setup)
    schema = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "schemas/agent_worker_status.schema.json"
        ).read_text()
    )
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(worker.status(task_id))
    validator.validate(worker.status("invalid"))


@pytest.mark.skipif(sys.platform != "darwin", reason="native confined verifier")
def test_revocation_kills_verification_check_descendants(setup):
    import time

    repo, queue, worker = setup
    (repo / "check.sh").write_text(
        "echo $$ > check.pid\nsleep 20\necho unsafe > late.txt\n"
    )
    git(repo, "add", "check.sh")
    git(repo, "commit", "-qm", "long check")
    task_id, record = grant(setup)
    root = Path(queue.show(task_id)["worktree"])
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    child = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "mq_agent.agent_worker",
            str(queue.dir),
            task_id,
            record["token"],
        ],
        env=env,
    )
    try:
        end = time.monotonic() + 8
        while time.monotonic() < end and not (root / "check.pid").exists():
            time.sleep(0.05)
        assert (root / "check.pid").exists()
        pid = int((root / "check.pid").read_text())
        worker.control(task_id, "revoke")
        child.wait(timeout=5)
        assert queue.show(task_id)["worker"]["state"] == "paused"
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
        assert not (root / "late.txt").exists()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()


def test_awaiting_verification_keeps_reservation_until_reconciled(setup):
    repo, queue, worker = setup
    task_id, record = grant(setup)
    worker.run(task_id, record["token"], auto_verify=False)
    task = queue.show(task_id)
    root = Path(task["worktree"])
    verify(root, base=task["base_commit"])
    with pytest.raises(TaskQueueError, match="Worker"):
        queue.complete(task_id, "codex")
    queue.cancel(task_id, "codex")
    other = queue.add("Other", repo)
    with pytest.raises(TaskQueueError, match="reserved"):
        queue.claim(other["id"], "claude", root)
    assert worker.recover(task_id)["state"] == "cancelled"


def test_deadline_kills_child_even_if_heartbeat_blocks(tmp_path):
    import threading
    import time
    from mq_agent.worker_process import execute

    launched = threading.Event()
    pids = []
    result = []

    def pid(value):
        pids.append(value)
        launched.set()

    def pulse():
        time.sleep(0.6)
        return None

    thread = threading.Thread(
        target=lambda: result.append(
            execute(
                [sys.executable, "-c", "import time; time.sleep(20)"],
                tmp_path,
                b"",
                0.1,
                pulse,
                launched=pid,
            )
        )
    )
    thread.start()
    assert launched.wait(3)
    time.sleep(0.3)
    # waitpid WNOHANG proves death while the supervisor is still in pulse().
    assert os.waitpid(pids[0], os.WNOHANG)[0] == pids[0]
    thread.join(3)
    assert result[0][0] == "timeout"


def test_changed_worker_implementation_refuses_dispatch(setup, monkeypatch):
    from mq_agent import agent_worker

    _, _, worker = setup
    task_id, record = grant(setup)
    assert record["permission_profile"] == "codex-workspace-write-v1"
    monkeypatch.setattr(agent_worker, "engine_hash", lambda: "changed")
    assert worker.run(task_id, record["token"])["reason"] == "scope_changed"


def test_restricted_adapter_profiles_and_project_config_refusal(setup):
    from mq_agent.worker_adapters import command

    _, queue, _ = setup
    for agent in ("codex", "claude"):
        task_id, record = grant(setup, agent)
        root = Path(queue.show(task_id)["worktree"])
        argv = command(record, root)
        if agent == "codex":
            assert argv[argv.index("--sandbox") + 1] == "workspace-write"
            assert "--ignore-user-config" in argv and "--ignore-rules" in argv
            assert argv[argv.index("--ask-for-approval") + 1] == "never"
            (root / ".codex").mkdir()
            (root / ".codex/config.toml").write_text("")
            with pytest.raises(TaskQueueError, match="project configuration"):
                command(record, root)
        else:
            assert "--safe-mode" in argv and "--restricted" in argv
            assert argv[argv.index("--tools") + 1] == "Read,Edit,Write,Glob,Grep"
            assert argv[argv.index("--mcp-config") + 1] == '{"mcpServers":{}}'
        assert not any("bypass" in item or "dangerously" in item for item in argv)


@pytest.mark.skipif(sys.platform != "darwin", reason="native confined verifier")
def test_failed_verifier_is_distinct_from_agent_execution_status(setup):
    repo, queue, worker = setup
    (repo / "check.sh").write_text("exit 1\n")
    git(repo, "add", "check.sh")
    git(repo, "commit", "-qm", "failing verification")
    task_id, record = grant(setup)
    result = worker.run(task_id, record["token"])
    assert result["state"] == "awaiting_verification"
    assert result["reason"] == "verification_failed"
    assert result["verification_status"] == "FAIL"
    assert result["agent_finished_at"]
    assert queue.show(task_id)["status"] != "completed"


def test_task_and_worker_completion_are_one_atomic_commit(setup):
    _, queue, worker = setup
    task_id, record = grant(setup)
    worker.run(task_id, record["token"], auto_verify=False)
    task = queue.show(task_id)
    verify(Path(task["worktree"]), base=task["base_commit"])
    # Simulate the supervisor disappearing immediately after queue completion.
    result = queue.complete(
        task_id, "codex", require_active=True, worker_token=record["token"]
    )
    assert result["worker"]["state"] == "completed"
    assert worker.recover(task_id)["state"] == "completed"


@pytest.mark.parametrize("event_type", ["error", "turn.failed"])
def test_codex_model_access_error_is_actionable_without_provider_text(
    setup, monkeypatch, event_type
):
    from mq_agent import agent_worker

    _, queue, worker = setup
    task_id, record = grant(setup)
    detail = json.dumps(
        {
            "type": "error",
            "status": 400,
            "error": {
                "type": "invalid_request_error",
                "code": "model_not_found",
                "subreason": "model_not_in_accessible_catalog",
                "message": "PRIVATE_PROVIDER_DETAIL: selected model is not supported for this account",
            },
        }
    )
    event = (
        {"type": "error", "message": detail}
        if event_type == "error"
        else {"type": "turn.failed", "error": {"message": detail}}
    )
    monkeypatch.setattr(
        agent_worker,
        "execute",
        lambda *args, **kwargs: (None, 1, json.dumps(event).encode()),
    )
    result = worker.run(task_id, record["token"])
    assert result["reason"] == "model_unavailable"
    assert result["exit_code"] == 1
    assert result["state"] == "needs_operator"
    assert worker.status(task_id)["tasks"][0]["reason"] == "model_unavailable"
    assert "PRIVATE_PROVIDER_DETAIL" not in json.dumps(queue.show(task_id))
    assert queue.show(task_id)["status"] != "completed"


@pytest.mark.parametrize(
    "output",
    [b"not-json", b'{"type":"item.completed","error":{"code":"model_not_found"}}'],
)
def test_unrecognized_codex_failure_is_not_inferred_from_arbitrary_text(
    setup, monkeypatch, output
):
    from mq_agent import agent_worker

    _, _, worker = setup
    task_id, record = grant(setup)
    monkeypatch.setattr(
        agent_worker, "execute", lambda *args, **kwargs: (None, 23, output)
    )
    result = worker.run(task_id, record["token"])
    assert result["reason"] == "agent_failed"
    assert result["exit_code"] == 23
