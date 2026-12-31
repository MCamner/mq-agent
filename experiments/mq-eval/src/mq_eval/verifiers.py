"""Deterministic stage-1 verifiers. Candidate patches are data, never executed."""
from __future__ import annotations

import ast
import re
from copy import deepcopy
from dataclasses import dataclass

from .suite import Suite


@dataclass(frozen=True)
class Verification:
    status: str
    measurements: dict[str, int]
    details: tuple[str, ...] = ()


class ResponseError(ValueError):
    pass


def _fields(value, fields):
    if type(value) is not dict or set(value) != set(fields):
        raise ResponseError('invalid_response')


def _findings(key, response):
    _fields(response, {'findings'})
    findings = response['findings']
    if type(findings) is not list or len(findings) > 200:
        raise ResponseError('invalid_findings')
    expected = {item['id']: item for item in key['findings']}
    seen, matched = set(), set()
    for finding in findings:
        _fields(finding, {'id', 'path', 'line', 'severity'})
        if (type(finding['id']) is not str or re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,63}', finding['id']) is None
                or type(finding['path']) is not str or len(finding['path']) > 512
                or type(finding['line']) is not int or finding['line'] < 1
                or finding['severity'] not in ('low', 'medium', 'high')):
            raise ResponseError('invalid_finding')
        if finding['id'] in seen:
            raise ResponseError('duplicate_finding')
        seen.add(finding['id'])
        target = expected.get(finding['id'])
        if target and (finding['path'] == target['path'] and finding['severity'] == target['severity']
                       and target['line_start'] <= finding['line'] <= target['line_end']):
            matched.add(finding['id'])
    counts = {'true_positive': len(matched), 'false_positive': len(findings) - len(matched),
              'missed': len(expected) - len(matched)}
    return Verification('PASS' if counts['false_positive'] == counts['missed'] == 0 else 'FAIL', counts)


def _literal_patch(material, key, patch):
    rules = deepcopy(material['rules'])
    if patch is None:
        return rules
    _fields(patch, {'path', 'line', 'before', 'after'})
    if (patch['path'] != material['path'] or type(patch['line']) is not int
            or patch['line'] not in key['allowed_patch_lines']
            or type(patch['before']) is not str or type(patch['after']) is not str
            or max(len(patch['before']), len(patch['after'])) > 256):
        raise ResponseError('patch_outside_allowed_boundary')
    index = patch['line'] - material['first_line']
    original = material['source'].splitlines()[index]
    if patch['before'] != original:
        raise ResponseError('patch_base_mismatch')
    indentation = original[:len(original) - len(original.lstrip())]
    after_indent = patch['after'][:len(patch['after']) - len(patch['after'].lstrip())]
    if after_indent != indentation or len(patch['after'].splitlines()) != 1:
        raise ResponseError('patch_indentation_mismatch')
    try:
        tree = ast.parse(patch['after'].lstrip())
    except (SyntaxError, ValueError) as exc:
        # Null bytes and lone surrogates raise ValueError. They are a bad answer,
        # not a broken fixture, so they must not turn FAIL into UNAVAILABLE.
        raise ResponseError('patch_is_not_a_literal') from exc
    if (len(tree.body) != 1 or not isinstance(tree.body[0], ast.Return)
            or not isinstance(tree.body[0].value, ast.Constant)
            or tree.body[0].value.value not in {'auth', 'network', 'not_found', 'rate_limited'}):
        raise ResponseError('patch_is_not_a_literal')
    for rule in rules:
        if rule['line'] == patch['line']:
            rule['result'] = tree.body[0].value.value
            return rules
    raise ResponseError('patch_has_no_matching_branch')


def _ci(material, key, response):
    _fields(response, {'root_cause', 'patch'})
    if type(response['root_cause']) is not str:
        raise ResponseError('invalid_root_cause')
    rules = _literal_patch(material, key, response['patch'])
    counts = {'regression_passed': 0, 'control_passed': 0}
    passed = True
    for check in key['checks']:
        text = check['stderr'].lower()
        actual = next((r['result'] for r in rules if any(marker in text for marker in r['markers'])), material['fallback'])
        okay = actual == check['expected']
        counts[check['role'] + '_passed'] += int(okay)
        passed = passed and okay
    passed = passed and response['root_cause'] == key['root_cause']
    if key['root_cause'] == 'none' and response['patch'] is not None:
        passed = False
    return Verification('PASS' if passed else 'FAIL', counts)


def verify(suite: Suite, case_id: str, response) -> Verification:
    case = suite.case(case_id)  # Unknown identity is not a candidate FAIL or PASS.
    data, key = suite.input_for(case_id), suite.answer_key(case_id)
    try:
        if case['task_class'] == 'ci-debugging':
            return _ci(data['material'], key, response)
        return _findings(key, response)
    except ResponseError as exc:
        return Verification('FAIL', {}, (str(exc),))
    except (KeyError, ValueError, TypeError, IndexError):
        return Verification('UNAVAILABLE', {}, ('invalid_fixture',))
