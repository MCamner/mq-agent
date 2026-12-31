"""Fail-closed macOS Seatbelt boundary. No unsandboxed fallback."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

MAX_OUTPUT = 65536
BACKEND = 'macos-seatbelt-v1'
MAX_TIMEOUT = 60
# macOS rejects RLIMIT_DATA, RLIMIT_AS and RLIMIT_RSS, so memory is not bounded.
# The policy says so instead of claiming a limit that does not hold.
POLICY = {'backend': BACKEND, 'network': False, 'fork': False, 'cpu_seconds': 2,
          'memory_limit': None, 'output_bytes': MAX_OUTPUT, 'open_files': 32,
          'max_timeout_seconds': MAX_TIMEOUT}


@dataclass(frozen=True)
class ProcessResult:
    status: str
    reason: str | None
    stdout: bytes
    elapsed_ms: float


def available() -> bool:
    return sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').is_file()


def interpreter() -> Path:
    # Framework Python's bin/python is a launcher that spawns Python.app.
    # Start that executable directly so no fork permission is needed.
    framework = Path(sys.base_prefix) / 'Resources/Python.app/Contents/MacOS/Python'
    return framework.resolve() if framework.is_file() else Path(sys.executable).resolve()


def profile(workspace: Path) -> str:
    """Only interpreter/system libraries and this case's workspace are readable."""
    python = interpreter()
    runtime = Path(sys.base_prefix).resolve()
    quote = json.dumps
    return '\n'.join([
        '(version 1)', '(deny default)',
        '(allow sysctl-read)',
        '(allow file-read-metadata)',
        '(allow file-read* (subpath "/System") (subpath "/usr/lib") '
        f'(subpath {quote(str(runtime))}) (subpath {quote(str(workspace))}) '
        '(literal "/") (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random"))',
        f'(allow file-write* (subpath {quote(str(workspace))}) (literal "/dev/null"))',
        f'(allow process-exec (literal {quote(str(python))}))',
    ])


def execute(source: str, data: dict, *, timeout: float = 5) -> ProcessResult:
    if not available():
        return ProcessResult('error', 'sandbox_unavailable', b'', 0)
    if not 0 < timeout <= MAX_TIMEOUT:
        raise ValueError(f'timeout must be in (0, {MAX_TIMEOUT}] seconds')
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='mq-eval-') as name:
        workspace = Path(name).resolve()
        (workspace / 'input.json').write_text(json.dumps(data), encoding='utf-8')
        (workspace / 'adapter.py').write_text(source, encoding='utf-8')
        (workspace / 'worker.py').write_bytes(Path(__file__).with_name('worker.py').read_bytes())
        env = {'HOME': str(workspace), 'TMPDIR': str(workspace), 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
            try:
                child = subprocess.Popen(
                    ['/usr/bin/sandbox-exec', '-p', profile(workspace),
                     str(interpreter()), '-I', '-S', '-B', 'worker.py'],
                    cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                    stdout=output, stderr=errors, start_new_session=True, close_fds=True,
                )
            except OSError:
                return ProcessResult('error', 'sandbox_launch_error', b'', (time.monotonic() - start) * 1000)
            status, reason = 'completed', None
            try:
                child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                status, reason = 'timeout', 'run_incomplete'
            finally:
                # Kill the whole session even on timeout/interruption; never leave candidates.
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
            output.seek(0)
            stdout = output.read(MAX_OUTPUT + 1)
            if status == 'completed' and (child.returncode != 0 or len(stdout) >= MAX_OUTPUT):
                status, reason = 'error', 'candidate_error'
            return ProcessResult(status, reason, stdout[:MAX_OUTPUT], (time.monotonic() - start) * 1000)
