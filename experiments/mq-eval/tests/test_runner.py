"""Run status, verification and comparability stay separate for every outcome."""
import json
from pathlib import Path

import pytest

from mq_eval.adapters import ADAPTERS, Adapter
from mq_eval.runner import run_case, run_suite
from mq_eval.sandbox import MAX_TIMEOUT, ProcessResult
from mq_eval.suite import Suite, SuiteError

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ADAPTERS['baseline']


@pytest.fixture(scope='module')
def suite():
    return Suite.load(ROOT)


def replies(status, reason, stdout=b''):
    return lambda source, data, *, timeout: ProcessResult(status, reason, stdout, 12.5)


def measured(result):
    return {m['name']: m for m in result['measurements']}


def test_baseline_passes_and_regression_fails_exactly_one_case(suite, in_process, tmp_path):
    verdicts = {}
    for name, adapter in ADAPTERS.items():
        runs = run_suite(suite, adapter, tmp_path / name, execute=in_process)
        verdicts[name] = {r.result['case_id']: r.result['verification']['status'] for r in runs}
    assert set(verdicts['baseline'].values()) == {'PASS'}
    assert {c for c, v in verdicts['regression'].items() if v != 'PASS'} == {'review-broken'}
    assert verdicts['regression']['review-broken'] == 'FAIL'


@pytest.mark.parametrize('status, reason, blocked', [
    ('timeout', 'run_incomplete', ['run_incomplete']),
    ('error', 'candidate_error', ['run_incomplete', 'candidate_error']),
    ('error', 'sandbox_unavailable', ['run_incomplete', 'sandbox_unavailable']),
])
def test_incomplete_run_is_never_verified_even_with_a_correct_answer(suite, status, reason, blocked):
    result = run_case(suite, 'review-clean', BASELINE, run_id='r1',
                      execute=replies(status, reason, b'{"findings": []}')).result
    assert result['run']['status'] == status
    assert result['verification'] == {'status': 'UNAVAILABLE', 'reason': 'run_incomplete'}
    assert result['comparability'] == {'valid': False, 'blocked_reasons': blocked}
    assert 'candidate-response' not in {a['kind'] for a in result['artifacts']}


@pytest.mark.parametrize('stdout', [
    b'', b'not json', b'\xff\xfe', b'null', b'[' * 60000, b'{"findings": [], "findings": []}',
    b'{"findings": NaN}', b'{"findings": []} trailing',
])
def test_unreadable_answer_is_a_failed_answer_not_missing_evidence(suite, stdout):
    result = run_case(suite, 'review-clean', BASELINE, run_id='r1', execute=replies('completed', None, stdout)).result
    assert result['run']['status'] == 'completed'
    assert result['verification'] == {'status': 'FAIL', 'reason': None}
    assert result['comparability']['valid'] is True


def test_unmeasured_values_are_absent_with_a_reason(suite):
    values = measured(run_case(suite, 'docs-clean', BASELINE, run_id='r1',
                               execute=replies('completed', None, b'{"findings": []}')).result)
    for name in ('tokens', 'cost'):
        assert values[name]['value'] is None and values[name]['reason'] == 'not_reported_by_adapter'
    assert values['wall-time']['value'] == 12.5


def test_adapter_receives_only_its_input_and_the_case_timeout(suite):
    seen = {}

    def execute(source, data, *, timeout):
        seen.update(source=source, data=data, timeout=timeout)
        return ProcessResult('completed', None, b'null', 1)
    run_case(suite, 'ci-broken', BASELINE, run_id='r1', execute=execute)
    assert seen['data'] == suite.input_for('ci-broken')
    assert seen['timeout'] == suite.case('ci-broken')['timeout_seconds'] <= MAX_TIMEOUT
    assert 'checks' not in json.dumps(seen['data']) and suite.sha256 not in json.dumps(seen['data'])


def test_result_ids_are_unique_and_bound_to_their_case(suite, in_process, tmp_path):
    results = [r.result for a in ADAPTERS.values()
               for r in run_suite(suite, a, tmp_path / a.config_id, run_id='same', execute=in_process)]
    assert len({r['result_id'] for r in results}) == len(results) == 12
    for result in results:
        saved = json.loads((tmp_path / result['configuration']['config_id'] / f"{result['case_id']}.json").read_text())
        assert saved == result
    results[0]['case_id'] = 'review-clean'
    with pytest.raises(SuiteError):
        suite.validate_result_binding(results[0])


def test_configuration_hash_follows_the_source(suite):
    run = replies('completed', None, b'null')
    first, second = (run_case(suite, 'ci-clean', Adapter('same-name', s), run_id='r1', execute=run).result
                     for s in ('a = 1', 'a = 2'))
    assert first['configuration']['config_sha256'] != second['configuration']['config_sha256']


def test_existing_results_are_never_overwritten(suite, in_process, tmp_path):
    (tmp_path / 'review-broken.json').write_text('earlier evidence')
    with pytest.raises(FileExistsError):
        run_suite(suite, BASELINE, tmp_path, execute=in_process)
    assert (tmp_path / 'review-broken.json').read_text() == 'earlier evidence'


@pytest.mark.parametrize('run_id', ['', 'A', '../x', 'a/b', 'a' * 33, 'a\n'])
def test_unsafe_run_ids_are_rejected(suite, run_id):
    with pytest.raises(ValueError):
        run_case(suite, 'ci-clean', BASELINE, run_id=run_id, execute=replies('completed', None))
