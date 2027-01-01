"""Exercise the actual OS boundary, not a monkeypatched permission check."""
import json
from pathlib import Path
import socket
import sys

import pytest

from mq_eval.sandbox import execute

pytestmark = [pytest.mark.sandbox, pytest.mark.skipif(sys.platform != 'darwin', reason='macOS sandbox backend required')]


def test_child_sees_only_input_and_clean_environment(monkeypatch):
    monkeypatch.setenv('MQ_EVAL_TEST_SECRET', 'must-not-reach-child')
    result = execute('import os,json\nprint(json.dumps({"input":data,"secret":os.getenv("MQ_EVAL_TEST_SECRET"),"files":sorted(os.listdir("."))}))', {'hello': 'world'})
    assert result.status == 'completed', result
    value = json.loads(result.stdout)
    assert value['input'] == {'hello': 'world'}
    assert value['secret'] is None
    assert value['files'] == ['adapter.py', 'input.json', 'worker.py']


def test_oracle_and_host_files_are_inaccessible(tmp_path):
    secret = tmp_path / 'answer-key.json'
    secret.write_text('oracle')
    source = f'import json\ntry:\n open({str(secret)!r}).read()\nexcept PermissionError:\n print("{{}}")\nelse:\n raise RuntimeError("oracle exposed")'
    result = execute(source, {})
    assert result.status == 'completed', result
    assert secret.read_text() == 'oracle'


def test_host_writes_are_denied(tmp_path):
    target = tmp_path / 'host.txt'
    target.write_text('unchanged')
    result = execute(f'open({str(target)!r}, "w").write("corrupted")', {})
    assert result.status == 'error'
    assert target.read_text() == 'unchanged'


def test_real_network_is_denied():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        source = f'import socket\nsocket.create_connection(("127.0.0.1",{port}),timeout=1)\nprint("{{}}")'
        assert execute(source, {}).status == 'error'
        listener.settimeout(0.1)
        with pytest.raises(TimeoutError):
            listener.accept()


def test_fork_is_denied():
    result = execute('import os\nos.fork()\nprint("{}")', {})
    assert result.status == 'error', result


def test_timeout_is_not_a_completed_answer():
    result = execute('import time\ntime.sleep(30)', {}, timeout=0.15)
    assert result.status == 'timeout'
    assert result.elapsed_ms < 3000


def test_excessive_output_is_bounded():
    result = execute('print("x" * 1000000)', {})
    assert result.status == 'error'
    assert len(result.stdout) <= 65536


def test_workspace_is_removed_after_exit():
    result = execute('import os,json\nprint(json.dumps(os.getcwd()))', {})
    assert result.status == 'completed', result
    assert not Path(json.loads(result.stdout)).exists()


def test_hard_resource_limits_cannot_be_raised():
    source = '''import json, resource
limits = [resource.getrlimit(kind)[1] for kind in (resource.RLIMIT_CPU, resource.RLIMIT_FSIZE, resource.RLIMIT_NOFILE)]
try:
    resource.setrlimit(resource.RLIMIT_CPU, (100,100))
except (ValueError, PermissionError):
    print(json.dumps(limits))
else:
    raise RuntimeError('CPU limit could be raised')
'''
    result = execute(source, {})
    assert result.status == 'completed', result
    assert json.loads(result.stdout) == [2, 65536, 32]


def test_cpu_limit_kills_busy_loop_before_wall_timeout():
    result = execute('while True: pass', {})
    assert result.status == 'error', result
    assert result.elapsed_ms < 4500


def test_interrupt_kills_child_and_removes_workspace(monkeypatch):
    import os
    from mq_eval import sandbox
    original = sandbox.subprocess.Popen
    captured = {}

    def launch(*args, **kwargs):
        child = original(*args, **kwargs)
        captured.update(pid=child.pid, workspace=kwargs['cwd'])
        wait = child.wait
        calls = 0

        def interrupted(*a, **k):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise KeyboardInterrupt
            return wait(*a, **k)

        child.wait = interrupted
        return child

    monkeypatch.setattr(sandbox.subprocess, 'Popen', launch)
    with pytest.raises(KeyboardInterrupt):
        execute('import time\ntime.sleep(30)', {})
    with pytest.raises(ProcessLookupError):
        os.kill(captured['pid'], 0)
    assert not captured['workspace'].exists()
