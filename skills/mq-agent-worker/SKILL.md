---
name: mq-agent-worker
description: Starts and monitors explicitly authorized background Codex or Claude tasks through mq-agent's durable worker, including pause, revocation and crash recovery.
---

# MQ Agent Worker

Use for a bounded background coding task or recovery of an existing worker.

## MQ principle

One explicit grant permits one attempt. A lost heartbeat never authorizes replay.

## Ownership

mq-agent owns queue, grants, process supervision and verification. mq-hal only
shows the producer's report. Both agents use this same skill and CLI.
See [worker runbook](../../docs/AGENT_WORKER.md) for states and recovery.

## Workflow

1. Inspect the target repo, current revision and committed verification config.
   Establish the goal, agent, explicit model and wall-clock limit from the user's
   request. Claude also requires a dollar budget. Never guess a model or budget.
2. Create a task with `mq-agent queue add "GOAL" --repo REPO --budget-minutes MINUTES --json`.
   Keep the returned task id; do not claim a second copy of an existing task.
3. When execution is authorized, run
   `mq-agent queue worker start TASK_ID --agent AGENT --model MODEL --seconds SECONDS --confirm --json`.
   For Claude add `--max-cost-usd USD`. Codex has no enforced dollar cap.
4. Poll `mq-agent queue worker status TASK_ID --json` or `mq-hal worker --json`.
   Read the recorded state and next action; do not infer completion from exit 0,
   elapsed time or missing heartbeat.
5. Use worker `pause`, `cancel` or `revoke` for active work. A separate new grant
   is needed to resume a stopped attempt. Use existing queue handoff commands
   only after the worker stops; uncommitted changes are not transferred for you.
6. After a supervisor crash, use worker `recover TASK_ID`. Dispatched work becomes
   uncertain and is never rerun. Inspect source and surviving processes before
   `resolve`; never assert `--confirm-stopped` without evidence.

## Approval gates

Use `--confirm` only when the user's request authorizes that specific paid run
and its model, budget and target. Existing authorization suffices; otherwise ask
for the missing decision. Starting a worker does not authorize commit, push,
merge, deployment, permission changes or a new grant after failure.

## Guardrails

- Never bypass native restrictions, use another provider silently or dispatch
  when the CLI cannot support the restricted profile.
- Never turn an uncertain state into an automatic retry.
- Require fresh matching PASS verification; report missing verification plainly.
- Do not expose prompts, private queue payloads or credentials in summaries.

## Output format

Report task id, agent, state, reason, verification status and next action.
State whether evidence used real providers or local stubs.

## Evals

Should trigger: "run this bounded task in the background with Codex";
"pause the Claude worker"; "recover the worker after a crash".

Should not trigger: ordinary code review, generic status, unattended retry,
commit/push/merge requests, or a request to execute an unapproved paid model.
