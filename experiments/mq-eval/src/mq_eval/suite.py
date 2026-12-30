"""Bounded fixture loading and semantic binding checks; no runtime imports."""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

_ID = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')
_SHA = re.compile(r'^[0-9a-f]{40}$')
_HASH = re.compile(r'^[0-9a-f]{64}$')
_VERSION = re.compile(r'^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')
_REPO = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')
TASKS = ('code-review', 'ci-debugging', 'docs-check')


class SuiteError(ValueError):
    """Invalid or unbound evidence; never a verifier PASS."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise SuiteError('duplicate JSON key')
        result[key] = value
    return result


def _constant(value):
    raise SuiteError('non-finite JSON number')


def decode(data: bytes) -> Any:
    try:
        return json.loads(data, object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, UnicodeError) as exc:
        raise SuiteError('invalid JSON') from exc


def exact(data, keys):
    if type(data) is not dict or set(data) != set(keys):
        raise SuiteError('unexpected or missing fields')


def timestamp(value):
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, AttributeError) as exc:
        raise SuiteError('invalid timestamp') from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise SuiteError('timestamp must be timezone aware')
    return result


def _matches(pattern, value):
    if type(value) is not str or pattern.fullmatch(value) is None:
        raise SuiteError('invalid identifier, version or hash')


def _positive(value):
    if type(value) is not int or value < 1:
        raise SuiteError('expected positive integer')


def _read(root: Path, relative: str) -> bytes:
    path = root / relative
    try:
        path.resolve().relative_to(root.resolve())
        if path.is_symlink() or path.stat().st_size > 1_000_000:
            raise SuiteError('unsafe or oversized artifact')
        return path.read_bytes()
    except (OSError, ValueError) as exc:
        raise SuiteError('artifact unavailable or outside fixture root') from exc


def _validate_key(key, case):
    common = {'case_id', 'task_class', 'target_commit'}
    ci = case['task_class'] == 'ci-debugging'
    exact(key, common | ({'checks', 'root_cause', 'allowed_patch_lines'} if ci else {'findings'}))
    if (key['case_id'] != case['case_id'] or key['task_class'] != case['task_class']
            or key['target_commit'] != case['target']['commit']):
        raise SuiteError('answer key belongs to a different case')
    if ci:
        _matches(_ID, key['root_cause'])
        if type(key['checks']) is not list or not 2 <= len(key['checks']) <= 100:
            raise SuiteError('missing CI reference checks')
        roles = set()
        for check in key['checks']:
            exact(check, {'stderr', 'expected', 'role'})
            if (type(check['stderr']) is not str or type(check['expected']) is not str
                    or check['role'] not in ('regression', 'control')):
                raise SuiteError('invalid CI reference check')
            roles.add(check['role'])
        if roles != {'regression', 'control'}:
            raise SuiteError('CI key needs regression and control checks')
        if type(key['allowed_patch_lines']) is not list:
            raise SuiteError('invalid patch boundary')
        for line in key['allowed_patch_lines']:
            _positive(line)
    else:
        if type(key['findings']) is not list or len(key['findings']) > 100:
            raise SuiteError('invalid finding key')
        ids = set()
        for finding in key['findings']:
            exact(finding, {'id', 'path', 'line_start', 'line_end', 'severity'})
            _matches(_ID, finding['id'])
            if (finding['id'] in ids or type(finding['path']) is not str
                    or finding['severity'] not in ('low', 'medium', 'high')):
                raise SuiteError('invalid or duplicate reference finding')
            ids.add(finding['id'])
            _positive(finding['line_start'])
            _positive(finding['line_end'])
            if finding['line_end'] < finding['line_start']:
                raise SuiteError('invalid reference range')


@dataclass(frozen=True)
class Suite:
    sha256: str
    _manifest: dict[str, Any]
    _inputs: dict[str, bytes]
    _keys: dict[str, bytes]

    @classmethod
    def load(cls, root: Path, *, expected_sha256: str | None = None) -> Suite:
        raw = _read(root, 'suites/core-v1/suite.json')
        if expected_sha256 is not None and digest(raw) != expected_sha256:
            raise SuiteError('suite hash differs from trusted reference')
        manifest = decode(raw)
        exact(manifest, {'schema', 'suite_id', 'suite_version', 'created_at', 'cases'})
        if manifest['schema'] != 'mq.eval-suite.v1':
            raise SuiteError('unsupported suite schema')
        _matches(_ID, manifest['suite_id'])
        _matches(_VERSION, manifest['suite_version'])
        timestamp(manifest['created_at'])
        if type(manifest['cases']) is not list or not 1 <= len(manifest['cases']) <= 200:
            raise SuiteError('invalid case collection')
        inputs, keys = {}, {}
        snapshot_bytes = _read(root, 'fixtures/source/pinned.json')
        snapshot = decode(snapshot_bytes)
        exact(snapshot, {'repo', 'commit', 'file_sha256', 'classifier', 'cli'})
        _matches(_REPO, snapshot['repo'])
        _matches(_SHA, snapshot['commit'])
        for case in manifest['cases']:
            exact(case, {'case_id', 'task_class', 'kind', 'target', 'answer_key', 'verifier', 'timeout_seconds'})
            case_id = case['case_id']
            _matches(_ID, case_id)
            if case_id in inputs:
                raise SuiteError('duplicate case_id')
            if case['task_class'] not in TASKS or case['kind'] not in ('positive', 'negative_control'):
                raise SuiteError('unsupported task class or case kind')
            _positive(case['timeout_seconds'])
            if case['timeout_seconds'] > 86400:
                raise SuiteError('timeout exceeds contract')
            target = case['target']
            exact(target, {'repo', 'commit', 'input_sha256'})
            _matches(_REPO, target['repo'])
            _matches(_SHA, target['commit'])
            _matches(_HASH, target['input_sha256'])
            exact(case['answer_key'], {'sha256', 'author'})
            _matches(_HASH, case['answer_key']['sha256'])
            author = case['answer_key']['author']
            exact(author, {'kind', 'id'})
            if author['kind'] not in ('script', 'human'):
                raise SuiteError('candidate/agent-authored answer key is not evidence')
            _matches(_ID, author['id'])
            exact(case['verifier'], {'id', 'version'})
            if case['verifier'] != {'id': case['task_class'], 'version': '1.0.0'}:
                raise SuiteError('unsupported verifier version')
            input_bytes = _read(root, f'fixtures/inputs/{case_id}.json')
            key_bytes = _read(root, f'fixtures/answer-keys/{case_id}.json')
            if (digest(input_bytes) != target['input_sha256']
                    or digest(key_bytes) != case['answer_key']['sha256']):
                raise SuiteError('input or answer key hash mismatch')
            data, key = decode(input_bytes), decode(key_bytes)
            exact(data, {'case_id', 'task_class', 'target', 'material', 'response_contract'})
            if (data['case_id'] != case_id or data['task_class'] != case['task_class']
                    or data['target'] != {'repo': target['repo'], 'commit': target['commit']}):
                raise SuiteError('input belongs to a different case or revision')
            if type(data['material']) is not dict or type(data['response_contract']) is not dict:
                raise SuiteError('invalid input material')
            provenance = data['material'].get('source_provenance')
            if (provenance != {'commit': target['commit'], 'snapshot_sha256': digest(snapshot_bytes)}
                    or snapshot['repo'] != target['repo'] or snapshot['commit'] != target['commit']):
                raise SuiteError('source snapshot does not match target')
            _validate_key(key, case)
            if case['kind'] == 'negative_control':
                if key.get('findings') or key.get('root_cause', 'none') != 'none' or key.get('allowed_patch_lines'):
                    raise SuiteError('negative control must require no repair or findings')
            inputs[case_id], keys[case_id] = input_bytes, key_bytes
        return cls(digest(raw), manifest, inputs, keys)

    @property
    def manifest(self):
        return deepcopy(self._manifest)

    def case(self, case_id):
        for case in self._manifest['cases']:
            if case['case_id'] == case_id:
                return deepcopy(case)
        raise SuiteError('unknown case_id')

    def input_for(self, case_id):
        self.case(case_id)
        return decode(self._inputs[case_id])

    def answer_key(self, case_id):
        """Trusted-verifier API only. Never pass the suite object to a candidate."""
        self.case(case_id)
        return decode(self._keys[case_id])

    def validate_result_binding(self, result):
        """Semantic join/chronology guards, not a result-schema validator/exporter."""
        try:
            case = self.case(result['case_id'])
            if (result['suite'] != {k: self._manifest[k] for k in ('suite_id', 'suite_version')} | {'suite_sha256': self.sha256}
                    or result['target'] != case['target']
                    or result['answer_key_sha256'] != case['answer_key']['sha256']
                    or result['verifier'] != case['verifier']):
                raise SuiteError('result does not bind to its case')
            run = result['run']
            if timestamp(run['finished_at']) < timestamp(run['started_at']):
                raise SuiteError('result finished before it started')
            if run['status'] != 'completed' and (result['verification']['status'] != 'UNAVAILABLE'
                                                or result['comparability']['valid'] is not False):
                raise SuiteError('incomplete run cannot claim verification or comparability')
        except (KeyError, TypeError) as exc:
            raise SuiteError('missing result binding') from exc
