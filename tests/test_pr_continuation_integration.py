"""Opt-in two-checkout integration using a real broker and fake gh subprocess.

Set MQ_MCP_TEST_ROOT to the matching mq-mcp checkout. No network or installed
service is used, and every record/remote effect lives under tmp_path.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mq_agent.pr_continuation import Approval, ApprovalStore

MCP_ROOT = os.environ.get('MQ_MCP_TEST_ROOT')
pytestmark = pytest.mark.skipif(not MCP_ROOT, reason='matching mq-mcp checkout not configured')
HEAD, BASE, MERGE = 'a' * 40, 'b' * 40, 'c' * 40


@pytest.mark.parametrize('lost_reply', [False, True])
def test_real_broker_records_one_attempt_and_recovers(tmp_path, monkeypatch, lost_reply):
    assert MCP_ROOT is not None
    root = Path(__file__).resolve().parents[1]
    module_path = Path(MCP_ROOT) / 'mq-mcp' / 'github_merge.py'
    spec = importlib.util.spec_from_file_location('integration_github_merge', module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    gh = bin_dir / 'gh'
    gh.write_text(f'''#!{sys.executable}
import json, os, sys
from datetime import UTC, datetime
from pathlib import Path
path = Path(os.environ['FAKE_GH_STATE'])
s = json.loads(path.read_text())
args = sys.argv[1:]
endpoint = next(a for a in args if a == 'user' or a.startswith('repos/'))
if '--method' in args:
    data = json.load(sys.stdin)
    assert args[args.index('--method') + 1] == 'PUT'
    assert data == {{'sha': '{HEAD}', 'merge_method': 'squash'}}
    s.update(merged=True, writes=s['writes']+1)
    path.write_text(json.dumps(s))
    if os.environ.get('LOSE_MERGE_REPLY') == '1':
        sys.exit(1)
    result = {{'merged': True, 'sha': '{MERGE}'}}
elif endpoint == 'user':
    result = {{'login': 'operator'}}
elif '/pulls/' in endpoint:
    result = {{'head': {{'sha': '{HEAD}'}}, 'base': {{'ref': 'main'}},
              'state': 'closed' if s['merged'] else 'open', 'merged': s['merged'],
              'merge_commit_sha': '{MERGE}' if s['merged'] else None,
              'draft': False, 'mergeable': True, 'mergeable_state': 'clean'}}
elif '/rules/branches/' in endpoint:
    result = [{{'type': 'required_status_checks', 'parameters': {{
        'required_status_checks': [{{'context': 'test', 'integration_id': 7}}]}}}}]
elif '/branches/' in endpoint:
    result = {{'commit': {{'sha': '{BASE}'}}, 'protection': {{}}}}
else:
    result = {{'total_count': 1, 'check_runs': [{{'name': 'test', 'head_sha': '{HEAD}',
              'app': {{'id': 7}}, 'status': 'completed', 'conclusion': 'success',
              'completed_at': datetime.now(UTC).isoformat()}}]}}
print(json.dumps(result))
''')
    gh.chmod(0o755)
    broker = bin_dir / 'mq-agent'
    broker.write_text(f'''#!{sys.executable}
import sys
from mq_agent.pr_continuation import broker
assert sys.argv[1:4] == ['follow-up', 'continuation', 'broker']
raise SystemExit(broker(sys.argv[4:]))
''')
    broker.chmod(0o755)
    remote = tmp_path / 'remote.json'
    remote.write_text(json.dumps({'merged': False, 'writes': 0}))
    monkeypatch.setenv('PATH', str(bin_dir) + os.pathsep + os.environ['PATH'])
    monkeypatch.setenv('PYTHONPATH', str(root))
    monkeypatch.setenv('FAKE_GH_STATE', str(remote))
    monkeypatch.setenv('MQ_MCP_ALLOW_GITHUB_MERGE', '1')
    monkeypatch.setenv('MQ_PR_CONTINUATION_ROOT', str(tmp_path / 'authority'))
    if lost_reply:
        monkeypatch.setenv('LOSE_MERGE_REPLY', '1')
    executor = module.MergeExecutor()
    snapshot = executor.preflight('owner/repo', 7)
    now = datetime.now(UTC)
    store = ApprovalStore()
    store.create(Approval(approval_id='merge-1', repo='owner/repo', pull_request=7,
                          head_sha=HEAD, base_sha=BASE, policy=snapshot['policy'],
                          operator='operator', created_at=now,
                          expires_at=now + timedelta(hours=1)))
    first = executor.execute('merge-1')
    assert first['status'] == ('uncertain' if lost_reply else 'merged'), first
    assert executor.execute('merge-1')['status'] == 'merged'
    assert store.load('merge-1').merge_sha == MERGE
    assert json.loads(remote.read_text())['writes'] == 1
