# Durable Task Follow-up phase 3 (mq-agent part) Implementation Plan

## Goal

Make follow-up operable and observable from mq-agent before any scheduler or
HAL change: a status contract for HAL, a doctor that separates disabled from
broken, a heartbeat, and a registration command for scheduler installers.

## Owner repo

mq-agent. Follow-ups: macos-scripts (launchd agent, PR B) and mq-hal
(view, PR C) consume the commands and contract added here.

## Architecture boundary

mq-agent never reads launchd. The installer calls
`follow-up scheduler register|unregister`; mq-agent judges freshness from its
own heartbeat. HAL reads `follow-up status --json` (`mq.follow-up-status.v1`).

## Non-goals

No launchd plist, no HAL code, no automatic retention purge.

## Approval gates

Implementation on a feature branch: authorized by "ja, börja med PR A".
Commit, push and PR: on request.

## Test gates

```sh
.venv/bin/python -m pytest tests/test_follow_up_*.py -q -p no:cacheprovider
.venv/bin/ruff check mq_agent tests
.venv/bin/mypy mq_agent/ tests/ --ignore-missing-imports
bash scripts/check-docs-consistency.sh
```

## Rollback

Remove `follow_up_ops.py`, its tests and schema, the `status`, `doctor` and
`scheduler` commands, the heartbeat calls in `run` and the `scheduler` field
in the store settings. `heartbeat.json` is runtime data and is left in place.

## Tasks

1. Failing tests for scheduler states, heartbeat, findings and the status
   contract; then `follow_up_ops.py`.
2. CLI tests for `status`, `doctor` and `scheduler`; then the commands.
3. Document operations, sleep behaviour from `launchd.plist(5)`,
   troubleshooting, disconnection and retention.
