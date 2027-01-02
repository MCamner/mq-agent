"""Bounded subprocess transport; raw child output never leaves this process."""

from __future__ import annotations

import os
from pathlib import Path
import selectors
import signal
import subprocess
import tempfile
import time
import threading
from typing import Callable


def execute(
    command: list[str],
    cwd: Path,
    prompt: bytes,
    seconds: float,
    pulse: Callable[[], str | None],
    *,
    env: dict | None = None,
    max_output: int = 1024 * 1024,
    launched: Callable[[int], object] | None = None,
) -> tuple[str | None, int | None, bytes]:
    """Poll revocation and heartbeat; kill the owned process group on every exit."""
    started = time.monotonic()
    output = bytearray()
    size = 0
    reason = None
    with tempfile.TemporaryFile() as input_file:
        input_file.write(prompt)
        input_file.seek(0)
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdin=input_file,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
            close_fds=True,
            env=env,
        )
        expired = threading.Event()
        finished = threading.Event()
        kill_lock = threading.Lock()

        def expire() -> None:
            # Deadline enforcement must not wait for a blocked journal/heartbeat.
            with kill_lock:
                if not finished.is_set():
                    expired.set()
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

        timer = threading.Timer(max(0.001, seconds), expire)
        timer.daemon = True
        timer.start()
        try:
            if launched is not None:
                launched(process.pid)
            with selectors.DefaultSelector() as selector:
                assert process.stdout is not None and process.stderr is not None
                selector.register(process.stdout, selectors.EVENT_READ, True)
                selector.register(process.stderr, selectors.EVENT_READ, False)
                while selector.get_map() or process.poll() is None:
                    reason = pulse()
                    if expired.is_set():
                        reason = "timeout"
                    if reason is not None:
                        break
                    if time.monotonic() - started >= seconds:
                        reason = "timeout"
                        break
                    for key, _ in selector.select(timeout=0.1):
                        block = os.read(key.fd, 65536)
                        if not block:
                            selector.unregister(key.fileobj)
                            continue
                        size += len(block)
                        if size > max_output:
                            reason = "output_limit"
                            break
                        if key.data:
                            output.extend(block)
                    if reason is not None:
                        break
        finally:
            timer.cancel()
            with kill_lock:
                finished.set()
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.wait()
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()
    # The watchdog can fire as EOF drains the pipes, after the last loop pulse.
    if reason is None and expired.is_set():
        reason = "timeout"
    return reason, process.returncode, bytes(output)
