#!/usr/bin/env bash
# Build a fake mq-agent command and a TUI starter with made-up dashboard values,
# for verifying `mq-agent tui`. Writes only below the given directory.
#
# Usage: tui-fixture.sh <empty-directory>

set -euo pipefail

if [[ $# -ne 1 || ! -d "$1" ]]; then
  echo "usage: tui-fixture.sh <empty-directory>" >&2
  exit 2
fi
if [[ -n "$(ls -A "$1")" ]]; then
  echo "tui-fixture.sh: directory is not empty: $1" >&2
  exit 2
fi

root="$(cd "$1" && pwd)"
mkdir "$root/bin"

# Every sidebar command runs this instead of the real CLI. "audit ." fails.
cat > "$root/bin/mq-agent" <<'SH'
#!/bin/sh
echo "fixture: mq-agent $*"
echo "[tool.ruff] list[int] [bold]kept[/bold]"
echo "unbalanced [/red] tag"
printf '\033[32mgreen\033[0m done\n'
[ "$1" != "audit" ] || exit 3
SH
chmod +x "$root/bin/mq-agent"

cat > "$root/run.py" <<'PY'
"""Start the TUI from the checkout given as argument, with made-up values."""

import importlib
import json
import sys

sys.path.insert(0, sys.argv[1])
VALUE = "fix list[int] [/value]"
SNAPSHOT = {
    "checked_at": "2026-01-01T00:00:00+00:00",
    "overall": "ATTENTION",
    "next_action": VALUE,
    "stack": {"gate": "GO", "contract": "READY", "repo_count": 8, "actionable_count": 1, "dirty_count": 0},
    "brain": {"status": "fresh", "age_days": 0, "path": VALUE},
    "ollama": {"ok": True, "profile": "fast", "model": VALUE, "models": ["fixture"]},
    "contracts": {"READY": 8},
}
module = importlib.import_module("mq_agent.tools.operator_dashboard")
module.operator_dashboard = lambda: json.dumps(SNAPSHOT)

from mq_agent.tui.app import MQAgentApp  # noqa: E402

MQAgentApp().run()
PY

echo "Fixture ready: $root"
