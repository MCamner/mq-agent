"""Durable follow-up store: private files, atomic writes, fail-closed reads, leases."""

from __future__ import annotations

import json
import os
import signal
import stat
import subprocess
import sys
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mq_agent.follow_up import FollowUp, FollowUpEvent, Reason, State
from mq_agent.follow_up_store import FollowUpStore, FollowUpStoreError, LeaseBusy

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
SHA = "a" * 40


def record(task_id: str = "fu-1", **updates) -> FollowUp:
    return FollowUp.model_validate(
        {
            "schema": "mq.follow-up.v1",
            "task_id": task_id,
            "kind": "github_pr",
            "owner": "operator-1",
            "state": "watching",
            "target": {"repo": "MCamner/mq-agent", "pull_request": 7, "head_sha": SHA},
            "completion": "pr_checks_passed",
            "created_at": NOW.isoformat(),
            "updated_at": NOW.isoformat(),
            "deadline": (NOW + timedelta(hours=1)).isoformat(),
            "max_checks": 3,
            "next_check_at": NOW.isoformat(),
            **updates,
        }
    )


@pytest.fixture
def store(tmp_path: Path) -> FollowUpStore:
    return FollowUpStore(tmp_path / "fu")


def test_create_load_and_private_modes(store: FollowUpStore):
    with store.lease("fu-1"):
        store.create(record())
    assert store.load("fu-1") == record()
    assert store.task_ids() == ["fu-1"]
    for path in (store.root, store.root / "tasks", store.root / "locks"):
        assert stat.S_IMODE(path.stat().st_mode) == 0o700
    task_file = store.root / "tasks" / "fu-1.json"
    assert stat.S_IMODE(task_file.stat().st_mode) == 0o600
    assert json.loads(task_file.read_text())["schema"] == "mq.follow-up.v1"


def test_create_refuses_duplicate_and_writes_require_a_lease(store: FollowUpStore):
    with pytest.raises(FollowUpStoreError, match="lease"):
        store.create(record())
    with store.lease("fu-1"):
        store.create(record())
        with pytest.raises(FollowUpStoreError, match="exists"):
            store.create(record())
    with pytest.raises(FollowUpStoreError, match="lease"):
        store.save(record())


def test_save_replaces_atomically_and_leaves_no_temp_files(store: FollowUpStore):
    with store.lease("fu-1"):
        store.create(record())
        store.save(record(state="paused", next_check_at=None))
    assert store.load("fu-1").state == State.PAUSED
    assert sorted(p.name for p in (store.root / "tasks").iterdir()) == ["fu-1.json"]


@pytest.mark.parametrize(
    "content",
    ["{not json", json.dumps({"schema": "mq.follow-up.v2"}), "[]", ""],
)
def test_corrupt_or_unknown_state_is_unavailable_not_empty(store, content):
    with store.lease("fu-1"):
        store.create(record())
    path = store.root / "tasks" / "fu-1.json"
    path.write_text(content)
    with pytest.raises(FollowUpStoreError, match="unavailable"):
        store.load("fu-1")
    # Preserved for explicit recovery, never reset.
    assert path.read_text() == content
    assert store.task_ids() == ["fu-1"]


def test_filename_and_task_id_must_agree(store: FollowUpStore):
    with store.lease("fu-1"):
        store.create(record())
    os.rename(store.root / "tasks" / "fu-1.json", store.root / "tasks" / "fu-2.json")
    with pytest.raises(FollowUpStoreError, match="unavailable"):
        store.load("fu-2")


def test_symlinks_are_refused(store: FollowUpStore, tmp_path: Path):
    with store.lease("fu-1"):
        store.create(record())
    outside = tmp_path / "outside.json"
    outside.write_text((store.root / "tasks" / "fu-1.json").read_text())
    (store.root / "tasks" / "fu-1.json").unlink()
    (store.root / "tasks" / "fu-1.json").symlink_to(outside)
    with pytest.raises(FollowUpStoreError):
        store.load("fu-1")

    linked_root = tmp_path / "linked"
    linked_root.symlink_to(store.root)
    with pytest.raises(FollowUpStoreError, match="symlink"):
        FollowUpStore(linked_root).task_ids()


def test_invalid_task_id_never_becomes_a_path(store: FollowUpStore):
    for bad in ("../escape", "a/b", "", ".hidden"):
        with pytest.raises(FollowUpStoreError):
            store.load(bad)


def test_events_append_and_validate(store: FollowUpStore):
    event = FollowUpEvent(
        task_id="fu-1",
        at=NOW,
        from_state=None,
        to_state=State.REGISTERED,
        reason=Reason.REGISTERED,
        checks_used=0,
    )
    with store.lease("fu-1"):
        store.create(record())
        store.append_event(event)
    assert store.events("fu-1") == [event]
    path = store.root / "events" / "fu-1.jsonl"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with path.open("a") as handle:
        handle.write('{"schema": "mq.follow-up-event.v1", "raw": "log"}\n')
    with pytest.raises(FollowUpStoreError, match="unavailable"):
        store.events("fu-1")


HOLDER = textwrap.dedent(
    """
    import sys, time
    from pathlib import Path
    from mq_agent.follow_up_store import FollowUpStore
    store = FollowUpStore(Path(sys.argv[1]))
    with store.lease("fu-1"):
        print("held", flush=True)
        time.sleep(60)
    """
)


def test_second_worker_cannot_take_a_held_lease_and_crash_releases_it(store):
    store.task_ids()  # create the tree
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLDER, str(store.root)],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(LeaseBusy):
            with store.lease("fu-1"):
                pass
    finally:
        holder.send_signal(signal.SIGKILL)
        holder.wait(timeout=10)
    # The OS drops the lock of a killed holder; no manual cleanup needed.
    with store.lease("fu-1"):
        pass
