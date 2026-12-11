# MQ Stack Contract Gate

Validates that every repo in the MQ stack declares and maintains a contract manifest.
No API key required. Exits 1 if any repo is BLOCKED or DRIFT.

## Quick start

```bash
mq-agent stack contract-check
mq-agent stack contract-check --json
```

## How it works

For each repo (excluding `mqobsidian`), the gate checks:

| Check | Failure status |
| --- | --- |
| Repo exists locally | BLOCKED |
| `VERSION` file present | BLOCKED |
| `README.md` present | BLOCKED |
| `.mq/repo-contract.json` exists | DRIFT |
| Contract JSON is valid | BLOCKED |
| All required fields present | BLOCKED |
| `contract.version` == `VERSION` file | DRIFT |
| Uncommitted changes or non-main branch | REVIEW |

Status precedence: **BLOCKED > DRIFT > REVIEW > READY**

The command exits 1 if any repo is BLOCKED or DRIFT. REVIEW does not fail the gate.

## Status meanings

* **READY** — contract manifest present, version synced, clean working tree on main.
* **REVIEW** — contract valid but has warnings (uncommitted changes, non-main branch). Does not fail the gate.
* **DRIFT** — contract missing or version not synced with `VERSION` file. Fails the gate.
* **BLOCKED** — hard error: repo not found, no VERSION, no README, invalid JSON, or missing required fields. Fails the gate.
* **SKIPPED** (CI mode only) — repo not present in the CI workspace. Never fails the gate.

## Contract file

Each MQ repo must have `.mq/repo-contract.json`:

```json
{
  "repo": "mq-agent",
  "role": "orchestrator",
  "version": "1.12.0",
  "status": "active",
  "contracts": ["stack_sweep.v1", "contract_gate.v1"],
  "next_focus": ""
}
```

Required fields: `repo`, `role`, `version`, `status`, `contracts`.

**`version` must be kept in sync with the root `VERSION` file.** When you bump VERSION, also update `.mq/repo-contract.json`.

Schema: [`schemas/mq_stack_repo_contract.schema.json`](../schemas/mq_stack_repo_contract.schema.json)

## Optional: `compatibility`

A repo may declare its machine-readable compatibility boundary. The field is
optional and existing contracts stay valid without it.

```json
{
  "compatibility": {
    "protocols": { "mcp_api": "1.x-fastmcp" },
    "dependencies": { "mcp": ">=1.27.1,<2" },
    "produces": ["mq-mcp.tool-surface.v1"],
    "consumes": ["mq.feedback.v1"]
  }
}
```

`mq-agent stack compatibility` reads it and distinguishes two states:

| State | Finding | Blocks release |
|---|---|---|
| No `compatibility` block | `MQC009_COMPATIBILITY_METADATA_MISSING` (WARN) | No |
| Block contradicts `pyproject.toml` | `MQC011_DECLARED_DEPENDENCY_MISMATCH` (FAIL) | Yes |
| Range allows a major the protocol track excludes | `MQC012_PROTOCOL_CONTRADICTS_RANGE` (FAIL) | Yes |

Missing metadata is expected during rollout and never blocks. Metadata that
disagrees with the repo's own dependency declaration does block — a contract
that lies is worse than no contract.

`dependencies` is compared as a normalised specifier set, so `>=1.27.1,<2` and
`<2,>=1.27.1` are treated as the same boundary.

### Which dependencies get assessed

The gate does not read a fixed list. It assesses:

* every dependency declared by **two or more** repos — the only ones that can
  disagree across a repository boundary; and
* every dependency **named in any repo's `compatibility` block**, plus `mcp`,
  which is critical by default because it is the dependency the original
  incident was about.

The second group is *critical*, and it is the only group that raises
`MQC005_DECLARED_RANGE_UNBOUNDED` and `MQC009_COMPATIBILITY_METADATA_MISSING`.
Nearly every `>=` range in the stack is technically unbounded; warning about all
of them would bury the one dependency the stack declared as mattering. Declaring
a boundary in one repo makes that dependency critical **stack-wide** — the
exposure lives in whichever repo left its range open, not in the repo that
declared its own.

