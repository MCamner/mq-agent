"""Unmarked tests require neither network access nor child processes."""
import contextlib
import io
import socket
import subprocess

import pytest

from mq_eval.sandbox import ProcessResult


@pytest.fixture(autouse=True)
def offline(monkeypatch, request):
    if request.node.get_closest_marker("sandbox"):
        return
    def refuse(*args, **kwargs):
        raise AssertionError('offline verifier tests attempted external I/O')

    monkeypatch.setattr(socket, 'create_connection', refuse)
    monkeypatch.setattr(socket, 'getaddrinfo', refuse)
    monkeypatch.setattr(socket.socket, 'connect', refuse)
    monkeypatch.setattr(socket.socket, 'connect_ex', refuse)
    monkeypatch.setattr(subprocess, 'Popen', refuse)


@pytest.fixture
def in_process():
    """Run the repository's own adapters without a sandbox, so that runner and
    comparison logic is also tested where the macOS backend does not exist."""
    def execute(source, data, *, timeout):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exec(compile(source, 'adapter.py', 'exec'), {'data': data})  # trusted source only
        return ProcessResult('completed', None, output.getvalue().encode(), 1.0)
    return execute
