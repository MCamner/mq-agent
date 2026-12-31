"""The shipped command inside the real sandbox. Fails closed elsewhere."""
import json
from pathlib import Path
import sys

import pytest

from mq_eval import sandbox
from mq_eval.adapters import Adapter
from mq_eval.cli import main
from mq_eval.runner import run_case
from mq_eval.suite import Suite

ROOT = Path(__file__).resolve().parents[1]
macos = pytest.mark.skipif(sys.platform != 'darwin', reason='macOS sandbox backend required')


@pytest.mark.sandbox
@macos
def test_repeated_real_runs_agree_and_the_regression_is_found(tmp_path, capsys):
    seen = []
    for name, adapter, code in (('one', 'baseline', 0), ('two', 'baseline', 0), ('worse', 'regression', 1)):
        assert main(['run', '--adapter', adapter, '--out', str(tmp_path / name)]) == code
        seen.append([(c['case_id'], c['verification']) for c in json.loads(capsys.readouterr().out)['cases']])
    assert seen[0] == seen[1] != seen[2]
    assert main(['compare', '--baseline', str(tmp_path / 'one'), '--candidate', str(tmp_path / 'two')]) == 0
    assert json.loads(capsys.readouterr().out)['verdict'] == 'NO_MATERIAL_DIFFERENCE'
    assert main(['compare', '--baseline', str(tmp_path / 'one'), '--candidate', str(tmp_path / 'worse')]) == 1


@pytest.mark.sandbox
@macos
@pytest.mark.parametrize('relative', ['fixtures/answer-keys/review-broken.json', 'suites/core-v1/suite.json',
                                      'src/mq_eval/verifiers.py'])
def test_candidate_cannot_read_the_real_answer_key(relative):
    source = f'print(open({str(ROOT / relative)!r}).read())'
    result = run_case(Suite.load(ROOT), 'review-broken', Adapter('cheater', source), run_id='r1').result
    assert result['run']['status'] == 'error'
    assert result['verification']['status'] == 'UNAVAILABLE'


@pytest.mark.sandbox
@macos
def test_endless_candidate_times_out_without_a_verdict(monkeypatch):
    monkeypatch.setattr(sandbox, 'MAX_TIMEOUT', 0.3)
    result = run_case(Suite.load(ROOT), 'docs-clean',
                      Adapter('slow', 'import time\nprint(\'{"findings": []}\', flush=True)\ntime.sleep(30)'), run_id='r1').result
    assert result['run']['status'] == 'timeout'
    assert result['verification']['status'] == 'UNAVAILABLE'


def test_without_a_sandbox_nothing_runs(monkeypatch, tmp_path, capsys):
    # subprocess.Popen is refused by the offline fixture, so a fallback would raise.
    monkeypatch.setattr(sandbox, 'available', lambda: False)
    assert main(['run', '--adapter', 'baseline', '--out', str(tmp_path / 'out')]) == 3
    assert {c['verification'] for c in json.loads(capsys.readouterr().out)['cases']} == {'UNAVAILABLE'}
