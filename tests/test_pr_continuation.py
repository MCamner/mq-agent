"""Approval authority and crash-safety tests; no GitHub writes."""
from datetime import UTC, datetime, timedelta

import pytest

from mq_agent.pr_continuation import Approval, ApprovalStore, authorize
from mq_agent.follow_up_store import LeaseBusy

NOW = datetime(2026, 12, 29, tzinfo=UTC)
SHA = 'a' * 40
POLICY = 'b' * 64


def approval():
    return Approval(
        approval_id='merge-1', operator='operator', repo='owner/repo', pull_request=7,
        head_sha=SHA, base='main', base_sha='c' * 40, policy=POLICY,
        created_at=NOW, expires_at=NOW + timedelta(hours=1),
    )


def test_approval_is_private_immutable_and_single_use(tmp_path):
    store = ApprovalStore(tmp_path / 'approvals')
    store.create(approval())
    assert store.load('merge-1') == approval()
    assert store.path('merge-1').stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        store.create(approval())
    with store.transaction('merge-1', operator='operator', policy=POLICY, now=NOW) as grant:
        assert grant.state == 'attempted'
        assert store.load('merge-1').state == 'attempted'
    assert store.load('merge-1').state == 'attempted'
    with pytest.raises(ValueError, match='attempted'):
        with store.transaction('merge-1', operator='operator', policy=POLICY, now=NOW):
            pass


@pytest.mark.parametrize(('operator', 'policy', 'now'), [
    ('someone-else', POLICY, NOW), ('operator', 'd' * 64, NOW),
    ('operator', POLICY, NOW + timedelta(hours=1)),
    ('operator', POLICY, NOW - timedelta(seconds=1)),
])
def test_authorization_fails_closed(operator: str, policy: str, now: datetime):
    with pytest.raises(ValueError):
        authorize(approval(), operator=operator, policy=policy, now=now)


def test_revoke_and_competing_worker_cannot_write(tmp_path):
    store = ApprovalStore(tmp_path / 'approvals')
    store.create(approval())
    with store.transaction('merge-1', operator='operator', policy=POLICY, now=NOW):
        with pytest.raises(LeaseBusy):
            ApprovalStore(store.root).revoke('merge-1', now=NOW)
    store.create(approval().model_copy(update={'approval_id': 'merge-2'}))
    store.revoke('merge-2', now=NOW)
    with pytest.raises(ValueError, match='revoked'):
        with store.transaction('merge-2', operator='operator', policy=POLICY, now=NOW):
            pass


def test_reconcile_requires_attempt_and_matching_merge(tmp_path):
    store = ApprovalStore(tmp_path / 'approvals')
    store.create(approval())
    with pytest.raises(ValueError):
        store.receipt('merge-1', merge_sha='d' * 40)
    with store.transaction('merge-1', operator='operator', policy=POLICY, now=NOW):
        pass  # crash after intent, possibly after external effect
    assert store.receipt('merge-1', merge_sha='d' * 40).state == 'merged'
    assert store.receipt('merge-1', merge_sha='d' * 40).state == 'merged'
    with pytest.raises(ValueError):
        store.receipt('merge-1', merge_sha='e' * 40)


def test_symlinks_and_corrupt_records_are_not_approvals(tmp_path):
    store = ApprovalStore(tmp_path / 'approvals')
    store.create(approval())
    store.path('merge-1').write_text('{}')
    with pytest.raises(ValueError):
        store.load('merge-1')
    store.path('merge-2').symlink_to(store.path('merge-1'))
    with pytest.raises(ValueError, match='private'):
        store.load('merge-2')


def test_runtime_schema_matches_packaged_model():
    import json
    from pathlib import Path
    schema = Path(__file__).resolve().parents[1] / 'schemas/pr_merge_approval.schema.json'
    assert json.loads(schema.read_text()) == Approval.model_json_schema(by_alias=True)


def test_file_identity_cannot_redirect_a_receipt(tmp_path):
    store = ApprovalStore(tmp_path / 'approvals')
    store.create(approval())
    store.path('merge-2').write_text(store.path('merge-1').read_text())
    store.path('merge-2').chmod(0o600)
    with pytest.raises(ValueError, match='identity'):
        store.load('merge-2')


def test_killed_broker_leaves_intent_and_releases_lock(tmp_path, monkeypatch):
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path
    now = datetime.now(UTC)
    store = ApprovalStore(tmp_path / 'authority')
    record = approval().model_copy(update={'created_at': now, 'expires_at': now + timedelta(hours=1)})
    store.create(record)
    monkeypatch.setenv('MQ_PR_CONTINUATION_ROOT', str(store.root))
    env = {**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[1])}
    child = subprocess.Popen([sys.executable, '-m', 'mq_agent.pr_continuation',
        'transaction', 'merge-1', '--operator', 'operator', '--policy', POLICY],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, env=env)
    assert child.stdin is not None and child.stdout is not None and child.stderr is not None
    try:
        assert json.loads(child.stdout.readline())['state'] == 'attempted'
        with pytest.raises(LeaseBusy):
            ApprovalStore(store.root).revoke('merge-1', now=now)
        child.kill()
        child.wait(timeout=5)
        with pytest.raises(ValueError, match='attempted'):
            with store.transaction('merge-1', operator='operator', policy=POLICY,
                                   now=datetime.now(UTC)):
                pass
        assert store.load('merge-1').state == 'attempted'
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        child.stdin.close()
        child.stdout.close()
        child.stderr.close()
