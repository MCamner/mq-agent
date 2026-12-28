"""Exercise `mq-agent codegraph` through the public CLI with a scripted CodeGraph."""
from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import Result
from typer.testing import CliRunner

from mq_agent.main import app

runner = CliRunner()

# Shapes copied from CodeGraph 1.6.2. It exits 0 for a miss and for a missing
# index, and answers an unknown name with the closest symbol it has.
HIT = """**render** (function)

**Location:** src/pack.py:3
**Signature:** `() -> int`

```python
3	def render() -> int:
4	    return 1
```
"""
FUZZY = "**RENDERER** (variable)\n\n**Location:** src/pack.py:1\n"
ELSEWHERE = "**render** (function)\n\n**Location:** src/other.py:9\n"
MISS = 'Symbol "render" not found in the codebase\n'
CLEAN_STATUS: dict[str, Any] = {
    "initialized": True,
    "pendingChanges": {"added": 0, "modified": 0, "removed": 0},
    "worktreeMismatch": None,
}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "demo-repo"
    (root / "src").mkdir(parents=True)
    (root / "src/pack.py").write_text("\n".join(f"# line {n}" for n in range(1, 41)) + "\n")
    (root / "src/tool.sh").write_text("log() { :; }\nlog hi\n")
    (root / "notes.md").write_text("text\n")
    return root


