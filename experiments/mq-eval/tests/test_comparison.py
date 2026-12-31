"""A planted regression is found; missing or mismatched evidence only blocks."""
import copy
import json
from pathlib import Path

import pytest

from mq_eval.adapters import ADAPTERS
from mq_eval.cli import main
from mq_eval.comparison import compare, load_results
from mq_eval.runner import run_suite
from mq_eval.suite import Suite, SuiteError

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def suite():
    return Suite.load(ROOT)


@pytest.fixture
def runs(suite, in_process, tmp_path):
    for name, adapter in ADAPTERS.items():
        run_suite(suite, adapter, tmp_path / name, execute=in_process)
    return load_results(tmp_path / 'baseline'), load_results(tmp_path / 'regression')


def stop(result, status='timeout'):
    result['run']['status'] = status
    result['verification'] = {'status': 'UNAVAILABLE', 'reason': 'run_incomplete'}
    result['comparability'] = {'valid': False, 'blocked_reasons': ['run_incomplete']}


def test_planted_regression_is_detected(suite, runs):
    report = compare(suite, *runs)
    assert report['verdict'] == 'CANDIDATE_WORSE' and report['valid']
    assert [c['case_id'] for c in report['cases'] if c['outcome'] != 'unchanged'] == ['review-broken']


def test_the_reverse_direction_is_better(suite, runs):
    assert compare(suite, runs[1], runs[0])['verdict'] == 'CANDIDATE_BETTER'


def test_repeated_run_has_no_material_difference(suite, runs, in_process, tmp_path):
    run_suite(suite, ADAPTERS['baseline'], tmp_path / 'again', execute=in_process)
    assert compare(suite, runs[0], load_results(tmp_path / 'again'))['verdict'] == 'NO_MATERIAL_DIFFERENCE'


def test_mixed_changes_conflict(suite, runs):
    left, right = runs
    case = next(r for r in left if r['case_id'] == 'docs-clean')
    case['verification']['status'] = 'FAIL'
    assert compare(suite, left, right)['verdict'] == 'CONFLICTING_EVIDENCE'


@pytest.mark.parametrize('side', [0, 1])
@pytest.mark.parametrize('status', ['timeout', 'error'])
def test_an_unfinished_case_blocks_instead_of_counting(suite, runs, side, status):
    # Baseline first in one direction: the candidate would otherwise look better.
    pair = [runs[1], runs[0]]
    stop(pair[side][0], status)
    report = compare(suite, *pair)
    assert report['verdict'] == 'BLOCKED' and not report['valid']
    assert report['blocked_reasons'] == [f"{('baseline', 'candidate')[side]}_not_verified"]


def test_missing_case_blocks(suite, runs):
    report = compare(suite, runs[0], runs[1][1:])
    assert report['verdict'] == 'BLOCKED' and report['blocked_reasons'] == ['case_missing']


def test_other_suite_hash_blocks(suite, runs):
    for result in runs[1]:
        result['suite']['suite_sha256'] = 'f' * 64
    report = compare(suite, *runs)
    assert report['verdict'] == 'BLOCKED' and 'suite_mismatch' in report['blocked_reasons']


def test_two_runs_of_the_same_foreign_suite_are_still_blocked(suite, runs):
    for result in runs[0] + runs[1]:
        result['suite']['suite_sha256'] = 'f' * 64
    assert compare(suite, *runs)['blocked_reasons'] == ['suite_mismatch']


def test_other_input_blocks_when_the_suite_also_changed(suite, runs):
    for result in runs[1]:
        result['suite']['suite_sha256'] = 'f' * 64
        result['target']['input_sha256'] = 'e' * 64
    assert {'suite_mismatch', 'target_mismatch'} <= set(compare(suite, *runs)['blocked_reasons'])


def test_other_policy_or_runtime_blocks(suite, runs):
    for result in runs[1]:
        result['runtime_fingerprint']['version'] = '9.9.9'
        next(a for a in result['artifacts'] if a['kind'] == 'execution-policy')['sha256'] = 'd' * 64
    assert compare(suite, *runs)['blocked_reasons'] == ['execution_policy_mismatch', 'runtime_mismatch']


def test_a_run_is_not_compared_with_itself(suite, runs):
    assert compare(suite, runs[0], copy.deepcopy(runs[0]))['blocked_reasons'] == ['same_run']


def _claims_pass_after_timeout(results):
    results[0]['run']['status'] = 'timeout'


def _hides_block(results):
    stop(results[0])
    results[0]['comparability'] = {'valid': True, 'blocked_reasons': []}


def _wrong_target(results):
    results[0]['target']['input_sha256'] = 'e' * 64


def _swapped_case(results):
    results[0]['case_id'], results[1]['case_id'] = results[1]['case_id'], results[0]['case_id']


def _duplicate(results):
    results.append(copy.deepcopy(results[0]))


def _mixed_runs(results):
    results[0]['run']['run_id'] = 'another-run'


def _no_policy(results):
    results[0]['artifacts'] = []


def _unknown_schema(results):
    results[0]['schema'] = 'mq.eval-result.v2'


def _not_an_object(results):
    results[0] = []


@pytest.mark.parametrize('tamper', [
    _claims_pass_after_timeout, _hides_block, _wrong_target, _swapped_case, _duplicate,
    _mixed_runs, _no_policy, _unknown_schema, _not_an_object,
])
def test_corrupt_results_are_rejected(suite, runs, tamper):
    tamper(runs[1])
    with pytest.raises(SuiteError):
        compare(suite, *runs)


def test_cli_exit_codes(runs, tmp_path, capsys):
    base, worse = str(tmp_path / 'baseline'), str(tmp_path / 'regression')
    assert main(['validate']) == 0
    assert main(['compare', '--baseline', base, '--candidate', worse]) == 1
    assert main(['compare', '--baseline', worse, '--candidate', base]) == 0
    assert main(['compare', '--baseline', base, '--candidate', base]) == 3
    assert main(['compare', '--baseline', base, '--candidate', str(tmp_path / 'absent')]) == 2
    (tmp_path / 'regression/ci-clean.json').unlink()
    capsys.readouterr()
    assert main(['compare', '--baseline', base, '--candidate', worse]) == 3
    assert json.loads(capsys.readouterr().out)['blocked_reasons'] == ['case_missing']