Discovered-but-not-declared dependencies are still assessed for proven pairwise
incompatibility (`MQC006`, `MQC007`). Those need no declaration to be true.

## Versioned JSON contracts

`produces` falls back to the contract's own `contracts` list when no
`compatibility.produces` is declared, so every repo already contributes its
produced contracts — including the shell and Node repos, whose Python status is
`SKIPPED`.

Contract ids are matched on family and version with separators normalised:
mq-agent reads mqobsidian's `inbox-manifest.v1` while mqobsidian registers it as
`inbox_manifest.v1`. Both spellings resolve to the same contract; matching raw
strings would report a correctly wired contract as produced by nobody.

| State | Finding | Blocks release |
|---|---|---|
| Consumed contract nobody produces | `MQC013_CONTRACT_UNPRODUCED` (WARN) | No |
| Producer moved to `X.v2`, consumer still on `X.v1` | `MQC018_CONTRACT_VERSION_SKEW` (FAIL) | Yes |

The two are separated because the diagnoses differ. An unproduced contract may
simply be owned outside this stack. A producer that changed version underneath
its consumer is a break with a named cause on both sides, so the finding
implicates both repos and blocks both.

Unlike `MQC013`, a skew is reported even from a narrowed inventory: it needs
both halves present to be observed at all, so seeing it is already proof.

### `import_probes`

A repo may declare the statements that prove its contract still holds against a
freshly resolved dependency:

```json
{
  "compatibility": {
    "import_probes": { "mcp": "from mcp.server.fastmcp import FastMCP" }
  }
}
```

Any Python statement works, so a repo can smoke its own contract rather than
only its imports. Repos that declare nothing get the default probe above;
declaring an empty object opts out.

## What blocks merge and release

`mq-agent stack compatibility` maps its verdict onto exit codes:

| Status | Exit | Meaning | Blocks |
|---|---|---|---|
| `PASS` | 0 | Everything assessed, nothing wrong | No |
| `SKIPPED` | 0 | Nothing to assess | No |
| `WARN` | 0, or 1 with `--strict` | A real observation that is non-blocking during rollout | No |
| `FAIL` | 2 | A proven incompatibility | Yes |
| `UNAVAILABLE` | 3 | The check could not be run | Yes, in CI |
| — | 130 | Interrupted before a verdict | — |

Every finding carries `blocks_release`, and only `FAIL` findings set it. WARN
and UNAVAILABLE never block on their own.

**Where that is enforced today:**

* `.github/workflows/mq-stack-gate.yml` — the push-to-`main` job and the
  nightly job fail on a `FAIL`, and the nightly also fails on `UNAVAILABLE`.
* `mq-agent stack release-check` — a repository implicated in a blocking
  finding is reported `NO-GO` with the finding as its blocker. The verdict
  appears under `compatibility` in the JSON output.
* `mq-agent ship status|proof|audit` — a blocking finding for that repository
  becomes a `COMPATIBILITY_BLOCKED` blocker, so the release state resolves to
  `BLOCKED` and the recommended next action is the compatibility command.
  `checks.compatibility` is that repository's own verdict, read from the
  checkout under review rather than from its configured path; the whole-stack
  status sits beside it in `checks.evidence.compatibility.stack_status`.

Both release surfaces run the **static** check only: no network, no resolution.
A report that could not be produced is `UNAVAILABLE` and blocks nothing — a
gate that cannot run must not refuse every release.

A finding that implicates two repositories blocks both. `repo` names one of
them so the message reads naturally; `repos` lists every repository the finding
implicates, and that is what the release gates key on.

`UNAVAILABLE` deserves the emphasis: it is not a pass. A missing sibling repo
locally is expected and harmless, but an explicitly requested `--fresh-resolve`
that could not reach the registry has assessed nothing, and the nightly job
fails on it deliberately.

