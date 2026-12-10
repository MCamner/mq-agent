# Durable Task Follow-up phase 1 Implementation Plan

## Goal

Deliver the roadmap's etapp 1: a persistent, read-only PR/CI follow-up that
survives process and machine restarts, driven by a bounded cycle that a
person or a scheduler runs and that then exits.

## Owner repo

mq-agent

## Secondary repos

None. launchd scheduling (macos-scripts), the HAL view (mq-hal) and
notification delivery are etapp 2–3.

## Architecture boundary

- `mq_agent/follow_up.py` stays pure. It gains `observe()` (count one check,
  store its snapshot, reschedule), an explicit `next_check_at` on
  `transition()`, a closed `Reason` vocabulary and the bounded
  `mq.follow-up-event.v1` journal entry.
- `mq_agent/follow_up_store.py` owns `~/.mq/follow-up/v1/`: owner-only modes,
  no symlinks, atomic replace, validation on read and write, and a per-task
  `flock` lease that the OS releases when the holder dies.
- `mq_agent/follow_up_github.py` reads GitHub through `gh` with GET calls only.
- `mq_agent/follow_up_cycle.py` maps a probe to a transition, backs off with
  jitter and caps, and stops for terminal, paused and operator states.
- `mq_agent/follow_up_cli.py` registers `mq-agent follow-up`.

The record contract `mq.follow-up.v1` does not change. The stop reason lives
in the journal, not in the record.

## Non-goals

No notifier, report export, launchd job, HAL view, retention purge, write
action, workflow resume or model call.

## Approval gates

Implementation and file writes on a feature branch: authorized by
"gå vidare med etapp 1". Commit, push and PR: on request.

## Test gates

```sh
.venv/bin/python -m pytest tests/test_follow_up_contract.py tests/test_follow_up_store.py tests/test_follow_up_cycle.py tests/test_follow_up_github.py tests/test_follow_up_cli.py -q -p no:cacheprovider
.venv/bin/ruff check mq_agent tests
.venv/bin/mypy mq_agent/follow_up*.py --ignore-missing-imports
bash scripts/check-docs-consistency.sh
```

Live acceptance: register a real PR in an isolated root, run one cycle, end
the process, run again and show that the same record continues from disk
with no extra observation.

## Rollback

Remove the four new modules, their tests, the event schema and the CLI
registration; revert the `observe()`/`next_check_at` additions. The stored
`~/.mq/follow-up/` tree is runtime data and is left for the operator.

## Tasks

1. Failing tests for `observe()`, `transition(next_check_at=...)` and the
   event model; then implement them.
2. Store tests (permissions, symlinks, corrupt file, concurrent lease,
   crash-released lease); then the store.
3. Cycle tests with a fake clock and a fake observer (restart, backoff,
   deadline, budget, stop states, operator reasons); then the cycle.
4. Adapter tests with a fake `gh` (required-check discovery, app pinning,
   ambiguity, error classes); then the adapter.
5. CLI tests; register the command; document; check off etapp 1.
