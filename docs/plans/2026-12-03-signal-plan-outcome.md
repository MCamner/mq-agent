# Signal Plan Outcome Implementation Plan

## Goal

Reject invalid signal plans before execution and report AI failure independently of static scores.

## Owner repo

mq-agent

## Secondary repos

none

## Architecture boundary

mq-agent owns planning, CLI outcomes and the payload sent to brain. repo-signal owns static scoring; mq-mcp owns brain persistence. Their contracts stay unchanged.

## Non-goals

No scoring changes, production brain writes, releases or dependency bypasses.

## Approval gates

- Before file writes: authorized by the fix request; filesystem escalation where required.
- Before commit: separate authorization.
- Before push/merge: separate authorization.
- Before deletion/settings changes: separate authorization.

## Test gates

`.venv/bin/python -m pytest tests/test_signal_outcome.py tests/test_plan_step_dependencies.py tests/test_execution_outcome.py tests/test_brain_ingress_provenance.py tests/test_flag_contract.py -q`

## Rollback

Revert only this change's signal_agent.py, main.py, regression tests and documentation hunks.

## Tasks

1. Add failing regression tests in tests/test_signal_outcome.py for invalid plans, bounded replanning, CLI exit status and brain failure evidence.
2. Validate scalar signal-tool plans before Executor in mq_agent/agents/signal_agent.py; retry planning once using validation feedback, then fail explicitly. Preserve static scores and report analysis status.
3. Update mq_agent/main.py to label static scores, render analysis failures, set exit/telemetry outcomes and include failure evidence in brain payloads.
4. Run focused regression and existing CLI/contract checks. Summarize evidence and limitations.
