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


def test_mq_eval_suite_matches_canonical_owner_schema() -> None:
    configured = os.environ.get('MQ_EVAL_CANONICAL_ROOT')
    canonical = Path(configured) if configured else ROOT / '.canonical-contracts'
    if not canonical.exists() and configured is None:
        pytest.skip('set MQ_EVAL_CANONICAL_ROOT to an mqobsidian checkout')
    schema = json.loads((canonical / 'schemas/mq.eval-suite.v1.json').read_bytes())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    document = json.loads((EXPERIMENT / 'suites/core-v1/suite.json').read_bytes())
    validator.validate(document)
    # Prove this gate checks the owner contract rather than a permissive copy.
    document['cases'][0]['target']['commit'] = 'short-sha'
    assert list(validator.iter_errors(document))
