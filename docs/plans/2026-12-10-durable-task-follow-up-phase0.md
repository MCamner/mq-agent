# Durable Task Follow-up phase 0 Implementation Plan

## Goal

Implement the approved roadmap's versioned contract and pure state/evidence rules without running a worker.

## Owner repo

mq-agent

## Secondary repos

None; future consumers are documented only.

## Architecture boundary

mq-agent owns follow-up state; existing workflow/checkpoint gates remain authoritative for execution. mqlaunch schedules later; HAL reads summaries; mq-mcp mediates approved tools; mqobsidian is optional durable report memory, never the active queue.

## Non-goals

No CLI registration, filesystem store, polling, notifier, scheduler, external calls, automatic retry/merge or changes to workflow resume.

## Approval gates

Implementation and file writes: authorized by 'kör etapp 0'. Commit/push/merge: no new request. No deletion or settings changes.

## Test gates

```sh
.venv/bin/python -m pytest tests/test_follow_up_contract.py -q -p no:cacheprovider
.venv/bin/python -m pytest tests/test_workflow_state.py tests/test_workflow_checkpoint.py tests/test_stack_compatibility.py -q -p no:cacheprovider
.venv/bin/ruff check mq_agent/follow_up.py tests/test_follow_up_contract.py
.venv/bin/mypy mq_agent/follow_up.py tests/test_follow_up_contract.py --ignore-missing-imports
bash scripts/check-docs-consistency.sh
Markdownlint on changed documentation using repository rules.

```

## Rollback

Remove only the new follow-up module, schema, tests and contract document; revert only related packaging/manifest/roadmap additions. Preserve all unrelated changes.

## Tasks

1. Add failing independent fixtures for transition table, fresh correct revision, old/wrong/missing evidence and completion-level separation.
2. Implement mq_agent/follow_up.py with immutable bounded records and pure transitions; schemas/follow_up.schema.json packages the record contract.
3. Register/package the schema in .mq/repo-contract.json and pyproject.toml. Document semantics/storage/migration/retention/threat boundaries in docs/DURABLE_TASK_FOLLOW_UP.md.
4. Check only fulfilled phase-0 boxes in ROADMAP.md, add README status, run relevant regression and documentation checks.
