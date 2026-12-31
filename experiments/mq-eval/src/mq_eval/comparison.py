"""Pairwise comparison of two recorded runs, using the F3 verdict vocabulary.

Missing or mismatched evidence blocks the verdict. It never counts as better.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .suite import Suite, SuiteError, decode

_MAX_BYTES = 1_000_000


def load_results(directory: Path) -> list[dict[str, Any]]:
    paths = sorted(directory.glob('*.json'))
    if not paths:
        raise SuiteError('no result files')
    results = []
    for path in paths:
        if path.is_symlink() or path.stat().st_size > _MAX_BYTES:
            raise SuiteError('unsafe or oversized result')
        results.append(decode(path.read_bytes()))
    return results


def _policy(result: dict[str, Any]) -> list[str]:
    return [a['sha256'] for a in result['artifacts'] if a['kind'] == 'execution-policy']


def _check(result: Any) -> None:
    """Reject documents whose three facts contradict each other."""
    try:
        if result['schema'] != 'mq.eval-result.v1':
            raise SuiteError('unsupported result schema')
        run, verdict, valid = result['run']['status'], result['verification']['status'], result['comparability']['valid']
        if run not in ('completed', 'timeout', 'error') or verdict not in ('PASS', 'FAIL', 'SKIPPED', 'UNAVAILABLE'):
            raise SuiteError('unknown run or verification status')
        verified = verdict in ('PASS', 'FAIL')
        if (verified and run != 'completed') or type(valid) is not bool or (valid and not verified):
            raise SuiteError('result claims more than its run supports')
        if valid is bool(result['comparability']['blocked_reasons']):
            raise SuiteError('comparability contradicts its blocked reasons')
        if len(_policy(result)) != 1:
            raise SuiteError('result has no single execution policy')
        for part, field in (('configuration', 'config_sha256'), ('run', 'run_id'), ('suite', 'suite_sha256')):
            if type(result[part][field]) is not str:
                raise SuiteError('invalid result identity')
        if type(result['case_id']) is not str or type(result['result_id']) is not str:
            raise SuiteError('invalid result identity')
    except (KeyError, TypeError) as exc:
        raise SuiteError('malformed result') from exc


def _index(suite: Suite, results: list[dict[str, Any]], side: str) -> tuple[dict[str, dict[str, Any]], set[str]]:
    blocked, by_case = set(), {}
    for result in results:
        _check(result)
        if result['case_id'] in by_case:
            raise SuiteError(f'duplicate case_id in {side}')
        by_case[result['case_id']] = result
        if result['suite']['suite_sha256'] != suite.sha256:
            blocked.add('suite_mismatch')
        else:
            # Same suite: a wrong target, key or verifier is a corrupt document.
            suite.validate_result_binding(result)
    if len({(r['run']['run_id'], r['configuration']['config_sha256']) for r in results}) > 1:
        raise SuiteError(f'{side} mixes runs or configurations')
    return by_case, blocked


def compare(suite: Suite, baseline: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> dict[str, Any]:
    left, blocked = _index(suite, baseline, 'baseline')
    right, more = _index(suite, candidate, 'candidate')
    blocked |= more
    if {r['result_id'] for r in baseline} & {r['result_id'] for r in candidate}:
        blocked.add('same_run')
    expected = [case['case_id'] for case in suite.manifest['cases']]
    cases = []
    for case_id in sorted(set(expected) | set(left) | set(right), key=lambda c: (c not in expected, c)):
        before, after = left.get(case_id), right.get(case_id)
        reasons = []
        if before is None or after is None:
            reasons.append('case_missing')
        else:
            for reason, field in (('suite_mismatch', 'suite'), ('target_mismatch', 'target'),
                                  ('answer_key_mismatch', 'answer_key_sha256'),
                                  ('verifier_mismatch', 'verifier'),
                                  ('runtime_mismatch', 'runtime_fingerprint')):
                if before.get(field) != after.get(field):
                    reasons.append(reason)
            if _policy(before) != _policy(after):
                reasons.append('execution_policy_mismatch')
            for side, result in (('baseline', before), ('candidate', after)):
                if not result['comparability']['valid']:
                    reasons.append(f'{side}_not_verified')
        statuses = [r['verification']['status'] if r else None for r in (before, after)]
        outcome = ('blocked' if reasons else 'worse' if statuses == ['PASS', 'FAIL']
                   else 'better' if statuses == ['FAIL', 'PASS'] else 'unchanged')
        blocked.update(reasons)
        cases.append({'case_id': case_id, 'baseline': statuses[0], 'candidate': statuses[1],
                      'outcome': outcome, 'blocked_reasons': reasons})
    outcomes = {case['outcome'] for case in cases}
    verdict = ('BLOCKED' if blocked else
               'CONFLICTING_EVIDENCE' if {'better', 'worse'} <= outcomes else
               'CANDIDATE_WORSE' if 'worse' in outcomes else
               'CANDIDATE_BETTER' if 'better' in outcomes else 'NO_MATERIAL_DIFFERENCE')
    return {'verdict': verdict, 'valid': not blocked, 'blocked_reasons': sorted(blocked), 'cases': cases}