@pytest.fixture
def codegraph(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Install a fake `codegraph` that prints a chosen node output and status."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    def install(node: str, status: dict[str, Any] | None = None) -> None:
        (tmp_path / "node.txt").write_text(node)
        (tmp_path / "status.json").write_text(json.dumps(status or CLEAN_STATUS))
        script = bin_dir / "codegraph"
        script.write_text(
            f"#!{sys.executable}\n"
            "import pathlib, sys\n"
            f"base = pathlib.Path({str(tmp_path)!r})\n"
            "name = 'status.json' if sys.argv[1] == 'status' else 'node.txt'\n"
            "sys.stdout.write((base / name).read_text())\n"
        )
        script.chmod(script.stat().st_mode | stat.S_IXUSR)

    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return install


def measure(repo: Path, *extra: str, baseline: str = "src/pack.py") -> Result:
    return runner.invoke(
        app,
        ["codegraph", "measure", "trace render", "--repo", str(repo),
         "--symbol", "render", "--baseline", baseline, *extra],
    )


def record_of(result: Result) -> dict[str, Any]:
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["schema"] == "codegraph-measurement.v1"
    return payload["measurements"][0]


def test_hit_counts_both_sides_and_claims_nothing_without_tests(repo, codegraph):
    codegraph(HIT)
    record = record_of(measure(repo))
    assert record["measured"] == {
        "codegraph_lines": len(HIT.splitlines()), "baseline_lines": 40, "source_reads": 0,
    }
    assert record["task_type"] == "python"
    assert record["repos"] == ["demo-repo"]
    assert record["returned_symbols"] == ["render"]
    assert record["inferred"]["reduction_pct"] == 77.5
    assert record["verification"]["result"] == "not-run"
    assert record["fallback"]["used"] is False
    assert record["correctness_claimed"] is False


@pytest.mark.parametrize("output", [MISS, FUZZY, ELSEWHERE])
def test_anything_but_the_symbol_in_a_baseline_file_is_a_miss(repo, codegraph, output):
    codegraph(output)
    record = record_of(measure(repo, "--verify-command", f"{Path(sys.executable).name} -c pass"))
    assert record["measured"]["codegraph_lines"] == 0
    assert record["measured"]["source_reads"] == 1
    assert record["returned_symbols"] == []
    assert record["inferred"]["reduction_pct"] is None
    assert record["fallback"]["used"] is True and record["fallback"]["reason"]
    assert record["correctness_claimed"] is False


@pytest.mark.parametrize(("code", "expected"), [("pass", "pass"), ("raise SystemExit(3)", "fail")])
def test_correctness_follows_the_verification_command(repo, codegraph, code, expected):
    codegraph(HIT)
    command = f"{Path(sys.executable).name} -c '{code}'"
    record = record_of(measure(repo, "--verify-command", command))
    assert record["verification"] == {"command": command, "result": expected}
    assert record["correctness_claimed"] is (expected == "pass")


def test_shell_baseline_is_recorded_as_unsupported_shell(repo, codegraph):
    codegraph(MISS)
    assert record_of(measure(repo, baseline="src/tool.sh"))["task_type"] == "unsupported-shell"


@pytest.mark.parametrize(
    ("status", "message"),
    [
        ({"initialized": False}, "index"),
        ({**CLEAN_STATUS, "pendingChanges": {"added": 0, "modified": 2, "removed": 0}}, "stale"),
        ({**CLEAN_STATUS, "worktreeMismatch": {"indexRoot": "elsewhere"}}, "worktree"),
    ],
)
def test_an_unusable_index_stops_the_measurement(repo, codegraph, status, message):
    codegraph(HIT, status)
    result = measure(repo)
    assert result.exit_code == 1
    assert message in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("baseline", ["missing.py", "../outside.py", "notes.md"])
def test_unusable_baseline_is_rejected(repo, codegraph, baseline):
    codegraph(HIT)
    (repo.parent / "outside.py").write_text("x = 1\n")
    result = measure(repo, baseline=baseline)
    assert result.exit_code == 1
    assert baseline in result.stderr


def test_private_path_is_refused_before_the_command_runs(repo, codegraph, tmp_path):
    codegraph(HIT)
    marker = tmp_path / "ran"
    result = measure(repo, "--verify-command", f"touch {marker}")
    assert result.exit_code == 1
    assert "private path" in result.stderr
    assert not marker.exists()


def test_a_url_is_not_a_private_path(repo, codegraph):
    codegraph(HIT)
    result = runner.invoke(app, [
        "codegraph", "measure", "trace https://example.invalid/issue/1", "--repo", str(repo),
        "--symbol", "render", "--baseline", "src/pack.py"])
    assert result.exit_code == 0, result.output


def test_missing_codegraph_is_reported(repo, monkeypatch):
    monkeypatch.setenv("PATH", "")
    result = measure(repo)
    assert result.exit_code == 1
    assert "not installed" in result.stderr


def test_output_file_validates_and_is_never_overwritten(repo, codegraph, tmp_path):
    codegraph(HIT)
    target = tmp_path / "record.json"
    assert measure(repo, "--output", str(target)).exit_code == 0
    written = target.read_text()
    assert runner.invoke(app, ["codegraph", "validate", str(target)]).exit_code == 0

    again = measure(repo, "--output", str(target))
    assert again.exit_code == 1
    assert "exists" in again.stderr
    assert target.read_text() == written


def _break_claim(record: dict[str, Any]) -> None:
    record["correctness_claimed"] = True


def _drop_baseline(record: dict[str, Any]) -> None:
    del record["measured"]["baseline_lines"]


def _leak_path(record: dict[str, Any]) -> None:
    record["baseline"]["description"] = "Read /Users/someone/repo/a.py"


@pytest.mark.parametrize(
    ("mutate", "message"),
    [(_break_claim, "correctness_claimed"), (_drop_baseline, "baseline_lines"), (_leak_path, "private path")],
)
def test_validate_rejects_a_broken_record(repo, codegraph, tmp_path, mutate, message):
    codegraph(HIT)
    payload = json.loads(measure(repo).stdout)
    mutate(payload["measurements"][0])
    target = tmp_path / "bad.json"
    target.write_text(json.dumps(payload))
    result = runner.invoke(app, ["codegraph", "validate", str(target)])
    assert result.exit_code == 1
    assert message in result.stderr


@pytest.mark.parametrize("text", ["{", "[]", '{"schema": "codegraph-measurement.v1", "measurements": []}'])
def test_validate_rejects_unreadable_or_empty_input(tmp_path, text):
    target = tmp_path / "bad.json"
    target.write_text(text)
    assert runner.invoke(app, ["codegraph", "validate", str(target)]).exit_code == 1
