"""The real docs gate must reject a stale current release, not historical notes."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def docs_repo(tmp_path: Path) -> Path:
    files = [
        'VERSION', 'pyproject.toml', 'README.md', 'CHANGELOG.md', 'release-check.sh',
        '.mq/repo-contract.json', '.github/workflows/tests.yml',
        '.github/workflows/install-smoke.yml', 'scripts/check-docs-consistency.sh',
        'scripts/smoke-mqlaunch.sh', 'scripts/smoke-memory.sh', 'docs/index.html',
        'docs/COMMAND_SURFACE.md', 'docs/SEMANTIC_MEMORY.md', 'docs/ROADMAP.md',
        'docs/MQLAUNCH_INTEGRATION.md', 'docs/MQ_ECOSYSTEM.md',
    ]
    for name in files:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    readme = tmp_path / 'README.md'
    version = (tmp_path / 'VERSION').read_text().strip()
    readme.write_text(re.sub(r'^Current release is v[^\n]+', f'Current release is v{version}: current features.',
                            readme.read_text(), flags=re.MULTILINE))
    return tmp_path


def gate(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(['bash', str(repo / 'scripts/check-docs-consistency.sh')],
                          capture_output=True, text=True, timeout=15)


def test_current_claim_and_historical_notes_pass(docs_repo: Path) -> None:
    readme = docs_repo / 'README.md'
    readme.write_text(readme.read_text() + '\n## v1.36.0 status\nHistorical release notes.\n')
    result = gate(docs_repo)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('fault', ['stale', 'missing', 'conflicting', 'duplicate'])
def test_bad_current_release_claim_fails(docs_repo: Path, fault: str) -> None:
    readme = docs_repo / 'README.md'
    text = readme.read_text()
    claim = re.search(r'^Current release is v[^\n]+', text, re.MULTILINE)
    assert claim is not None
    if fault == 'stale':
        text = text.replace(claim[0], 'Current release is v0.0.0: obsolete.')
    elif fault == 'missing':
        text = text.replace(claim[0], '')
    else:
        text += '\n' + ('Current release is v0.0.0: conflicting.' if fault == 'conflicting' else claim[0]) + '\n'
    readme.write_text(text)
    result = gate(docs_repo)
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'README current-release claim' in result.stdout + result.stderr
