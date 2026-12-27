---
name: verifier-mq-agent-tui
description: Verify a change to `mq-agent tui` by running it in an isolated tmux session and capturing the screen, instead of rerunning tests. Use when asked to verify that a TUI change really works, before committing one, or when a TUI fix needs before-and-after evidence. Not for other mq-agent commands.
---

# Verify the mq-agent TUI

Run the TUI, drive it to the change and capture the screen. Passing tests are
CI's evidence, not this skill's.

Report only. Fix a fault only when the task includes fixing. For other commands,
run them from the checkout as the shared skill `mq-verify-runtime` describes.

## Evals

### Should trigger

- "verify that the TUI change works"
- "does the panel show the right value?"
- "show before and after for the TUI fix"

### Should not trigger

- "run the tests" → `uv run --no-sync python -m pytest`
- "test the wheel" → use `mq-package-verification`
- "design a new command flow" → use `mq-interactive-command-design`

## 1. Find the change

```bash
git status -sb
git diff origin/main --stat
```

The TUI is `mq_agent/tui/app.py`, and its panel values come from
`mq_agent/tools/operator_dashboard.py`. If neither the diff nor what it calls
reaches the TUI, report SKIP.

## 2. Start it with made-up values

`mq-agent` on `PATH` can be an installed copy without the change. The fixture
starts the checkout, and replaces the command that the sidebar runs. Without it,
Enter runs real commands such as `release-check` and `stack run`.

```bash
t() { command tmux -L mq-verify -f /dev/null "$@"; }
D="$(mktemp -d)"
skills/verifier-mq-agent-tui/scripts/tui-fixture.sh "$D"
t new-session -d -s new -x 120 -y 40 \
  "env -u NO_COLOR PATH='$D/bin':\"\$PATH\" PYTHONDONTWRITEBYTECODE=1 \
   '$PWD/.venv/bin/python' '$D/run.py' '$PWD'; echo EXIT=\$?; sleep 300"
sleep 6
t capture-pane -p -t new         # add -e for colour codes
```

The panels show `fix list[int] [/value]` and the log shows no markup tags of its
own. For before and after, extract the old version and start `run.py` with that
path as its argument:

```bash
mkdir "$D/before"
git archive origin/main | tar -x -C "$D/before"
```

Then start once with real values. This only reads, but takes longer:

```bash
t new-session -d -s real -x 120 -y 40 \
  'uv run --no-sync mq-agent tui; echo EXIT=$?; sleep 300'
```

Do not press Enter in the session with real values without approval.

If the sandbox blocks the tmux socket, ask for permission, or report BLOCKED.
`codex exec` cannot ask, so use an interactive Codex session.

## 3. Drive it and try to break it

- Enter runs the first command, `audit .`, which fails with exit 3 in the
  fixture. Down, then Enter runs `score .`, which succeeds.
- `r` refreshes the panels, `c` clears the log and `q` quits with `EXIT=0`.
- Press Enter several times quickly.
- `t resize-window -t new -x 60 -y 20`, then back.
- Edit the values in `$D/run.py`: empty, very long and missing ones.

## 4. Clean up and report

```bash
t kill-server                    # only the mq-verify server started above
git status --short               # must match the state before the run
```

Give the verdict PASS, FAIL, BLOCKED or SKIP, the claim, each action with the
captured lines that prove it, the probes, and what was not tested. Say which
steps used made-up values. Remove private paths before sharing.
