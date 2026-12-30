"""Reject corrupt evidence and ambiguous case/result joins before scoring."""
from copy import deepcopy
import json
from pathlib import Path
import shutil

import pytest

from mq_eval.suite import Suite, SuiteError, digest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'suites/core-v1/suite.json'


def write(path, data):
    path.write_text(json.dumps(data), encoding='utf-8')


@pytest.fixture
def evidence(tmp_path):
    for directory in ('fixtures', 'suites'):
        shutil.copytree(ROOT / directory, tmp_path / directory)
    return tmp_path


def edit_manifest(root, edit):
    path = root / MANIFEST
    data = json.loads(path.read_bytes())
    edit(data)
    write(path, data)


@pytest.mark.parametrize('edit, message', [
    (lambda d: d['cases'].append(deepcopy(d['cases'][0])), 'duplicate case_id'),
    (lambda d: d.update(schema='mq.eval-suite.v99'), 'unsupported suite schema'),
    (lambda d: d.update(suite_version='01.0.0'), 'invalid identifier'),
    (lambda d: d.update(created_at='2026-12-30'), 'timezone aware'),
    (lambda d: d['cases'][0]['target'].update(commit='ae70fb4'), 'invalid identifier'),
    (lambda d: d['cases'][0].update(case_id='../outside'), 'invalid identifier'),
    (lambda d: d['cases'][0].update(timeout_seconds=True), 'positive integer'),
    (lambda d: d['cases'][0]['verifier'].update(version='2.0.0'), 'unsupported verifier'),
    (lambda d: d['cases'][0]['answer_key']['author'].update(kind='agent'), 'agent-authored'),
    (lambda d: d['cases'][0].update(task_class=[]), 'unsupported task class'),
    (lambda d: d['cases'][0]['answer_key']['author'].update(kind=[]), 'agent-authored'),
])
def test_invalid_manifest_is_rejected(evidence, edit, message):
    edit_manifest(evidence, edit)
    with pytest.raises(SuiteError, match=message):
        Suite.load(evidence)


@pytest.mark.parametrize('relative', [
    'fixtures/inputs/review-broken.json',
    'fixtures/answer-keys/review-broken.json',
    'fixtures/source/pinned.json',
])
def test_changed_artifact_never_scores_with_old_hash(evidence, relative):
    path = evidence / relative
    path.write_bytes(path.read_bytes() + b'\n')
    with pytest.raises(SuiteError, match='hash mismatch|snapshot'):
        Suite.load(evidence)


@pytest.mark.parametrize('edit, message', [
    (lambda d: d.update(case_id='review-clean'), 'different case'),
    (lambda d: d.update(target_commit='0' * 40), 'different case'),
    (lambda d: d['findings'][0].update(line_end=1), 'reference range'),
    (lambda d: d['findings'][0].update(severity=[]), 'reference finding'),
    (lambda d: d['findings'].append(deepcopy(d['findings'][0])), 'duplicate reference'),
])
def test_rehashed_but_invalid_answer_key_is_rejected(evidence, edit, message):
    path = evidence / 'fixtures/answer-keys/review-broken.json'
    data = json.loads(path.read_bytes())
    edit(data)
    write(path, data)
    edit_manifest(evidence, lambda d: d['cases'][0]['answer_key'].update(sha256=digest(path.read_bytes())))
    with pytest.raises(SuiteError, match=message):
        Suite.load(evidence)


def test_negative_control_cannot_contain_planted_findings(evidence):
    edit_manifest(evidence, lambda d: d['cases'][0].update(kind='negative_control'))
    with pytest.raises(SuiteError, match='negative control'):
        Suite.load(evidence)


@pytest.mark.parametrize('raw', [b'{"schema":1,"schema":2}', b'{"value":NaN}'])
def test_ambiguous_json_is_rejected(evidence, raw):
    (evidence / MANIFEST).write_bytes(raw)
    with pytest.raises(SuiteError, match='invalid JSON'):
        Suite.load(evidence)


def test_artifact_symlink_is_rejected(evidence, tmp_path):
    path = evidence / 'fixtures/inputs/review-broken.json'
    replacement = tmp_path / 'replacement.json'
    replacement.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(replacement)
    with pytest.raises(SuiteError, match='artifact'):
        Suite.load(evidence)


def test_trusted_manifest_hash_is_checked(evidence):
    expected = Suite.load(evidence).sha256
    edit_manifest(evidence, lambda d: d.update(suite_id='renamed'))
    with pytest.raises(SuiteError, match='trusted reference'):
        Suite.load(evidence, expected_sha256=expected)


def result_for(suite, case_id='review-broken'):
    case = suite.case(case_id)
    return {
        'case_id': case_id,
        'suite': {'suite_id': 'core-v1', 'suite_version': '1.0.0', 'suite_sha256': suite.sha256},
        'target': case['target'], 'answer_key_sha256': case['answer_key']['sha256'],
        'verifier': case['verifier'],
        'run': {'status': 'completed', 'started_at': '2026-12-30T00:00:00Z',
                'finished_at': '2026-12-30T00:00:01Z'},
        'verification': {'status': 'PASS'}, 'comparability': {'valid': True},
    }


def test_result_binding_accepts_matching_evidence():
    suite = Suite.load(ROOT)
    for case in suite.manifest['cases']:
        suite.validate_result_binding(result_for(suite, case['case_id']))


@pytest.mark.parametrize('edit, message', [
    (lambda d: d.update(case_id='review-clean'), 'does not bind'),
    (lambda d: d.update(case_id='missing'), 'unknown case_id'),
    (lambda d: d['suite'].update(suite_sha256='0' * 64), 'does not bind'),
    (lambda d: d['suite'].update(suite_version='2.0.0'), 'does not bind'),
    (lambda d: d['target'].update(commit='0' * 40), 'does not bind'),
    (lambda d: d['target'].update(input_sha256='0' * 64), 'does not bind'),
    (lambda d: d.update(answer_key_sha256='0' * 64), 'does not bind'),
    (lambda d: d['verifier'].update(version='2.0.0'), 'does not bind'),
    (lambda d: d['run'].update(finished_at='2026-12-29T23:59:59Z'), 'before it started'),
    (lambda d: d['run'].update(finished_at='2026-12-30T00:00:01'), 'timezone aware'),
    (lambda d: d['run'].update(status='timeout'), 'incomplete run'),
    (lambda d: d['run'].update(status='error'), 'incomplete run'),
])
def test_result_binding_rejects_mismatches(edit, message):
    suite = Suite.load(ROOT)
    result = result_for(suite)
    edit(result)
    with pytest.raises(SuiteError, match=message):
        suite.validate_result_binding(result)


def test_unavailable_timeout_remains_distinct_from_failed_answer():
    suite = Suite.load(ROOT)
    result = result_for(suite)
    result['run']['status'] = 'timeout'
    result['verification']['status'] = 'UNAVAILABLE'
    result['comparability']['valid'] = False
    suite.validate_result_binding(result)


def test_invalid_source_snapshot_is_a_suite_error(evidence):
    snapshot = evidence / 'fixtures/source/pinned.json'
    write(snapshot, {'commit': 'missing-everything-else'})
    path = evidence / 'fixtures/inputs/review-broken.json'
    data = json.loads(path.read_bytes())
    data['material']['source_provenance']['snapshot_sha256'] = digest(snapshot.read_bytes())
    write(path, data)
    edit_manifest(evidence, lambda d: d['cases'][0]['target'].update(input_sha256=digest(path.read_bytes())))
    with pytest.raises(SuiteError, match='fields'):
        Suite.load(evidence)
