# Durable Task Follow-up phase 2 Implementation Plan

## Goal

Deliver the roadmap's etapp 2: a durable, locally readable report for every
stopping point and an opt-in macOS notification with a separate, retried
delivery queue.

## Owner repo

mq-agent

## Secondary repos

None. launchd scheduling and the HAL view are etapp 3.

## Architecture boundary

- `mq_agent/follow_up_report.py` is pure: `mq.follow-up-report.v1`,
  `mq.follow-up-delivery.v1`, `report_id()` and `build_report()`.
- `mq_agent/follow_up_delivery.py` owns opt-in settings, `ensure_report()`,
  the macOS channel and `deliver_pending()`.
- The store gains `reports/`, `deliveries/` and `settings.json`.
- The cycle calls `ensure_report()` on every visit of a stopped task; delivery
  never reads or writes task records.

## Non-goals

No chat callback, email, webhook, launchd job, HAL view, retention purge or
write action.

## Approval gates

Implementation on a feature branch: authorized by "gå vidare med etapp 2".
Commit, push and PR: on request.

## Test gates

```sh
.venv/bin/python -m pytest tests/test_follow_up_*.py -q -p no:cacheprovider
.venv/bin/ruff check mq_agent tests
.venv/bin/mypy mq_agent/ tests/ --ignore-missing-imports
bash scripts/check-docs-consistency.sh
```

Live acceptance: one real PR to completion with notifications enabled; one
delivered notification and no repeat on the next run.

## Rollback

Remove the two new modules, their tests and schemas, the store additions and
the CLI commands. Stored `reports/`, `deliveries/` and `settings.json` are
runtime data and are left for the operator.

## Tasks

1. Failing tests for the report and delivery contracts; then the models.
2. Failing tests for enqueue, opt-in, retry, permanent failure, crash after
   send, no rerun of task work and no spam; then store and delivery code.
3. CLI tests for `report`, `deliveries`, `notify` and `run --no-deliver`;
   then the commands.
4. Document the guarantee; check off etapp 2.