`SKIPPED` is the separate case: the repository was read successfully and simply
has nothing this gate assesses. `mqlaunch` (shell), `mq-hal` (shell) and
`mq-ums` (Node) declare no Python dependencies, so they are outside its reach
by design rather than by failure. Reporting them as `UNAVAILABLE` would exit 3
and fail CI for repositories the gate was never going to cover, and it would
mask the repos whose check genuinely did not run.

| Finding | Severity | Blocks release |
|---|---|---|
| `MQC002_CONTRACT_MISSING` | WARN | No |
| `MQC003_CONTRACT_INVALID` | WARN | No |
| `MQC005_DECLARED_RANGE_UNBOUNDED` | WARN | No |
| `MQC006_LOCKED_OUTSIDE_DECLARED` | FAIL | Yes |
| `MQC007_DECLARED_RANGES_DISJOINT` | FAIL | Yes |
| `MQC008_PROTOCOL_TRACK_MISMATCH` | WARN, or FAIL when the repos are wired together | Only as FAIL |
| `MQC009_COMPATIBILITY_METADATA_MISSING` | WARN | No |
| `MQC011_DECLARED_DEPENDENCY_MISMATCH` | FAIL | Yes |
| `MQC012_PROTOCOL_CONTRADICTS_RANGE` | FAIL | Yes |
| `MQC013_CONTRACT_UNPRODUCED` | WARN | No |
| `MQC015_RESOLVED_DIFFERS_FROM_LOCKED` | WARN | No |
| `MQC016_IMPORT_PROBE_FAILED` | FAIL | Yes |
| `MQC017_RESOLVE_CONFLICT` | FAIL | Yes |
| `MQC018_CONTRACT_VERSION_SKEW` | FAIL | Yes |
| `MQC019_TOOL_NOT_PRODUCED` | FAIL, or WARN for an optional tool | Only as FAIL |
| `MQC020_TOOL_SAFETY_ESCALATED` | FAIL | Yes |
| `MQC021_TOOL_ARGUMENT_UNDECLARED` | FAIL, or WARN for an optional argument | Only as FAIL |
| `MQC022_TOOL_REQUIRED_ARGUMENT_UNSENT` | FAIL | Yes |
| `MQC023_TOOL_SURFACE_UNAVAILABLE` | SKIPPED when absent, FAIL when invalid | Only as FAIL |
| `MQC024_TOOL_SURFACE_LIVE_DRIFT` | `--live` only: WARN on drift, UNAVAILABLE when the server does not answer | No |
| `MQC004_DEPENDENCY_SOURCE_MISSING` | SKIPPED | No |
| `MQC001`, `MQC010`, `MQC014` | UNAVAILABLE | No, but never green |

Finding codes are append-only within `mq.stack-compatibility.v1`.

### MCP tool contracts (MQC019–MQC023)

mq-agent declares the MCP tools it calls in `schemas/mcp_tool_requirements.json`.
The file ships in the wheel. Each entry gives the tool's producer, the highest
ADR-003 class the calling flow accepts, and the arguments it sends.
`tests/test_mcp_tool_requirements.py` holds the file to the code. It reads every
literal tool name passed to a bridge call and every workflow-template step, and
it records what each bridge helper actually sends.

Each inventoried producer publishes `contracts/tool_surface.v1.json`
(`mq-mcp.tool-surface.v1`), generated from its in-process registry. The gate
compares the two files and never asks a running server, because a running
server can lag `main`. A producer that publishes no surface yet is `SKIPPED`:
nothing to assess, and it cannot lift a clean stack to a non-zero exit.
Arguments the workflow runner adds to every step (`repo_path`, `repo_name`) are
`context_arguments`. They count as sent for required parameters and are never
reported as undeclared, because FastMCP ignores arguments a tool does not take.

`--live` adds one optional comparison (MQC024). For each producer that has a
committed surface, it reads the running server's `/tools` and
`/runtime-identity`. It reports tools that are not running, running tools that
are not committed, and class or parameter differences, together with both
commits. This catches a server started from a stale checkout. Drift is WARN. A
server that does not answer is listed as UNAVAILABLE but changes no status.
Neither blocks a release, and the committed files remain the source of truth.

