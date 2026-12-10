# Durable Task Follow-up Phase 5 Implementation Plan

## Goal

Prove the read-only follow-up MVP (phases 0–3) with deterministic gap tests and
a measured live pilot against limits set beforehand, then release it.

## Owner repo

mq-agent

## Secondary repos

- macos-scripts (`mqlaunch follow-up`, used as-is in the pilot)
- mq-hal (`mq-hal follow-up`, used as-is in the pilot)

## Architecture boundary

- mq-agent owns follow-up state, the cycle, reports, deliveries, status and
  the pilot record.
- macos-scripts owns the LaunchAgent only; no change planned.
- mq-hal owns the read-only view only; no change planned.
- mq-mcp and mqobsidian are not touched.
- Phase 4 (write actions) is out of scope: the watcher makes no repo or cloud
  write at any point in this plan.

## Non-goals

- No phase 4 continuation actions, no merge by the watcher.
- No retention or purge.
- No change to the `main_verified` workflow problem in mq-agent's own CI
  (the required check is skipped on push to `main`); the pilot uses
  `pr_checks_passed` and `pr_merged`, and the limitation stays documented.
- No new scheduler or HAL features.

## Current state (verified 2026-12-10)

| Roadmap item | State |
| --- | --- |
| Deterministic tests: clock, adapters, state, backoff, concurrency, deadlines, notifications | Covered by `tests/test_follow_up_*.py` (124 test functions). Gap: a disk write error (`OSError`, e.g. `ENOSPC`) during a run is not caught by `run_cycle` and is untested. |
| Controlled live run through restart | Not done. Phase 1–2 live checks were single manual runs in an isolated root, without launchd. |
| Negative cases | Offline done live (phase 1). Lost access, changed revision, failed and cancelled CI, disk error and unavailable notification channel: deterministic only or not at all. |
| Measured latency, calls, recovery, duplicates; limits before pilot | Not done. |
| Contracts and consumers registered | Done: five schemas in mq-agent `contracts`; mq-hal consumes `mq.follow-up-status.v1`. |
| Ship MVP | Not done. The installed uv tool predates follow-up. |

## Approval gates

- Before file writes: no (local code, tests and docs in mq-agent)
- Before commit: yes
- Before push/merge: yes
- Before live actions: yes, separately for each of:
  - installing the LaunchAgent in the real launchd (`mqlaunch follow-up install`)
  - opening pilot PRs and pushing to them on GitHub
  - a deliberately failing check and a cancelled workflow run on GitHub
  - the operator's machine restart (the operator does it)
- Before release (tag, GitHub release, uv tool reinstall): yes

## Test gates

```bash
.venv/bin/python -m pytest tests/test_follow_up_*.py -q
.venv/bin/ruff check mq_agent tests
.venv/bin/mypy mq_agent/follow_up*.py tests/test_follow_up_*.py --ignore-missing-imports
.venv/bin/python -m pytest -q          # full suite before each PR
```

## Pilot limits (set before the pilot, interval 300 s)

| Metric | Limit | Source |
| --- | --- | --- |
| Stop latency: GitHub `completed_at` (or merge time) → stopping observation, Mac awake | ≤ 360 s (one 300 s interval + 60 s; the 144 s maximum wait while checks run is shorter than the interval) | report `result_at` vs check-run `completed_at` |
| GitHub calls per observation | ≤ 6, all GET | counting `gh` shim on PATH |
| Observations per task | ≤ `max_checks`; none while not due | journal |
| Duplicate observations after restart | 0 | journal |
| Reports per stopping point | exactly 1 | `follow-up report` |
| Notifications per report | 1; at most 1 extra only after a crash between send and receipt | delivery record |
| Recovery after restart/login | task continues at the first run after login, no manual step | heartbeat, journal |
| Writes to repo or cloud by the watcher | 0 | `gh` shim log (method) |

A metric outside its limit is reported as such, not re-tuned after the fact.

## Rollback

- Code: revert the task's squash commit.
- Pilot: `mqlaunch follow-up uninstall` removes the job and plist; follow-up
  data stays in `~/.mq/follow-up/v1/` and can be removed by hand once no task
  is active. Pilot PRs are closed and their branches deleted.
