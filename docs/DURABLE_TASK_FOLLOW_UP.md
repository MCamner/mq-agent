# Durable Task Follow-up — phase 0 contract

Status: phase 0 only. Owner: `mq-agent`. Contract: `mq.follow-up.v1`.
The Python module and packaged JSON Schema define a bounded, read-only follow-up
record. No CLI, persistence, polling, notifier, scheduler or continuation action
is implemented in this phase. The [roadmap](../ROADMAP.md#planned--durable-task-follow-up)
tracks those later phases.

## Existing boundaries

A follow-up observes an outcome; a workflow executes steps. It is not a second
workflow engine or an Atlas loop. `mq_agent/follow_up.py` performs no filesystem,
network, subprocess, credential, notification or tool calls. Time is provided
explicitly by the caller.

| Owner | Boundary |
| --- | --- |
| mq-agent | Follow-up contract, pure transitions, evidence predicate; later the worker/store. |
| mqlaunch / macos-scripts | Later opt-in scheduling of bounded cycles, with no second state machine. |
| mq-hal | Later structured views of mq-agent state and delivery status. |
| mq-mcp | Existing execution/validation boundary; no new execution permission is conferred. |
| mqobsidian | Optional sanitized report export later; never the active task queue. |

`workflow_run_id` is an optional bounded reference, not a workflow copy, resume
instruction or checkpoint token. No follow-up event calls workflow resume.
Paused/failed workflows retain their existing owner, fingerprint, expiry and
explicit approval requirements. A transition from `paused` to `watching` resumes
observation only. Follow-up `failed` is terminal; create a new task after review.

## Record and limits

The public JSON wire key is `schema`; Python uses `schema_id` with an alias.
Models are frozen, reject extra fields and store tuples rather than mutable lists.
Deserialize using `FollowUp.model_validate()` or `model_validate_json()`. JSON
Schema checks shape; Python also enforces temporal and cross-field invariants.
Never treat shape validation alone as semantic verification.

| Field | Contract |
| --- | --- |
| schema | Exactly `mq.follow-up.v1`; unknown versions are refused. |
| task_id, owner | Nonempty technical labels, at most 128 safe identifier characters; no prose, addresses or paths. |
| kind | `github_pr` in v1. Stack-wide follow-up is a later extension. |
| target | `owner/repo`, positive PR number and immutable 40-character lowercase head-SHA. |
| completion | `pr_checks_passed`, `pr_merged` or `main_verified`; chosen at registration. |
| created_at, updated_at, deadline | Timezone-aware instants; update cannot precede creation; lifetime is positive and at most seven days. |
| max_checks, checks_used | Explicit 1–10,000 check budget; used count cannot exceed it or reset on a transition. |
| max_evidence_age_seconds | Snapshot freshness: default 300 seconds, configurable within 1–900. |
| max_check_age_seconds | CI result freshness: default 86,400 seconds, configurable within 1–604,800. |
| next_check_at | Required only for `watching` / `waiting_external`, between last update and deadline; null otherwise. |
| workflow_run_id | Optional identifier, never arguments, tool results or a checkpoint body. |
| last_observation | Optional bounded source snapshot, described below. |

Integer budget/number fields reject booleans. Observations hold at most 100 unique
required names and 100 uniquely named checks. Check names are bounded technical
labels, limited to 128 characters and the schema's character set. Provider
adapters must report unsupported or ambiguous identities rather than truncate
names or guess a match. Changes of target or owner require a new task; ordinary
transitions preserve all identity and budget fields.

## Source observation is not task state

An observation carries repo, PR, head-SHA, fetch time, source outcome, required
check names, whether requirement discovery is complete, and bounded check facts
(name, tested SHA, result, numeric run id, completion time). Merge/main evidence
uses a separate merge flag, merge SHA and observed current main SHA. No arbitrary
URL, diagnostic prose, prompt, credential, notification recipient or raw output
is stored. Future reports can derive provider links from validated references.

| Source outcome | Meaning; future worker policy |
| --- | --- |
| queued | Runner queue; wait with backoff, not a test failure. |
| running | CI has started; keep observing within the budget. |
| network_error | Transport failure; bounded retry, not a failed test. |
| rate_limited | Backoff within the remaining budget/deadline. |
| auth_required | Operator access decision; do not retry indefinitely. |
| checks_failed | An actual failed check; report it without conflating runner capacity. |
| ci_cancelled | CI was cancelled; not proof that tests ran or failed. |
| checks_passed | Candidate success, subject to all goal, revision, completeness and freshness guards. |
| pr_merged | Candidate merge observation; never sufficient by itself for verified main. |

These policies are explanatory. Phase 0 does not automatically map observations
to events, schedule retries, increment attempts or select a recovery action.
Requirement discovery must be authoritative: a future GitHub adapter must resolve
branch protection/rulesets, expected checks, app identities and latest attempts.
It must leave `requirements_complete=false` if this cannot be established.
A green optional subset or an ambiguous duplicate check name is insufficient.

## Goal and evidence rules

All completion goals require the exact target repo, PR and head-SHA, a snapshot
not in the future and no older than the snapshot freshness bound, and an
unexpired task. All instants are compared as aware datetimes. The evaluator
refuses naive clocks; transition also refuses a clock older than `updated_at`.

* `pr_checks_passed`: outcome is `checks_passed`, requirement discovery is
  complete, the required set is nonempty and every required check passed on
  the immutable target head. Missing, pending, skipped, failed or cancelled
  required checks do not pass.
* `pr_merged`: a successful source observation confirms the target PR/head
  merged and supplies its merge revision. This is not a CI claim and does not
  require checks to be repurposed as merge proof.
* `main_verified`: also requires merge evidence and current `main` equal to
  that merge revision; every required check must pass on that exact revision.
  A different descendant main revision does not silently replace the target.

For check-based goals each required check must have a completion timestamp,
not after the snapshot, not in the future, and within the separate check-age
bound. Re-fetching an old successful run does not refresh its completion time.
Adapters must preserve both source completion time and actual snapshot time.

The snapshot and CI age bounds are inclusive; the deadline is exclusive.
Missing, mismatched, stale, future or incomplete evidence never means complete.
Freshness is evaluated when completion is recorded. Later reports must retain
that time and must not present a historical completed task as live current health.

## State table and API

`transition(record, State, now=aware_datetime)` returns a new validated record.
It never mutates its input. Self-transitions and every unlisted pair are errors.

| Source | Allowed destinations |
| --- | --- |
| registered | watching, paused, cancelled, expired |
| watching | waiting_external, needs_operator, paused, completed, failed, cancelled, expired |
| waiting_external | watching, needs_operator, paused, completed, failed, cancelled, expired |
| needs_operator | watching, paused, cancelled, expired |
| paused | watching, cancelled, expired |
| completed, failed, cancelled, expired | None; terminal records cannot reopen. |

Further guards apply even to a listed pair:

* `completed` requires `completion_satisfied(record, now=...)`.
* `expired` requires the deadline to have been reached.
* At/after the deadline only expiry or operator cancellation is allowed.
* Entry to an active state requires remaining check budget. It schedules the
  next check at the explicit event time; future backoff belongs to phase 1.
* Pausing, operator intervention and terminal transitions clear the next check.
* Pausing and re-entering observation do not extend the deadline or reset usage.

An orchestration failure and source failure remain distinct. The future driver
must choose `failed` only with a documented stopping reason and record a bounded
source snapshot if available; the transition table is not that driver.

## Storage, migration and retention contract for phase 1

No files are written in phase 0. Phase 1 must implement these requirements:

* Runtime root: `~/.mq/follow-up/v1/`, outside Git and the vault. Allow an
  explicitly configured root for isolated tests. Task snapshots are JSON in
  `tasks/<task_id>.json`, encoded from the aliased wire model.
* Owner-only directory/file permissions (0700/0600), no symlink traversal,
  atomic replace, per-task lease/locking and validation on both read and write.
  A lease authorizes observation only, never a tool write or workflow resume.
* Persist bounded previous/current-state event references for recovery; do not
  store chat histories, raw tool logs or secrets. Delivery receipts/notification
  payloads remain phase 2 work with a separate bounded contract.
* Unknown version, corrupt JSON or semantic inconsistency is unavailable state,
  never an empty fresh queue. Preserve the file for explicit recovery; no
  automatic reset, silent downgrade or permissive partial parse.
* A new incompatible schema gets a new version. Migration must be explicit,
  validate before/after, preserve identity/provenance and retain the original
  until verified. Migration does not resume a task or reset budgets/approval.
* Active lifetime is at most seven days. Keep terminal records and their
  bounded journal references for 30 days by default. Purge is explicit or
  separately opted in; never purge an active task or a pending delivery receipt.
  Phase 1/2 must test retention before enabling it.

The namespace `mq-agent follow-up` is reserved for phase 1 design; no such CLI
is registered in phase 0. CLI construction and persistence wait for that phase.

## Integrity and authorization threats

* Untrusted repo content and model text are data, never transition instructions.
  Closed fields and bounded identifiers reduce accidental secret/log persistence;
  they are not a general secret detector or a sandbox for malicious strings.
* A forged source snapshot could invent success. The pure predicate verifies
  consistency, not authenticity. A future adapter must obtain authenticated
  provider evidence; JSON Schema validation is not a signature.
* The owner label is not authentication. The future local service must enforce
  caller ownership and private-store access. A user who can rewrite the store
  can fabricate data; a checksum alone does not solve that trust boundary.
* A replaced head, wrong PR, stale check or incomplete requirement list cannot
  satisfy the pure predicate. Re-register changed targets; no automatic rebinding.
* Crashes, concurrent workers, clock rollback and retries require durable-store
  and lease tests in phase 1. Phase-0 frozen values do not prove crash safety.
* No approval token or mutating action exists in v1. Observation can never
  authorize a commit, push, merge, model call, workflow resume or memory export.

## Verification

```sh
.venv/bin/python -m pytest tests/test_follow_up_contract.py -q
.venv/bin/ruff check mq_agent/follow_up.py tests/test_follow_up_contract.py
.venv/bin/mypy mq_agent/follow_up.py tests/test_follow_up_contract.py --ignore-missing-imports
```

Tests use an explicit clock and fabricated revisions only. They cover all 81
state pairs, deadline/budget guards, owner/target immutability, missing and stale
snapshots/checks, future times, wrong SHA/repo/PR, incomplete checks, merge versus
main verification, schema shape and packaging registration. They do not prove
provider authenticity, live model access, persistence, notification delivery or
scheduler availability.