## Where the gate runs

* **Pull requests** — not run. Only the mq-agent checkout exists there, so
  every sibling would report `UNAVAILABLE` and the gate would say nothing.
* **Push to `main`** — the static check, with every stack repo checked out.
* **Nightly and manual dispatch** — the static check plus
  `--fresh-resolve`, which needs a package registry.

```bash
mq-agent stack compatibility                  # declared and locked versions
mq-agent stack compatibility --fresh-resolve  # what a new install would select
mq-agent stack compatibility --strict         # WARN exits 1
mq-agent stack compatibility --live           # also compare running MCP servers (WARN only)
mq-agent stack compatibility --all            # whole stack, not just the MCP slice
```

## Example output

```text
MQ Stack Contract Gate

  macos-scripts        READY
  mq-agent             READY
  mq-mcp               READY
  repo-signal          READY
  mq-hal               DRIFT  missing .mq/repo-contract.json
  mq-image-analyze     READY
  mq-ums               READY
  atlas-one            READY

✗ Stack contract: NOT READY
  → mq-hal: missing .mq/repo-contract.json
```

## JSON output

```bash
mq-agent stack contract-check --json
```

```json
{
  "overall": "NOT READY",
  "reasons": ["mq-hal: missing .mq/repo-contract.json"],
  "repos": [
    {"name": "mq-agent", "status": "READY", "reason": ""},
    {"name": "mq-hal",   "status": "DRIFT", "reason": "missing .mq/repo-contract.json"}
  ],
  "checked_at": "2026-06-10T10:00:00+00:00"
}
```

## Typical workflow

When releasing a new version of any MQ repo:

```bash
# 1. Bump VERSION
echo "1.12.0" > VERSION

# 2. Update the contract version to match
jq '.version = "1.12.0"' .mq/repo-contract.json > /tmp/c.json && mv /tmp/c.json .mq/repo-contract.json

# 3. Run the gate
mq-agent stack contract-check
```

## CI mode

In GitHub Actions only the repo under test is checked out — the sibling repos
in `~/` do not exist. Running the gate plainly there would report every sibling
as BLOCKED. The `--ci` flag fixes this:

```bash
mq-agent stack contract-check --ci --json
mq-agent stack release-check --ci --json
```

In CI mode:

* A repo missing from the workspace is reported as **SKIPPED** and never fails the gate.
* The CI checkout itself is detected via its directory name (the checkout
  directory equals the repo name) and is **fully validated** — version sync,
  required fields, README. A DRIFT or BLOCKED in the checked-out repo still
  exits 1.
* The JSON output gains a `mode` field (`"ci"` or `"local"`).

The repo ships `.github/workflows/mq-stack-gate.yml` with two jobs:

* **`pr-gate`** (pull requests and push to `main`) — fast, isolated: runs
  both gates with `--ci` so the PR is judged only on the mq-agent checkout.
  Unrelated drift in a sibling repo cannot fail an mq-agent PR. It is a
  required check, so it also runs on the merge commit; without it a merge
  commit cannot be verified (`mq-agent follow-up --completion main_verified`).
* **`full-stack-gate`** (push to `main`, nightly cron, manual dispatch) —
  checks out every MQ stack repo, links them into the expected home layout,
  and runs both gates without `--ci`, validating the whole stack.

```yaml
- name: Stack contract gate
  run: mq-agent stack contract-check --ci --json

- name: Stack release gate
  run: mq-agent stack release-check --ci --json
```

This means a version bump that forgets to update `.mq/repo-contract.json`
fails the PR before it can merge, while stack-wide drift is still caught on
`main` and in the nightly run.

## Companion commands

```bash
mq-agent stack sweep          # score every repo
mq-agent stack report         # score + trend + ready
mq-agent stack release-check  # VERSION/CHANGELOG/branch gate
mq-agent stack release-notes  # commits since last tag
mq-agent stack contract-check # contract manifest gate  ← this command
```
