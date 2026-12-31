"""Copied into the candidate workspace; no suite, verifier or key imports."""
import json
from pathlib import Path
import resource
import runpy

resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))
resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
data = json.loads(Path('input.json').read_bytes())
runpy.run_path('adapter.py', init_globals={'data': data}, run_name='__main__')
