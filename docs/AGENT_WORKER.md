# Durable agent worker

Both Codex and Claude can start, observe and control the same worker through
`mq-agent queue worker`. The shared `mq-agent-worker` skill is discoverable in
`.agents/skills/` and `.claude/skills/`. mq-agent owns execution state;
`mq-hal worker [--json]` only displays its status contract.

## Start one bounded attempt

Install and authenticate the chosen provider CLI first. The worker probes the
installed CLI's restricted flags and refuses unsupported versions. Choose a
model identifier supported by that CLI; there is no automatic model selection.
A configured or cached model is not proof of account access. For Codex, inspect
the active CLI catalog with `codex debug models`; model-access rejections stop
as `model_unavailable`. The process exit code stays in the private worker record;
provider text is discarded and the worker never switches models automatically.
Check CLI version and complete helper installation as well as model selection;
a catalog rejection alone does not establish permanent account ineligibility.
The target repository needs a committed `.mq/verification.json` covering the
expected changes.

```bash
mq-agent queue add "Fix the parser edge case" --repo . --budget-minutes 10 --json
mq-agent queue worker start TASK_ID --agent codex --model MODEL \
  --seconds 600 --confirm --json
# Alternative: a separate task, using Claude with an explicit client-side cap.
mq-agent queue worker start OTHER_TASK_ID --agent claude --model MODEL \
  --seconds 600 --max-cost-usd 2 --confirm --json
mq-agent queue worker status --json
mq-hal worker --json
```

Replace task ids and model placeholders. `--confirm` grants exactly one agent
attempt and automatic confined verification. It is an opt-in paid operation;
this feature's tests use executable stubs, never provider inference.
`run` accepts the same options but stays in the foreground and exits 2 unless
completed; Ctrl-C stops its child process group. `start` returns after persisting
the grant and starting a detached supervisor. Chat exit does not stop that
supervisor. System shutdown does; it is not an installed boot service.

The queue creates a separate linked worktree and branch at the task's pinned
base commit. The grant binds worktree, branch, HEAD, initial diff, agent,
explicit model, permission profile, executable/worker implementation hashes and
deadline. Commits or changed source identity
require operator review. Original uncommitted changes are not copied.

## Boundaries and budgets

- Codex runs noninteractively with native `workspace-write`, no approval prompts,
  ignored user configuration/rules, ephemeral state, and apps, browser, computer,
  subagents and plugins disabled. A worktree `.codex/config.toml` is refused:
  project MCP configuration can start processes outside the native sandbox.
- Claude uses safe/restricted modes, only Read/Edit/Write/Glob/Grep, explicit edit
  permission, no permission prompts, empty strict MCP configuration and no saved
  session. The supervisor runs verification; Claude cannot run shell tests.
- A wall-clock deadline, including verification and time waiting after preparation,
  is enforced by the supervisor. The requested duration cannot exceed the queue's
  planning budget or 24 hours. Every new attempt requires a new explicit grant;
  these are per-attempt limits, not cumulative billing limits.
- Claude additionally receives `--max-budget-usd`, a client-side provider estimate,
  not a guaranteed final invoice ceiling. Codex exposes no enforced dollar cap;
  `--max-cost-usd` is refused for Codex. Time/output limits do not bound tokens or
  total billing precisely. No automatic provider fallback occurs.
- Child stdout and stderr together are capped at 1 MiB. Output is used transiently
  to validate provider completion and then discarded. Prompts and provider logs
  are not copied to worker status. Private queue state retains the task goal.
- Same-user queue reservations and native CLI restrictions are cooperative local
  boundaries. They do not authenticate independent users or stop an unrelated
  editor. Do not run mutually untrusted agents under the same OS account.

## Verification

Exit 0 is insufficient: the adapter requires a successful provider protocol result.
Completion then requires an unchanged worktree identity and a current PASS receipt
from existing `verify-changes`, bound to the task's base and exact changed files.

Automatic verification currently runs on macOS with `sandbox-exec`. It has no
network access, no model credentials or user configuration, read-only engine/Git
metadata and writes restricted to the task worktree, temporary files and receipt
directory. The verification config must exactly match its committed base version.
Commands run offline; unavailable dependencies or tools produce a visible failure.
There is no unrestricted automatic fallback. Project test scripts still execute
inside that boundary, so review the committed verifier before granting a run.

On other systems or unavailable confinement, the job waits for operator-run
verification. Inspect it, run `mq-agent verify-changes WORKTREE --base BASE_COMMIT`
under your own approved environment, then `mq-agent queue worker recover TASK_ID`.
Recovery checks scope, authorization and deadline again; it never grants more time.

## Pause, cancellation and recovery

```bash
mq-agent queue worker pause TASK_ID
mq-agent queue worker revoke TASK_ID
mq-agent queue worker cancel TASK_ID
mq-agent queue worker recover TASK_ID --json
mq-agent queue worker inspect TASK_ID --json
```

Pause/revoke requests terminate the supervised process group, retaining work for
review. Cancellation marks the queue task cancelled. A running or uncertain
worker continues reserving the worktree until its processes are known stopped;
normal queue claim, handoff and completion cannot bypass this reservation.

The supervisor holds an exclusive kernel lock, periodically persists heartbeat
and a five-second lease observation. The reservation spans the agent-to-verifier
transition, so manual queue completion cannot race automatic verification. Expiry is evidence of missing observation,
not authority to steal a live lock. Two workers cannot dispatch the same task.

| State after crash | Recovery |
| --- | --- |
| `prepared` | After the short launch grace period, dispatch once under the original unexpired grant and unchanged source identity. |
| `dispatching`, `running`, `verifying` | Mark `uncertain`; never rerun agent or verifier automatically. |
| `awaiting_verification` | Recheck existing receipt and exact source identity; no agent call. |
| `completed`, `paused`, `cancelled`, `needs_operator` | Preserve result; a new attempt needs separate confirmation. |

A supervisor killed forcibly can leave children alive. Do not infer safety from
its missing heartbeat. Inspect the worktree and surviving process groups, stop
all remaining children externally, then use the exact HEAD/diff returned by
`inspect`:

```bash
mq-agent queue worker resolve TASK_ID --reviewed-head HEAD_SHA \
  --reviewed-diff DIFF_SHA256 --confirm-stopped
```

Resolution refuses changed reviewed content and any recorded process group that
still exists. It records the operator's attestation; it does not kill a PID that
may have been reused. Nothing commits, pushes, merges or deploys automatically.
Branches/worktrees are retained for deliberate review and cleanup.

## Status contract and evidence

`queue worker status --json` is read-only and does not create an absent store.
It emits `mq.agent-worker-status.v1`; the schema is shipped in
`schemas/agent_worker_status.schema.json`. Unavailable state is explicit, never
reported as an empty successful queue. HAL transports this report without
opening the queue or inventing health thresholds.

Tests exercise both adapters with real Git and local executable stubs, detached
execution, locks, timeout, output bounds, revocation, executable/source changes,
crash recovery and stale verification. They do not prove live provider availability.
Native automatic-verification coverage runs on macOS; other platforms wait for
explicit external verification.

CLI references: [Codex noninteractive mode](https://developers.openai.com/codex/non-interactive-mode)
and [Claude headless mode](https://code.claude.com/docs/en/headless).
