"""Run one adapter over a suite and record mq.eval-result.v1 documents.

Run status, verification and comparability are decided separately. Only a run
that completed is verified, and only a verified run can be compared.
"""
from __future__ import annotations

import json
import platform
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import __version__, sandbox
from .adapters import Adapter
from .suite import Suite, SuiteError, decode, digest
from .verifiers import Verification, verify

_RUN_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,31}')
LIMITATIONS = [
    'Six synthetic cases with script-generated answer keys; not a measure of agent or model quality.',
    'Memory use is not limited by the macOS sandbox backend.',
    'Wall time is a single observation and varies between runs.',
]


@dataclass(frozen=True)
class CaseRun:
    result: dict[str, Any]
    details: tuple[str, ...]


def canonical_digest(value: Any) -> str:
    return digest(json.dumps(value, sort_keys=True, separators=(',', ':')).encode())


def execution_policy() -> dict[str, Any]:
    """Everything outside the adapter that both sides of a comparison must share."""
    return {**sandbox.POLICY, 'python': platform.python_version(), 'machine': platform.machine()}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse(stdout: bytes) -> Any:
    """Unreadable output is a wrong answer from a completed run, not a run error."""
    try:
        return decode(stdout)
    except (SuiteError, RecursionError):
        return None


def _count(name: str, value: float, unit: str) -> dict[str, Any]:
    return {'name': name, 'status': 'measured', 'value': value, 'unit': unit, 'reason': None}


def _absent(name: str, unit: str, reason: str) -> dict[str, Any]:
    return {'name': name, 'status': 'unavailable', 'value': None, 'unit': unit, 'reason': reason}


def run_case(suite: Suite, case_id: str, adapter: Adapter, *, run_id: str,
             execute: Callable[..., sandbox.ProcessResult] = sandbox.execute) -> CaseRun:
    if _RUN_ID.fullmatch(run_id) is None:
        raise ValueError('run_id must be 1-32 lowercase letters, digits or hyphens')
    case, manifest = suite.case(case_id), suite.manifest
    config_sha256 = digest(adapter.source.encode())
    started_at = _now()
    process = execute(adapter.source, suite.input_for(case_id),
                      timeout=min(case['timeout_seconds'], sandbox.MAX_TIMEOUT))
    finished_at = _now()

    verification, details = {'status': 'UNAVAILABLE', 'reason': 'run_incomplete'}, ()
    blocked = ['run_incomplete']
    outcome = Verification('UNAVAILABLE', {})
    artifacts = [{'kind': 'execution-policy', 'sha256': canonical_digest(execution_policy())}]
    if process.status == 'completed':
        artifacts.append({'kind': 'candidate-response', 'sha256': digest(process.stdout)})
        outcome = verify(suite, case_id, _parse(process.stdout))
        details = outcome.details
        if outcome.status in ('PASS', 'FAIL'):
            verification, blocked = {'status': outcome.status, 'reason': None}, []
        else:
            verification, blocked = {'status': 'UNAVAILABLE', 'reason': 'verifier_error'}, ['verifier_error']
    elif process.reason and process.reason not in blocked:
        blocked.append(process.reason)
        details = (process.reason,)

    result = {
        'schema': 'mq.eval-result.v1',
        'result_id': f'{run_id}.{case_id}.{config_sha256[:12]}',
        'suite': {'suite_id': manifest['suite_id'], 'suite_version': manifest['suite_version'],
                  'suite_sha256': suite.sha256},
        'case_id': case_id,
        'target': case['target'],
        'answer_key_sha256': case['answer_key']['sha256'],
        'configuration': {'config_id': adapter.config_id, 'config_sha256': config_sha256},
        'verifier': case['verifier'],
        # The experiment carries no build commit, so it claims a partial identity.
        'runtime_fingerprint': {'component': 'mq-eval', 'version': __version__,
                                'commit': None, 'identity_quality': 'partial'},
        'run': {'run_id': run_id, 'status': process.status,
                'started_at': started_at, 'finished_at': finished_at},
        'verification': verification,
        'comparability': {'valid': not blocked, 'blocked_reasons': blocked},
        'measurements': [
            _count('wall-time', round(process.elapsed_ms, 3), 'ms'),
            *(_count(name.replace('_', '-'), value, 'count') for name, value in outcome.measurements.items()),
            _absent('tokens', 'tokens', 'not_reported_by_adapter'),
            _absent('cost', 'USD', 'not_reported_by_adapter'),
        ],
        'artifacts': artifacts,
        'limitations': list(LIMITATIONS),
        'recorded_at': _now(),
    }
    suite.validate_result_binding(result)
    return CaseRun(result, details)


def run_suite(suite: Suite, adapter: Adapter, out: Path, *, run_id: str | None = None,
              execute: Callable[..., sandbox.ProcessResult] = sandbox.execute) -> list[CaseRun]:
    """Write one file per case as it finishes. An existing directory is never reused."""
    run_id = run_id or uuid.uuid4().hex
    out.mkdir(parents=True)
    runs = []
    for case in suite.manifest['cases']:
        run = run_case(suite, case['case_id'], adapter, run_id=run_id, execute=execute)
        text = json.dumps(run.result, indent=2, sort_keys=True) + '\n'
        with (out / f"{case['case_id']}.json").open('x', encoding='utf-8') as handle:
            handle.write(text)
        runs.append(run)
    return runs
