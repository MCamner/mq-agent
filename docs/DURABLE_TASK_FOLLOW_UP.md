# Durable Task Follow-up — contract and read-only watcher

Status: phases 0–2 and the mq-agent part of phase 3. Owner: `mq-agent`.
Contracts: `mq.follow-up.v1` (record), `mq.follow-up-event.v1` (journal
entry), `mq.follow-up-report.v1`, `mq.follow-up-delivery.v1` and
`mq.follow-up-status.v1`. Phase 0 defines the bounded record and pure
transitions. Phase 1 adds the store, a GET-only GitHub observer, a bounded
check cycle and the `mq-agent follow-up` CLI; see
[Phase 1](#phase-1--persistent-read-only-watcher). Phase 2 adds reports and an
opt-in notification queue; see [Phase 2](#phase-2--reports-and-notification).
Phase 3 adds status, doctor and scheduler registration; see
[Operations](#operations-phase-3). A separate explicit phase-4 continuation now exists; see [approved PR continuation](PR_CONTINUATION.md). The watcher still never writes to GitHub. The [roadmap](../ROADMAP.md#planned--durable-task-follow-up)
tracks those later phases.

## Existing boundaries

A follow-up observes an outcome; a workflow executes steps. It is not a second
workflow engine or an Atlas loop. `mq_agent/follow_up.py` performs no filesystem,
network, subprocess, credential, notification or tool calls. Time is provided
explicitly by the caller.

| Owner | Boundary |
| --- | --- |
| mq-agent | Follow-up contract, pure transitions, evidence predicate; later the worker/store. |
| mqlaunch / macos-scripts | Opt-in scheduling of bounded cycles (`mqlaunch follow-up`), with no second state machine. |
| mq-hal | Read-only view of `follow-up status --json` (`mq-hal follow-up`). |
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

No files are written in phase 0. Phase 1 implements these requirements, except
retention and purge, which stay disabled until tested. Reports and deliveries
are kept with the task under the same rule:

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

Phase 1 registers the `mq-agent follow-up` namespace; see below.

## Phase 1 — persistent, read-only watcher

### Commands

| Command | Effect |
| --- | --- |
| `follow-up create --repo O/R --pr N [--head SHA] [--completion G] [--hours H] [--max-checks C]` | Registers and starts watching. Without `--head` the head SHA is read once from GitHub. Deadline 1–168 h, default 24 h; budget defaults to one check per two minutes of deadline. |
| `follow-up list` / `show ID` | Read the store. `show` prints the last journal reason and, for `needs_operator`, what to do. |
| `follow-up pause` / `resume` / `cancel ID [--owner L]` | Operator transitions. The owner label must match; it is a label, not authentication. `resume` resumes observation only, never a workflow. |
| `follow-up run [--max-observations N]` | One bounded cycle, then exit. Exit 1 if a record was unavailable or could not be advanced. |

`--json` gives machine-readable output on `create`, `list`, `show` and `run`;
errors go to stderr with exit 2.
`MQ_FOLLOW_UP_ROOT` replaces `~/.mq/follow-up/v1/` for isolated runs.

### Store and lease

`mq_agent/follow_up_store.py` keeps `tasks/<id>.json`, `events/<id>.jsonl` and
`locks/<id>.lock`. Directories are 0700 and files 0600; symlinks are refused
with `O_NOFOLLOW`; records are written to a temporary file, fsynced and moved
into place. Every read validates the full record, and a file whose name and
`task_id` disagree is refused. An unreadable record is reported as
`unavailable` and left untouched.

The lease is an exclusive non-blocking `flock` per task. Deliveries and the
settings file have their own lease namespaces with separate lock files. Every store write
requires it. The kernel releases it when the holder exits or is killed, so an
abandoned lease after a crash needs no cleanup and has no timeout to tune.
A second worker that finds the lease held skips the task (`busy`).

The record is the source of truth. The journal is appended after the record
is saved; a crash between the two can lose one journal line but never repeats
an observation, because `checks_used` and `next_check_at` live in the record.

A failed write (full disk, read-only volume, permission) is a store error for
that file: the run reports the task or delivery as `unavailable` and goes on
with the others, and `follow-up run` exits 1. A probe whose result could not be
saved still counts against the run's probe limit. If the record write fails,
the old record stays in place and the temp file is removed; the task is
observed again once the disk recovers, not twice. If the record was saved but
the journal append failed, the record has advanced without its journal line,
as after a crash between the two. A half-written journal line is cut off
again; if that also fails, the error says so, and later appends are refused
until the line is repaired by hand, so the journal is never silently
corrupted.

### Cycle

`mq_agent/follow_up_cycle.py` visits every task once per run:

1. Terminal, paused, registered and `needs_operator` tasks are skipped.
   Any non-terminal task at or past its deadline is expired without a call.
2. An active task is observed only when `next_check_at` has passed. A task
   whose budget is spent fails with `budget_exhausted` instead, also when the
   last budgeted check would have stopped it for the operator, because a
   resume without budget is refused.
   A probe that returns after the deadline expires the task; its evidence is
   discarded.
3. One probe is counted (`observe()`), then `decide()` picks the next state.
4. At most 20 probes happen per run by default, failed ones included; the
   rest are `deferred`.
   After sleep or downtime each due task is observed once, not caught up.
5. A clock earlier than the record's last update is reported as
   `clock_rollback` and nothing is written.

| Source result | Next state | Wait before next check |
| --- | --- | --- |
| `running`, awaiting merge | watching | 120 s / 300 s |
| `queued` | waiting_external | 120 s |
| `network_error` | waiting_external | 60 s × 2^streak |
| `rate_limited` | waiting_external | 120 s × 2^streak |
| `checks_failed`, `ci_cancelled`, `auth_required` | needs_operator | — |
| completion predicate true | completed | — |
| `checks_passed` refused by the predicate (stale run, clock skew) | needs_operator | — |
| head changed, PR closed unmerged, main moved past merge | failed | — |

The streak counts consecutive transient outcomes at the end of the journal;
any other event, such as an operator resume, ends it. Waits get
±20 % jitter and are clamped to 30–1800 s and to one second before the
deadline. An unexpected adapter exception stops the task as `needs_operator`
with `adapter_error`, uncounted, so a bug cannot spin silently.

### GitHub observer

`mq_agent/follow_up_github.py` runs `gh api <endpoint>` without a method flag
(GET), with a 30 s timeout:

* `pulls/<n>` for head, base, state and merge revision.
* `branches/<base>` for the classic protection required checks and the
  current base SHA; if `protection` is absent, discovery is incomplete.
* `rules/branches/<base>` for ruleset required checks. Both sources are merged.
* `commits/<sha>/check-runs?per_page=100&filter=latest` on the head, or on the
  merge revision for `main_verified`. More runs than returned means discovery
  is incomplete.

A required context pinned to an app only matches runs from that app. Two
matching runs, conflicting pins or a name outside the schema's character set
stop the task for the operator. When a required context has no check run,
`commits/<sha>/status` is read once: if the context is reported there, it is a
legacy commit status, which v1 does not evaluate, and the task stops as
`unsupported_check_identity` instead of waiting. Only required checks are
stored. A `pr_merged` goal skips check discovery entirely.

Check names follow the record's `CHECK_NAME_PATTERN`, at most 128 characters.
Commas are allowed because Actions matrix jobs use them, for example
`test (ubuntu-latest, 3.12)`.

GitHub `success` is passed; `failure`, `timed_out` and `startup_failure` are
failed; `cancelled`, `skipped`, `neutral`, `stale` and `action_required` did
not reach a verdict and map to `ci_cancelled`. gh errors are classified into
network, rate-limited, auth, not-found and gh-missing; the error text is
discarded. When the observer stops a task for a reason, the snapshot outcome
is a placeholder and is not written to the journal.

### Stop reasons

The journal's `reason` is a closed enum. `needs_operator` reasons:
`auth_required`, `target_not_found`, `gh_unavailable`, `requirements_unknown`,
`no_required_checks`, `unsupported_check_identity`,
`ambiguous_check_identity`, `checks_failed`, `ci_cancelled`, `evidence_stale`,
`adapter_error`.
`failed` reasons: `head_changed`, `pr_closed_unmerged`, `main_moved`,
`budget_exhausted`. Others: `registered`, `observed`, `awaiting_merge`,
`completion_verified`, `deadline_reached`, `operator_pause`,
`operator_resume`, `operator_cancel`.

### Live check, 2026-12-10

Run against `MCamner/mq-agent#491` in an isolated root:

* `pr_checks_passed` and `pr_merged` completed in one observation each; a
  second process observed nothing more.
* `main_verified` stopped as `needs_operator` / `ci_cancelled`: the required
  check `Contract and release gates (CI mode)` is skipped on the push to
  `main`, and a skipped required check does not pass. With the workflows of
  that day `main_verified` could not complete for this repo. Fixed
  2026-12-11: the CI-mode job now also runs on push to `main`.
* With the network forced offline, the task moved to `waiting_external` with
  backoff; a restarted process before the due time reported `not_due` and
  made no call.

## Phase 2 — reports and notification

### Reports

`mq_agent/follow_up_report.py` defines `mq.follow-up-report.v1`. A report is
written once for every stopping point: `completed`, `failed`, `expired`,
`cancelled` and `needs_operator`. It holds the target, the goal, the
verified revision (completed only: the head for `pr_checks_passed`, the merge
revision otherwise), the time of the result, the time the evidence was
observed, the required checks with results, the required checks that did not
pass (`blocking_checks`), links to the PR, commit and check runs, the budget
used and the deadline. Links are derived from validated identifiers and must
match `https://github.com/<owner>/<repo>/(pull|commit|runs)/...`.
When the PR's head is no longer the target (`head_changed`), the report has
no outcome, checks or check links: the new head's CI says nothing about the
target, and the observer stops after reading the pull request.
When the observer stops before it has read CI (`requirements_unknown`,
`no_required_checks`, `unsupported_check_identity`,
`ambiguous_check_identity`), the report and `follow-up status` show no
outcome either: the snapshot's `running` is the observer's placeholder.

The report id is a hash of task id, state and the time of that state change.
The same stopping point always gives the same id, and a report file is
created once and never rewritten. The cycle checks for the report on every
visit of a stopped task, and recreates missing deliveries for enabled
channels, so a crash between saving the task, writing the report and queueing
its deliveries is repaired on the next run. A report that cannot be built is
shown as `report_error` on that task's row and makes `run` exit 1; other
tasks continue. A report states its result time and is
historical evidence, not current health.

`follow-up report ID` renders the latest report; `--json` gives the contract.
Reports exist whether or not any notification is enabled.

### Delivery queue

`mq.follow-up-delivery.v1` records one report on one channel: status
(`pending`, `delivered`, `failed`), attempts, budget, next attempt, the last
error kind (`transient` or `permanent`) and `delivered_at`, the receipt.
Deliveries live in `deliveries/` with their own lease and never read or write
task records. A task is complete even while its notice waits.

`follow-up run` handles due deliveries after the cycle (`--no-deliver` skips
them), at most 20 attempts per run. Retries wait 60 s × 2^(attempt−1),
±20 %, at most one hour, five attempts in total. A permanent error (for
example `osascript` missing or not executable) fails at once. Any other
exception from a channel counts as a transient failure. A delivery whose
budget was used up by a crash during its last attempt is marked failed
without another call. A failed delivery stays visible in
`follow-up deliveries` and `follow-up show`; the report is kept.

### Channels and opt-in

Notifications are off by default. `follow-up notify enable macos_notification`
records the time it was enabled; only stopping points after that time are
queued, so enabling does not replay history. `disable` stops sending and
leaves pending deliveries in place; if the channel is enabled again they are
sent, with their original report time in the text.

Notified: `completed`, `failed`, `expired`, `needs_operator`. Not notified:
`cancelled`, which is the operator's own act. Active states never produce a
report, so repeated identical queue observations cannot produce notices.

The macOS channel runs `osascript` with a fixed script; title and body are
passed as arguments, never as script text. The body is the target, goal,
short revision and reason.

### Delivery guarantee

At least once per report and enabled channel, bounded by the delivery budget:

1. Before calling the channel, the attempt is counted and the next retry time
   saved.
2. The channel is called.
3. On success `delivered_at` is saved; on failure the error kind.

A crash after step 2 and before step 3 leads to another attempt after the
retry wait, so the same notice can be shown twice, at most `max_attempts`
times. macOS notifications have no idempotency key or read receipt, so
exactly one visible notice cannot be guaranteed. `delivered_at` means
`osascript` accepted the notice, not that a person saw it. No chat callback
is offered: a closed chat is not a verified channel.

### Live check, 2026-12-10 (phase 2)

Against `MCamner/mq-agent#492` in an isolated root with macOS notifications
enabled: the task completed in one observation, one report and one delivery
were written, the notice was delivered on the first attempt, and a second run
neither observed, reported nor notified again. The derived check-run link
answers HTTP 200.

## Operations (phase 3)

### Scheduler registration

mq-agent never reads launchd. A scheduler installer records its promise:

```sh
mq-agent follow-up scheduler register --interval 300   # on install/enable
mq-agent follow-up scheduler unregister                # on disable/uninstall
```

The interval is 60–3600 s. Registering the same interval again keeps the
original time, so an installer that re-registers at every login cannot hide a
stale scheduler. Every `follow-up run` writes a heartbeat with a run id, its
start, finish, observation and delivery counts (`null` with `--no-deliver`) and
the number of problems. A run only finishes its own heartbeat, so overlapping
runs cannot mark each other done. Heartbeat writes are best effort: if one
fails, `run` warns on stderr and still does its work.
From the registration and the heartbeat, the scheduler state is:

| State | Meaning | Severity |
| --- | --- | --- |
| `disabled` | No registration. Valid; `run` can still be used by hand. | info, or warning if tasks are active |
| `never_ran` | Registered, no run yet, still within the limit. | — |
| `ok` | Last run started within the limit. | — |
| `running` | A run started after registration and has not finished, within the limit. | info |
| `stale` | No run started within the limit. | broken |
| `stuck` | A run started after registration and did not finish within the limit: hung or crashed. | broken |

The limit is three intervals, at least 15 minutes.

### Installer and view

`macos-scripts` owns the LaunchAgent `se.mq.follow-up`, which runs
`mq-agent follow-up run` every N seconds:

```sh
mqlaunch follow-up install --interval 300   # write, load, then register
mqlaunch follow-up disable                  # unload, unregister; plist kept
mqlaunch follow-up enable                   # load again, register
mqlaunch follow-up uninstall                # unload, unregister, remove plist
mqlaunch follow-up status                   # launchd state + follow-up doctor
```

`disable` also sets launchd's persistent disabled override, so the kept plist
is not loaded again at the next login. None of these commands deletes tasks or
reports. `mq-hal follow-up [--json]` shows `follow-up status --json` as
received; it never opens the store and never changes a task.

### Status and doctor

`follow-up status --json` returns `mq.follow-up-status.v1`, the structured
result for HAL: overall verdict, scheduler state, last heartbeat, enabled
notification channels, task counts per state, up to 200 tasks (open ones
first) with state, target, goal, budget, next check, deadline, last
observation and outcome, last journal reason, latest report and its delivery
status, unreadable task ids, a delivery summary and findings. It contains no
filesystem paths, logs or error text.

`follow-up doctor` prints the same verdict with closed finding codes:
`scheduler_disabled`, `active_tasks_without_scheduler`, `scheduler_stale`,
`run_stuck`, `run_in_progress`, `record_unavailable`, `needs_operator`,
`delivery_failed`, `delivery_overdue` (pending more than an hour past its
retry time), `delivery_unavailable`, `journal_unavailable`,
`heartbeat_unavailable`, `settings_unavailable` and `last_run_problems` (the
last run reported errors). An unreadable file becomes a finding; status and
doctor still return their verdict. Doctor exits 1 only when something is
broken; a disabled scheduler is not broken.

Locks are `flock` leases that the kernel releases when a process dies, so a
lock cannot outlive its holder. A hung process that still holds one shows up
as `run_stuck`.

### Sleep, restart and missed runs

For launchd `StartInterval`, `launchd.plist(5)` states that an interval that
falls while the Mac is asleep, or while the job is still running, is missed.
There is no catch-up burst. The first run after wake comes at the next
interval, not at once. If the next run comes late, each due task is still
observed once, not once per missed interval, and a run makes at most 20 probes
and 20 deliveries. Task state is on disk, so restart and login need nothing
special: the next run continues from the store.

### Troubleshooting

| Symptom | Check |
| --- | --- |
| `scheduler_stale` | Is the job loaded and enabled in the scheduler? Run `follow-up run` by hand and read its exit code. |
| `run_stuck` | A run hung or crashed before finishing. `gh` calls time out after 30 s; look for a hung process, then run `follow-up run` by hand. |
| `last_run_problems` | Run `follow-up run` by hand; the rows marked `error`, `unavailable` or `report_error` say which task or delivery. |
| `record_unavailable` | `follow-up list` names the file. It is kept as it was; repair or move it by hand. |
| `needs_operator` | `follow-up show ID` gives the reason; fix it and `follow-up resume ID`. |
| `delivery_failed` | `follow-up deliveries`; the report is still in `follow-up report ID`. |

### Safe disconnection and retention

Disable the scheduler in its own repo, then `follow-up scheduler unregister`.
This stops new runs only. Tasks, journals, reports and deliveries stay in
`~/.mq/follow-up/v1/`; `follow-up run` still works by hand. Retention is not
automated: nothing is purged. To remove the data, stop the scheduler, check
that no task is active and that no delivery is pending, and delete the
directory yourself.

## Pilot (phase 5)

The pilot proves the read-only MVP with the installed scheduler, against
limits set here before it runs. A metric outside its limit is reported as
such, not re-tuned afterwards. Plan:
[2026-12-10-durable-task-follow-up-phase5](plans/2026-12-10-durable-task-follow-up-phase5.md).

### Limits (interval 300 s)

| Metric | Limit | Measured from |
| --- | --- | --- |
| Stop latency, Mac awake: last required check's `completed_at` (or the PR's `merged_at`) to the report's `result_at` | ≤ 360 s | `follow-up report ID --json`, `gh api repos/O/R/check-runs/RUN_ID` |
| GitHub calls per observation | ≤ 6, all `GET` | gh shim log |
| Observations per task | ≤ `max_checks`; none before `next_check_at` | `follow-up show ID --json` |
| Duplicate observations after restart or login | 0 | journal |
| Reports per stopping point | exactly 1 | `follow-up report ID` |
| Notifications per report | 1; one extra only after a crash between send and receipt | `follow-up deliveries --json` |
| Recovery after restart or login | the task continues at the first run after login, with no manual step | heartbeat, journal |
| Writes to GitHub by the watcher | 0 | gh shim log: no method other than `GET`, no `CMD` row |

While checks are queued or running, and while a `pr_merged` task waits for
the merge, the next check is due after at most 144 s (120 s plus 20 %
jitter), which is shorter than the 300 s interval. So every scheduler run
observes the task, and the result is seen at the first run after it appears:
at most one interval, 300 s, plus 60 s for the run itself and launchd's
timing. Time asleep is excluded: launchd skips intervals during sleep.

Baseline, 2026-12-10, against `MCamner/mq-agent#495`: a `pr_checks_passed`
observation made 4 `GET` calls (pull request, branch, rulesets, check runs)
and a `pr_merged` observation 1. A fifth call (legacy commit statuses) is made
only when a required check is missing from the check runs.

### Counting GitHub calls

`scripts/follow-up-gh-shim.sh` is copied as `gh` into a directory placed
first on PATH when the scheduler is installed. Before each call it logs one
tab-separated line: time, caller pid, method (or `CMD` for a non-`api`
command), API path (or subcommand). Then it execs the real `gh`, so output and
exit code are unchanged and a call killed by mq-agent's 30 s timeout is still
logged. The caller pid is the `mq-agent follow-up run` process: it groups the
calls of one run, and within a run each observation starts with
`repos/O/R/pulls/N`. The log
defaults to `~/Library/Logs/mq/follow-up-gh-calls.log`
(`MQ_FOLLOW_UP_GH_LOG`); the real `gh` is found on PATH outside the shim's
directory, then in `/opt/homebrew/bin` and `/usr/local/bin` (`MQ_REAL_GH`).
It is a pilot tool only; nothing installs it.

```sh
mkdir -p ~/.mq/pilot-bin
install -m 755 scripts/follow-up-gh-shim.sh ~/.mq/pilot-bin/gh
PATH="$HOME/.mq/pilot-bin:$PATH" mqlaunch follow-up install --interval 300
```

A copy, not a link: switching branches in the checkout during the pilot must
not remove the shim. The LaunchAgent's PATH is fixed at install time and
starts with the directory of the `gh` found then, so the scheduler calls the
shim, and the real `gh` is not on that PATH.

### Runbook

1. **Local negative cases**, in an isolated `MQ_FOLLOW_UP_ROOT`, no GitHub
   writes: lost access (`GH_CONFIG_DIR` set to an empty directory, expect
   `auth_required`), offline (expect `waiting_external` with backoff), a
   read-only store (expect `unavailable` and exit 1), and no `osascript` on
   PATH (expect a failed delivery, the task unaffected). For each, compare
   `follow-up status --json` with `mq-hal follow-up`.
2. **Positive pilot**, operator approval required: install the scheduler with
   the shim, open a docs-only pilot PR, `follow-up create` one task with
   `pr_checks_passed` and one with `pr_merged`. While CI runs, the operator
   restarts the Mac or logs out and in. Afterwards check recovery, latency,
   one report, one notification, and that `mq-hal follow-up` matches
   `mq-agent follow-up status`.
3. **GitHub-side negative cases**, operator approval required: push a second
   commit to the pilot PR (expect `head_changed`), a throwaway PR with a
   failing required check (expect `checks_failed`), and `gh run cancel` on a
   pilot run (expect `ci_cancelled`). Close throwaway PRs and delete their
   branches afterwards.
4. **Record** each metric against its limit in this section. Then either
   `mqlaunch follow-up uninstall`, or keep the scheduler by running
   `mqlaunch follow-up uninstall` and `mqlaunch follow-up install` again
   without `~/.mq/pilot-bin` on PATH. Only after that remove
   `~/.mq/pilot-bin/gh`: the installed PATH points there, so removing it
   first would stop every task with `gh_unavailable`.

### Results: local negative cases, 2026-12-10

Runbook step 1. Each case ran the real `mq-agent follow-up run` in its own
isolated `MQ_FOLLOW_UP_ROOT` against `MCamner/mq-agent#495`
(`pr_checks_passed`), with the gh shim counting calls. In every case
`mq-hal follow-up --json` equalled `mq-agent follow-up status --json` apart
from `generated_at`, and no call other than `GET` was made.

| Case | How | Result | GitHub calls |
| --- | --- | --- | --- |
| Lost access | `GH_CONFIG_DIR` set to an empty directory | `needs_operator` / `auth_required` after one call, a report written, doctor `degraded` with `needs_operator`. After `follow-up resume` with access back: `completed`, a second report for the second stopping point. | 1, then 4 |
| Offline | `HTTPS_PROXY` set to a closed local port | `waiting_external` / `network_error`, next check after 68 s. A run before that was `not_due` and made no call. The second failure waited 117 s (the streak doubles the base). With the network back: `completed`. | 1, 0, 1, 4 |
| Read-only store | `tasks/` and `locks/` mode 0500 | task `unavailable` ("cannot write … Permission denied"), run exit 1. After restoring the modes: observed once, `completed`. | 4, then 4 |
| No notification channel | `osascript` not on PATH, macOS notifications enabled | task `completed` unaffected; delivery `failed` as permanent after 1 attempt, no retries; doctor and HAL show `delivery_failed`. | 4 |

Observation: with `locks/` read-only the heartbeat cannot be written either,
so doctor shows the last successful run, not the failed one, and reports no
`last_run_problems`. With a registered scheduler this surfaces as
`scheduler_stale` (broken) once no run has started within the limit (at
least 15 minutes); without one it is visible only in the run's own output
and exit code.

### Results: positive pilot, 2026-12-10

Runbook steps 2 and 3. Setup: the scheduler installed with
`mqlaunch follow-up install --interval 300`, the gh shim first on the
LaunchAgent's PATH, `macos_notification` enabled, the real store.

Install from a non-interactive shell and check the result with
`plutil -p ~/Library/LaunchAgents/se.mq.follow-up.plist`. A first install
through `zsh -ic` let `.zshrc` rebuild PATH, so the plist got
`/opt/homebrew/bin` instead of the shim directory.

**Positive pilot**, `MCamner/mq-agent#499` (docs only, head `f5a250c`): one
`pr_checks_passed` task and one `pr_merged` task, created at 21:16:39Z. The
Mac booted again at 21:18:32Z, while `test` and the macOS gate were still
running. The first scheduler run after login was at 21:24:08Z, with no manual
step. Both tasks went on from their saved state.

| Task | Observations | Stop | Latency |
| --- | --- | --- | --- |
| `pr_checks_passed` | 3 (21:24, 21:29, 21:34) | `completed` / `completion_verified` | 236 s: last required check done 21:30:28Z, result 21:34:24Z |
| `pr_merged` | 9, every 5 minutes through the restart | `completed` / `completion_verified` | 165 s: `merged_at` 22:02:01Z, result 22:04:46Z |

**GitHub-side negative cases**, throwaway draft PRs `#500` and `#501`,
closed unmerged and their branches deleted afterwards:

| Case | How | Stop | Latency |
| --- | --- | --- | --- |
| Changed revision | second commit pushed to `#500` at 23:11:07Z | `failed` / `head_changed` | 259 s from the push |
| Cancelled CI | `gh run cancel` on `#500`'s second head; required checks cancelled by 23:11:38Z | `needs_operator` / `ci_cancelled` | 225 s |
| Failing required check | `#501` with a deliberately failing test; `test` failed 23:15:14Z | `needs_operator` / `checks_failed` | 15 s |

Each negative case stopped at its first observation. The `head_changed`
report carried the new head's cancelled checks as its outcome; fixed in `#502`
(the observer now stops after the pull request call, and the report and status
show no outcome for another head). The two `needs_operator` tasks were then
cancelled by the operator; their reports (`operator_cancel`) were written at
the next run, without notifications.

**Against the limits:**

| Metric | Limit | Measured |
| --- | --- | --- |
| Stop latency, Mac awake | ≤ 360 s | 15–259 s over five stops |
| GitHub calls per observation | ≤ 6, all `GET` | 4 for `pr_checks_passed`, 1 for `pr_merged`; after `#502`, 1 for `head_changed` |
| Observations per task | ≤ `max_checks` | at most 9 of 1440 |
| Duplicate observations after restart | 0 | 0; `checks_used` rose by one per observation in every journal |
| Reports per stopping point | exactly 1 | 7 reports for 7 stopping points |
| Notifications per report | 1 | 5 for the 5 notifying reports, each delivered at the first attempt; none for cancellations |
| Recovery after restart | first run after login, no manual step | yes, 5.6 minutes after boot |
| Writes to GitHub by the watcher | 0 | 0; 33 calls in the shim log, all `GET`, no `CMD` row |

After each stop and after the cleanup, `mq-hal follow-up --json` equalled
`mq-agent follow-up status --json` apart from `generated_at`. The scheduler's
error log stayed empty. No limit was exceeded.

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
* No approval token or mutating action exists in the watcher v1. Observation can never
  authorize a commit, push, merge, model call, workflow resume or memory export.

## Verification

```sh
.venv/bin/python -m pytest tests/test_follow_up_*.py -q
.venv/bin/ruff check mq_agent tests
.venv/bin/mypy mq_agent/follow_up*.py tests/test_follow_up_*.py --ignore-missing-imports
```

Tests use an explicit clock and fabricated revisions only. They cover all 81
state pairs, deadline/budget guards, owner/target immutability, missing and stale
snapshots/checks, future times, wrong SHA/repo/PR, incomplete checks, merge versus
main verification, schema shape and packaging registration. Phase-1 tests add
store modes, symlinks, corrupt files, a lease held by a second process and
released by `SIGKILL`, restart without duplicate observation, backoff, deadline,
budget, stop states, gh error classification and requirement discovery with a
fake `gh`. Phase-2 tests add report identity and bounds, opt-in, retry and
failure budgets, a crash after sending, proof that delivery leaves the task
record untouched, and argument passing to `osascript`. Phase-3 tests cover
every scheduler state, heartbeat counts, findings and their severities, the
status schema and the absence of store paths in it. Phase-5 tests add
full-disk and read-only-store writes: per-task and per-delivery errors, no
temp files, a readable journal, a probe limit that still holds, and no double
observation after recovery. They do not prove provider authenticity, notification delivery or
scheduler availability; the live check above is a single manual run.
