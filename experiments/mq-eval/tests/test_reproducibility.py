"""Replay against committed bytes, without a checkout of the source repo."""
import runpy
import socket
import sys
from pathlib import Path

import pytest

from mq_eval.suite import Suite

ROOT = Path(__file__).resolve().parents[1]


def test_fixture_generator_reproduces_every_byte_without_git(monkeypatch, capsys):
    script = ROOT / 'tools/generate_fixtures.py'
    monkeypatch.setattr(sys, 'argv', [str(script), '--check'])
    for _ in range(2):
        runpy.run_path(str(script), run_name='__main__')
        assert capsys.readouterr().out == 'Fixture bytes match.\n'


def test_network_guard_is_active():
    with pytest.raises(AssertionError, match='external I/O'):
        socket.create_connection(('example.invalid', 443))


def test_experiment_has_no_mq_agent_runtime_dependency():
    Suite.load(ROOT)
    assert not any(name == 'mq_agent' or name.startswith('mq_agent.') for name in sys.modules)
