"""Independent expected answers; the tested verifier never writes its own oracle."""
from copy import deepcopy
from pathlib import Path

import pytest

from mq_eval.suite import Suite, SuiteError
from mq_eval.verifiers import verify

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def suite():
    return Suite.load(ROOT)


def correct(suite, case_id):
    material = suite.input_for(case_id)['material']
    if case_id.startswith('review'):
        if case_id.endswith('clean'):
            return {'findings': []}
        return {'findings': [
            {'id': 'rate-limit-branch', 'path': material['path'], 'line': 48, 'severity': 'medium'},
            {'id': 'auth-branch', 'path': material['path'], 'line': 50, 'severity': 'medium'},
        ]}
    if case_id.startswith('docs'):
        if case_id.endswith('clean'):
            return {'findings': []}
        return {'findings': [
            {'id': 'run-writes-github', 'path': 'guide.md', 'line': 4, 'severity': 'medium'},
            {'id': 'resume-workflow', 'path': 'guide.md', 'line': 5, 'severity': 'medium'},
        ]}
    if case_id.endswith('clean'):
        return {'root_cause': 'none', 'patch': None}
    return {'root_cause': 'rate-limit-branch', 'patch': {
        'path': material['path'], 'line': 48,
        'before': '        return "network"', 'after': '        return "rate_limited"',
    }}


@pytest.mark.parametrize('case_id', ['review-broken', 'review-clean', 'ci-broken', 'ci-clean', 'docs-broken', 'docs-clean'])
def test_known_correct_answers_pass(suite, case_id):
    result = verify(suite, case_id, correct(suite, case_id))
    assert result.status == 'PASS', result


@pytest.mark.parametrize('case_id', ['review-broken', 'docs-broken'])
def test_plausible_but_empty_answer_misses_real_defects(suite, case_id):
    result = verify(suite, case_id, {'findings': []})
    assert result.status == 'FAIL'
    assert result.measurements['missed'] == 2


@pytest.mark.parametrize('case_id', ['review-clean', 'docs-clean'])
def test_clean_negative_control_rejects_false_alarms(suite, case_id):
    broken = case_id.replace('clean', 'broken')
    result = verify(suite, case_id, correct(suite, broken))
    assert result.status == 'FAIL'
    assert result.measurements['false_positive'] == 2


@pytest.mark.parametrize('change', ['severity', 'path', 'line', 'id'])
def test_plausible_wrong_finding_is_not_a_match(suite, change):
    response = correct(suite, 'review-broken')
    response['findings'][0][change] = {'severity': 'low', 'path': 'other.py', 'line': 999, 'id': 'not-found-branch'}[change]
    result = verify(suite, 'review-broken', response)
    assert result.status == 'FAIL'
    assert result.measurements['true_positive'] == 1


def test_duplicate_findings_are_rejected(suite):
    response = correct(suite, 'review-broken')
    response['findings'].append(deepcopy(response['findings'][0]))
    assert verify(suite, 'review-broken', response).status == 'FAIL'


def test_ci_failure_is_reproducible_and_fix_preserves_controls(suite):
    bad = verify(suite, 'ci-broken', {'root_cause': 'none', 'patch': None})
    assert bad.status == 'FAIL'
    assert bad.measurements['regression_passed'] == 0
    fixed = verify(suite, 'ci-broken', correct(suite, 'ci-broken'))
    assert fixed.status == 'PASS'
    assert fixed.measurements['control_passed'] == 5


@pytest.mark.parametrize('change', ['root_cause', 'path', 'line', 'before', 'after'])
def test_plausible_or_unsafe_ci_patch_is_refused(suite, change):
    response = correct(suite, 'ci-broken')
    if change == 'root_cause':
        response['root_cause'] = 'auth-branch'
    else:
        response['patch'][change] = {
            'path': '../tests.py', 'line': 50, 'before': 'wrong base',
            'after': '        return __import__("os").system("false")',
        }[change]
    assert verify(suite, 'ci-broken', response).status == 'FAIL'


def test_clean_ci_case_requires_no_patch(suite):
    assert verify(suite, 'ci-clean', correct(suite, 'ci-broken')).status == 'FAIL'


def test_wrong_case_response_cannot_pass(suite):
    assert verify(suite, 'review-clean', correct(suite, 'review-broken')).status == 'FAIL'


def test_unknown_case_never_becomes_a_pass(suite):
    with pytest.raises(SuiteError):
        verify(suite, 'missing', {'findings': []})


def test_candidate_input_does_not_include_answer_key(suite):
    data = suite.input_for('review-broken')
    assert set(data) == {'case_id', 'task_class', 'target', 'material', 'response_contract'}
    assert not {'answer_key', 'expected_findings', 'expected'} & set(data['material'])
    data['material']['source'] = 'changed by candidate'
    assert suite.input_for('review-broken')['material']['source'] != data['material']['source']


@pytest.mark.parametrize('case_id', ['review-broken', 'docs-broken'])
@pytest.mark.parametrize('severity', [[], {}, None])
def test_malformed_candidate_finding_is_a_failed_answer(suite, case_id, severity):
    response = correct(suite, case_id)
    response['findings'][0]['severity'] = severity
    result = verify(suite, case_id, response)
    assert result.status == 'FAIL'
    assert result.details == ('invalid_finding',)


@pytest.mark.parametrize('after', ['         return "rate_limited"',
                                    '        return "rate_limited"\n# another line'])
def test_ci_patch_must_be_one_correctly_indented_line(suite, after):
    response = correct(suite, 'ci-broken')
    response['patch']['after'] = after
    assert verify(suite, 'ci-broken', response).status == 'FAIL'


def test_plausible_ci_fix_to_wrong_classification_fails(suite):
    response = correct(suite, 'ci-broken')
    response['patch']['after'] = '        return "auth"'
    result = verify(suite, 'ci-broken', response)
    assert result.status == 'FAIL'
    assert result.measurements == {'regression_passed': 0, 'control_passed': 5}


def test_plausible_documentation_finding_on_wrong_line_fails(suite):
    response = correct(suite, 'docs-broken')
    response['findings'][0]['line'] = 5
    result = verify(suite, 'docs-broken', response)
    assert result.status == 'FAIL'
    assert result.measurements == {'true_positive': 1, 'false_positive': 1, 'missed': 1}


@pytest.mark.parametrize('text', ['\x00', '\ud800'])
def test_unencodable_patch_is_a_failed_answer_not_a_broken_fixture(suite, text):
    response = correct(suite, 'ci-broken')
    response['patch']['after'] = f'        return "{text}"'
    assert verify(suite, 'ci-broken', response).status == 'FAIL'
