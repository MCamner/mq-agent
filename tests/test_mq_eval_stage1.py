"""Keep the opt-in experiment covered by the normal root CI/release tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / 'experiments/mq-eval'


def test_mq_eval_verifiers_offline(tmp_path: Path) -> None:
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '-c', 'pyproject.toml', 'tests', '-q',
         '-p', 'no:cacheprovider', '--basetemp', str(tmp_path / 'eval')],
        cwd=EXPERIMENT, env=env, text=True, capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _canonical_validator(name: str) -> Draft202012Validator:
    configured = os.environ.get('MQ_EVAL_CANONICAL_ROOT')
    canonical = Path(configured) if configured else ROOT / '.canonical-contracts'
    if not canonical.exists() and configured is None:
        pytest.skip('set MQ_EVAL_CANONICAL_ROOT to an mqobsidian checkout')
    schema = json.loads((canonical / f'schemas/{name}.json').read_bytes())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def test_mq_eval_suite_matches_canonical_owner_schema() -> None:
    validator = _canonical_validator('mq.eval-suite.v1')
    document = json.loads((EXPERIMENT / 'suites/core-v1/suite.json').read_bytes())
    validator.validate(document)
    # Prove this gate checks the owner contract rather than a permissive copy.
    document['cases'][0]['target']['commit'] = 'short-sha'
    assert list(validator.iter_errors(document))


# (process status, reason, stdout, expected verification) for the review-clean case.
_OUTCOMES = [
    ('completed', None, '{"findings": []}', 'PASS'),
    ('completed', None, 'not json', 'FAIL'),
    ('timeout', 'run_incomplete', '', 'UNAVAILABLE'),
    ('error', 'candidate_error', '', 'UNAVAILABLE'),
    ('error', 'sandbox_unavailable', '', 'UNAVAILABLE'),
]
_EXPORT = """
import json, sys
from pathlib import Path
from mq_eval.adapters import ADAPTERS
from mq_eval.runner import run_case
from mq_eval.sandbox import ProcessResult
from mq_eval.suite import Suite
suite = Suite.load(Path('.'))
print(json.dumps([run_case(suite, 'review-clean', ADAPTERS['baseline'], run_id='contract',
    execute=lambda source, data, *, timeout, o=o: ProcessResult(o[0], o[1], o[2].encode(), 1.5)).result
    for o in json.loads(sys.argv[1])]))
"""


def test_mq_eval_results_match_canonical_owner_schema() -> None:
    validator = _canonical_validator('mq.eval-result.v1')
    run = subprocess.run([sys.executable, '-c', _EXPORT, json.dumps(_OUTCOMES)], cwd=EXPERIMENT, text=True,
                         capture_output=True, timeout=30, env={**os.environ, 'PYTHONPATH': 'src', 'PYTHONDONTWRITEBYTECODE': '1'})
    assert run.returncode == 0, run.stderr
    results = json.loads(run.stdout)
    assert [r['verification']['status'] for r in results] == [o[3] for o in _OUTCOMES]
    for result in results:
        validator.validate(result)
    # The owner contract itself refuses a verdict from a run that timed out.
    results[2]['verification'] = {'status': 'PASS', 'reason': None}
    assert list(validator.iter_errors(results[2]))


@pytest.mark.skipif(sys.platform != 'darwin', reason='macOS sandbox backend required')
def test_mq_eval_sandboxed_results_match_canonical_owner_schema(tmp_path: Path) -> None:
    validator = _canonical_validator('mq.eval-result.v1')
    env = {**os.environ, 'PYTHONPATH': 'src', 'PYTHONDONTWRITEBYTECODE': '1'}
    for adapter, exit_code in (('baseline', 0), ('regression', 1)):
        out = tmp_path / adapter
        run = subprocess.run([sys.executable, '-m', 'mq_eval.cli', 'run', '--adapter', adapter, '--out', str(out)],
                             cwd=EXPERIMENT, env=env, text=True, capture_output=True, timeout=60)
        assert run.returncode == exit_code, run.stdout + run.stderr
        results = [json.loads(path.read_bytes()) for path in sorted(out.glob('*.json'))]
        assert len(results) == 6
        for result in results:
            assert result['run']['status'] == 'completed'
            validator.validate(result)
