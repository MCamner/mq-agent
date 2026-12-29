"""Explicit continuation CLI does not grant writes to the watcher."""
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from typer.testing import CliRunner

from mq_agent.main import app
from mq_agent.pr_continuation import Approval, ApprovalStore
from mq_agent import pr_continuation_cli as cli

runner = CliRunner()
HEAD, BASE, MERGE, POLICY = 'a' * 40, 'b' * 40, 'c' * 40, 'd' * 64


class Bridge:
    def __init__(self):
        self.calls = []
        self.status = 'waiting'

    def call_tool(self, name, args):
        self.calls.append((name, args))
        if name == 'github_merge_preflight':
            return {'schema': 'mq.pr-merge-preflight.v1', 'repo': 'owner/repo',
                    'pull_request': 7, 'operator': 'operator', 'head_sha': HEAD,
                    'base': 'main', 'base_sha': BASE, 'policy': POLICY, 'ready': False}
        return {'status': self.status, 'merge_sha': MERGE, 'main_verified': False}


def test_approval_is_explicit_and_captures_reviewed_sha(tmp_path, monkeypatch):
    monkeypatch.setenv('MQ_PR_CONTINUATION_ROOT', str(tmp_path / 'authority'))
    bridge = Bridge()
    with patch.object(cli, '_bridge', return_value=bridge):
        args = ['follow-up', 'continuation', 'approve', '--repo', 'owner/repo',
                '--pr', '7', '--head', HEAD, '--approval-id', 'merge-1']
        assert runner.invoke(app, args).exit_code == 2  # no --confirm
        result = runner.invoke(app, args + ['--confirm'])
        assert result.exit_code == 0, result.output
        assert ApprovalStore().load('merge-1').head_sha == HEAD
        assert [name for name, _ in bridge.calls] == ['github_merge_preflight']
        changed = runner.invoke(app, [*args[:], '--confirm'])
        assert changed.exit_code == 2  # never overwrite an approval
        assert ApprovalStore().load('merge-1').state == 'approved'


def test_execute_waiting_and_merge_are_not_main_verification(tmp_path, monkeypatch):
    monkeypatch.setenv('MQ_PR_CONTINUATION_ROOT', str(tmp_path / 'authority'))
    now = datetime.now(UTC)
    store = ApprovalStore()
    store.create(Approval(approval_id='merge-1', repo='owner/repo', pull_request=7,
                          head_sha=HEAD, base_sha=BASE, policy=POLICY, operator='operator',
                          created_at=now, expires_at=now + timedelta(hours=1)))
    bridge = Bridge()
    with patch.object(cli, '_bridge', return_value=bridge):
        result = runner.invoke(app, ['follow-up', 'continuation', 'execute', 'merge-1'])
        assert result.exit_code == 0, result.output
        assert 'waiting' in result.output
        bridge.status = 'merged'
        with patch.object(cli, '_verify_main', return_value={'status': 'main_pending'}):
            result = runner.invoke(app, ['follow-up', 'continuation', 'execute', 'merge-1'])
        assert 'main_pending' in result.output and 'main_verified' not in result.output
    assert runner.invoke(app, ['follow-up', 'continuation', 'revoke', 'merge-1']).exit_code == 0
    assert store.load('merge-1').state == 'revoked'


def test_main_verification_requires_exact_receipt_and_current_main(tmp_path):
    from mq_agent.follow_up import Check, Observation, Outcome
    from mq_agent.follow_up_cycle import Probe
    now = datetime.now(UTC)
    record = Approval(approval_id='merge-1', repo='owner/repo', pull_request=7,
                      head_sha=HEAD, base_sha=BASE, policy=POLICY, operator='operator',
                      created_at=now, expires_at=now + timedelta(hours=1))
    store = ApprovalStore(tmp_path / 'authority')
    store.create(record)
    with store.transaction('merge-1', operator='operator', policy=POLICY, now=now):
        pass
    record = store.receipt('merge-1', merge_sha=MERGE)
    def observation(main_sha):
        return Probe(Observation(
            repo='owner/repo', pull_request=7, head_sha=HEAD, observed_at=now,
            outcome=Outcome.CHECKS_PASSED, pr_merged=True, merge_sha=MERGE, main_sha=main_sha,
            requirements_complete=True, required_checks=('test',),
            checks=(Check(name='test', sha=MERGE, result='passed',
                          run_id=1, completed_at=now),),
        ))
    with patch.object(cli.GitHubObserver, 'probe', return_value=observation(BASE)):
        assert cli._verify_main(record, store)['status'] == 'main_changed'
    with patch.object(cli.GitHubObserver, 'probe', return_value=observation(MERGE)):
        assert cli._verify_main(record, store)['status'] == 'main_verified'
    assert store.load('merge-1').main_verified_at is not None


def test_hidden_broker_cli_preserves_transaction_arguments(tmp_path, monkeypatch):
    monkeypatch.setenv('MQ_PR_CONTINUATION_ROOT', str(tmp_path / 'authority'))
    now = datetime.now(UTC)
    store = ApprovalStore()
    store.create(Approval(approval_id='merge-1', repo='owner/repo', pull_request=7,
                          head_sha=HEAD, base_sha=BASE, policy=POLICY, operator='operator',
                          created_at=now, expires_at=now + timedelta(hours=1)))
    result = runner.invoke(app, ['follow-up', 'continuation', 'broker', 'transaction',
                                'merge-1', '--operator', 'operator', '--policy', POLICY], input='')
    assert result.exit_code == 0, result.output
    assert 'attempted' in result.output
    assert store.load('merge-1').state == 'attempted'


def test_executor_cannot_claim_main_verified(tmp_path, monkeypatch):
    monkeypatch.setenv('MQ_PR_CONTINUATION_ROOT', str(tmp_path / 'authority'))
    now = datetime.now(UTC)
    store = ApprovalStore()
    store.create(Approval(approval_id='merge-1', repo='owner/repo', pull_request=7,
                          head_sha=HEAD, base_sha=BASE, policy=POLICY, operator='operator',
                          created_at=now, expires_at=now + timedelta(hours=1)))
    bridge = Bridge()
    bridge.status = 'main_verified'
    with patch.object(cli, '_bridge', return_value=bridge):
        result = runner.invoke(app, ['follow-up', 'continuation', 'execute', 'merge-1'])
    assert result.exit_code == 2
    assert store.load('merge-1').main_verified_at is None


def test_revocation_stops_an_explicit_wait(tmp_path, monkeypatch):
    monkeypatch.setenv('MQ_PR_CONTINUATION_ROOT', str(tmp_path / 'authority'))
    now = datetime.now(UTC)
    store = ApprovalStore()
    store.create(Approval(approval_id='merge-1', repo='owner/repo', pull_request=7,
                          head_sha=HEAD, base_sha=BASE, policy=POLICY, operator='operator',
                          created_at=now, expires_at=now + timedelta(hours=1)))
    class WaitingBridge:
        def call_tool(self, name, args):
            return {'status': 'waiting' if store.load('merge-1').state == 'approved' else 'denied'}
    with patch.object(cli, '_bridge', return_value=WaitingBridge()):
        with patch.object(cli.time, 'sleep', side_effect=lambda _: store.revoke('merge-1', now=datetime.now(UTC))):
            result = runner.invoke(app, ['follow-up', 'continuation', 'execute', 'merge-1', '--wait-seconds', '30'])
    assert result.exit_code == 2
    assert store.load('merge-1').state == 'revoked'