- Release: follow the existing release flow; a bad release is superseded by a
  patch release, never by moving a tag.

---

### Task 1: Disk write errors are reported per task, not fatal to the run

**Purpose:** roadmap negative case "diskfel". An `OSError` from an atomic write
or a journal append must not abort the whole run or leave a record and journal
that disagree.

**Files:**

- Modify: `mq_agent/follow_up_store.py` (wrap write-side `OSError` as `FollowUpStoreError`)
- Modify: `mq_agent/follow_up_cycle.py` only if the store change is not enough
- Modify: `tests/test_follow_up_store.py`, `tests/test_follow_up_cycle.py`

**Steps:**

1. Write failing tests: `ENOSPC`/`EROFS` on record save, on event append and on
   report write; the run continues with the other tasks, the failing task shows
   `unavailable`/`error`, the temp file is removed, and a rerun after the disk
   recovers observes at most once more and never twice for the same due time.
2. Make the minimal change.
3. Run the test gates.
4. Ask before commit.

**Expected result:** a full disk produces per-task errors and a doctor finding,
never a traceback or a half-written state.

**Commit suggestion:** `fix(follow-up): report disk write errors per task`

### Task 2: Pilot runbook and limits in the docs

**Purpose:** set the limits before the pilot (roadmap requirement) and make the
pilot repeatable.

**Files:**

- Modify: `docs/DURABLE_TASK_FOLLOW_UP.md` (new section "Pilot (phase 5)")
- Create: `scripts/follow-up-gh-shim.sh` (logs method and path of each `gh`
  call, then execs the real `gh`; pilot only, not installed)
- Create: `tests/test_follow_up_gh_shim.py`

**Steps:**

1. Add the limits table above, the measurement method and the exact pilot steps.
2. Add the shim with a smoke check that it passes arguments and exit codes
   through unchanged and rejects nothing.
3. Ask before commit.

**Commit suggestion:** `docs(follow-up): set pilot limits and runbook`

### Task 3: Local negative cases under the real binary (no GitHub writes)

**Purpose:** live negative cases that need no GitHub write, in an isolated
`MQ_FOLLOW_UP_ROOT`.

**Cases:** lost access (`GH_CONFIG_DIR` pointing at an empty directory →
`auth_required`), offline under the scheduler, read-only store directory (disk
error), notification channel unavailable (`osascript` not on PATH).

**Expected result:** each case reaches the documented state; doctor and
`mq-hal follow-up` show the same state; nothing is written to GitHub.

### Task 4 (approval): Install the LaunchAgent and run the positive pilot

**Steps:**

1. `mqlaunch follow-up install --interval 300` with `MQ_AGENT_BIN` at the
   repo checkout, gh shim on the job's PATH.
2. Open a docs-only pilot PR in mq-agent (it can carry the pilot record from
   Task 6) and `follow-up create` with `pr_checks_passed`; a second task with
   `pr_merged`.
3. While CI runs: the operator restarts the Mac (or at least logs out and in).
4. Verify: the task continues after login without a manual step, stops within
   the latency limit, one report, one notification; `mq-hal follow-up` and
   `mq-agent follow-up status` agree.

### Task 5 (approval): GitHub-side negative cases

**Cases:** changed revision (push a second commit to the pilot PR →
`head_changed`), failing required check (throwaway PR with a deliberately
failing test → `checks_failed`), cancelled CI (`gh run cancel` →
`ci_cancelled`). Throwaway PRs are closed and their branches deleted afterwards.

### Task 6: Record the measured results

**Files:**

- Modify: `docs/DURABLE_TASK_FOLLOW_UP.md` (pilot results per metric, against limit)
- Modify: `ROADMAP.md` (phase 5 items, phase 3 acceptance)

**Commit suggestion:** `docs(follow-up): record phase 5 pilot results`

### Task 7 (approval): Release the MVP

**Steps:** follow the release-readiness flow (version surfaces, CHANGELOG,
release-check, tag, GitHub release), reinstall the uv tool, then verify that
`mq-hal follow-up` works without `MQ_AGENT_BIN`.

**Gate:** only if Tasks 1–6 are done and no limit is exceeded without an
explanation the operator accepts.
