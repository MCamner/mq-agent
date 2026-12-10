"""scripts/follow-up-gh-shim.sh: counts the follow-up pilot's GitHub calls.

The shim is copied (or linked) as `gh` into a directory placed first on the
scheduler's PATH. It logs one line per call *before* the call, then execs the
real `gh`, so stdout, stderr and the exit code are the real gh's own and a call
killed by mq-agent's timeout is still logged. It finds the real `gh` outside
its own directory, so the pilot can prove "all GET, at most N per observation".
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHIM = ROOT / "scripts" / "follow-up-gh-shim.sh"

REAL = """#!/bin/sh
echo "real-out $*"
echo "real-err" >&2
case "$*" in *fail*) exit 4 ;; esac
exit 0
"""


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    real = real_dir / "gh"
    real.write_text(REAL)
    real.chmod(0o755)
    shim_dir = tmp_path / "shim"
    shim_dir.mkdir()
    (shim_dir / "gh").symlink_to(SHIM)
    return {
        "PATH": f"{shim_dir}:{real_dir}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "MQ_FOLLOW_UP_GH_LOG": str(tmp_path / "logs" / "gh-calls.log"),
    }


def run(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], env=env, capture_output=True, text=True, check=False)


def log_lines(env: dict[str, str]) -> list[list[str]]:
    text = Path(env["MQ_FOLLOW_UP_GH_LOG"]).read_text()
    return [line.split("\t") for line in text.splitlines()]


def test_passes_output_and_exit_code_through_unchanged(env):
    ok = run(env, "api", "repos/o/r/pulls/7")
    assert ok.returncode == 0
    assert ok.stdout == "real-out api repos/o/r/pulls/7\n"
    assert ok.stderr == "real-err\n"
    bad = run(env, "api", "repos/o/r/fail")
    assert bad.returncode == 4


def test_logs_caller_method_and_path_per_call(env):
    run(env, "api", "-H", "Accept: application/vnd.github+json", "repos/o/r/pulls/7")
    run(env, "api", "repos/o/r/fail")
    lines = log_lines(env)
    assert [line[2:] for line in lines] == [
        ["GET", "repos/o/r/pulls/7"],
        ["GET", "repos/o/r/fail"],
    ]
    # Column 2 is the caller (the `mq-agent follow-up run` process), which
    # groups the calls of one run.
    assert {line[1] for line in lines} == {str(os.getpid())}
    assert stat.S_IMODE(Path(env["MQ_FOLLOW_UP_GH_LOG"]).stat().st_mode) == 0o600


@pytest.mark.parametrize(
    ("args", "method"),
    [
        (["api", "-X", "POST", "repos/o/r/merges"], "POST"),
        (["api", "--method=PUT", "repos/o/r/pulls/7/merge"], "PUT"),
        (["api", "repos/o/r/issues", "-f", "title=x"], "POST"),
        (["api", "repos/o/r/issues", "--input", "body.json"], "POST"),
        (["api", "-X", "GET", "repos/o/r", "-f", "q=x"], "GET"),
    ],
)
def test_any_write_is_visible_as_its_method(env, args, method):
    run(env, *args)
    assert log_lines(env)[0][2] == method


def test_non_api_commands_are_logged_as_commands(env):
    run(env, "auth", "status")
    assert log_lines(env)[0][2:4] == ["CMD", "auth"]


def test_missing_real_gh_exits_127_with_a_hint(env, tmp_path):
    result = run(dict(env, MQ_REAL_GH=str(tmp_path / "nowhere" / "gh")), "api", "x")
    assert result.returncode == 127
    assert "real gh not found" in result.stderr
    assert not Path(env["MQ_FOLLOW_UP_GH_LOG"]).exists()


def test_skips_its_own_directory_when_searching_path(env, tmp_path):
    # The shim's directory is first on PATH; the call still reaches the real gh.
    assert run(env, "api", "x").stdout == "real-out api x\n"


def test_explicit_real_gh_wins(env, tmp_path):
    other = tmp_path / "other-gh"
    other.write_text('#!/bin/sh\necho "other $*"\n')
    other.chmod(0o755)
    result = run(dict(env, MQ_REAL_GH=str(other)), "api", "x")
    assert result.stdout == "other api x\n"


def test_shim_never_calls_itself(env, tmp_path):
    loop = dict(env, MQ_REAL_GH=str(tmp_path / "shim" / "gh"))
    result = run(loop, "api", "x")
    assert result.returncode == 127
    assert "refusing" in result.stderr


def test_unwritable_log_does_not_change_the_call(env, tmp_path):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    blocked.chmod(0o500)
    try:
        result = run(dict(env, MQ_FOLLOW_UP_GH_LOG=str(blocked / "x" / "gh.log")), "api", "p")
    finally:
        blocked.chmod(0o700)
    assert result.returncode == 0
    assert result.stdout == "real-out api p\n"
    assert os.geteuid() == 0 or "warning" in result.stderr


def test_a_call_killed_by_a_timeout_is_still_logged(env, tmp_path):
    slow = tmp_path / "slow-gh"
    slow.write_text("#!/bin/sh\nsleep 5\n")
    slow.chmod(0o755)
    with pytest.raises(subprocess.TimeoutExpired):
        subprocess.run(["gh", "api", "repos/o/r/slow"], env=dict(env, MQ_REAL_GH=str(slow)),
                       capture_output=True, text=True, timeout=1, check=False)
    assert [line[2:] for line in log_lines(env)] == [["GET", "repos/o/r/slow"]]


def test_works_as_a_copy_and_refuses_a_copy_of_itself(env, tmp_path):
    copy_dir = tmp_path / "copy"
    copy_dir.mkdir()
    copy = copy_dir / "gh"
    copy.write_bytes(SHIM.read_bytes())
    copy.chmod(0o755)
    as_copy = dict(env, PATH=f"{copy_dir}:{tmp_path / 'real'}:/usr/bin:/bin")
    assert run(as_copy, "api", "x").stdout == "real-out api x\n"
    other = tmp_path / "other-copy"
    other.write_bytes(SHIM.read_bytes())
    other.chmod(0o755)
    looped = run(dict(as_copy, MQ_REAL_GH=str(other)), "api", "x")
    assert looped.returncode == 127 and "refusing" in looped.stderr
