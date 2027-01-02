# mq-agent

[![Tests](https://github.com/MCamner/mq-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/MCamner/mq-agent/actions)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-v1.43.0-brightgreen)](https://mcamner.github.io/mq-agent/)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue)](https://mcamner.github.io/mq-agent/)

Terminal-native AI agent orchestrator for the mq ecosystem.

## 30 second demo

```bash
mq-agent doctor                    # check environment
mq-agent score .                   # README + publish score (no API key)
mq-agent audit . --dry-run         # repo audit plan
mq-agent release-check --dry-run   # release readiness plan
```

```mermaid
flowchart TD
    A[mqlaunch] --> B[mq-agent]
    B --> C[mq-hal\nreasoning]
    B --> D[mq-mcp\ntool layer]
    B --> E[repo-signal\nrepo intel]
    B --> F[Planner]
    B --> G[Executor]
    B --> H[Verifier]
    B --> I[Memory]
    B --> J[Safety]
```

Screenshots/gallery: the GitHub Pages demo page shows the current command
surface and release proof.

## MQ stack architecture

`mq-agent` orchestrates; the whole-stack architecture and memory loop are
documented in mqobsidian (source of truth):
[docs/architecture/mq-stack.md](https://github.com/MCamner/mqobsidian/blob/main/docs/architecture/mq-stack.md).

## Feedback Engine

v1.30 adds an evidence-first active-versus-shadow loop for context selection.
The shadow path is zero-effect: it measures candidate context without changing
the production prompt, routing, tools, repository, durable memory, approvals or
task result.

```bash
mq-agent feedback status
mq-agent feedback run --task-class repo-review --repo . --task "review release boundaries"
mq-agent feedback compare <feedback-run-id> --fixture path/to/relevance-fixture.json
mq-agent feedback candidates
mq-agent feedback report --task-class repo-review --since 30d --json
```

```mermaid
flowchart LR
    T[repo-review task] --> A[active context]
    T --> S[shadow context]
    A --> E[immutable evidence]
    S --> E
    E --> C[deterministic comparison]
    C --> P[reviewable candidate]
    P --> H[human review]
    C --> X[JSON / MCP / HAL / mqlaunch]
```

Operational metrics alone do not prove a candidate is better. A
`CANDIDATE_BETTER` verdict requires explicit deterministic relevance
evidence, and candidates never activate production policy automatically.

See [Feedback Engine](docs/FEEDBACK_ENGINE.md) and the
[client contract](docs/feedback-engine-clients.md).

## Agent entrypoints

This README is the human-facing canonical project document and is intentionally
complete. Agents should not use it as their first-read surface — read the thin,
instructional entrypoints instead:

- `AGENTS.md` — Codex entrypoint (MQ memory read-order)
- `CLAUDE.md` — Claude Code entrypoint (MQ memory read-order)
- `.mq/context/repo-card.md` — repo identity, role, owns / does-not-own
- `.mq/context/integration-map.md` — reads-from / writes-to / use-when
- `.mq/context/task-pack.md` — task-specific context, generated per task (not committed)

How agents should read MQ memory — read order, truth boundary, and token
budgets — is defined by the `mqobsidian` context contract: see `mqobsidian`
`docs/CONTEXT_CONTRACT.md` and `docs/TOKEN_BUDGET.md`. `mqobsidian` owns the
contract; `mq-agent` is a consumer.

## Skill selection

Select existing skills for a task with local, deterministic routing:

```bash
mq-agent skills route "fix CI and open PR" --repo mq-agent --target codex --explain
```

Supports `--json`, observed Codex/Claude discovery, and required safety skills.
Requires mqobsidian's skill-selection contracts. See [Skill Selection](docs/SKILL_SELECTION.md).

## Shared task queue

Coordinate Codex and Claude work with explicit ownership and separate worktrees:

```bash
mq-agent queue add "Fix the CI failure" --repo . --budget-minutes 60 --json
mq-agent queue claim TASK_ID --owner codex --json
mq-agent queue show TASK_ID --json
```

Pause/resume retains the reservation; structured handoffs name the next agent.
Completion requires a fresh passing `verify-changes` receipt. The queue does not
start agents automatically. Explicit background execution is available through
`mq-agent queue worker start TASK_ID --agent codex --model MODEL --seconds 600 --confirm`
(or `--agent claude --max-cost-usd 2`). Both agents discover the shared
`mq-agent-worker` skill. See [Durable agent worker](docs/AGENT_WORKER.md) and
[Shared task queue](docs/TASK_QUEUE.md).

## CodeGraph measurement

Count one CodeGraph lookup against reading the source files in full:

```bash
mq-agent codegraph measure "trace render_pack" --repo ../mqobsidian \
  --symbol render_pack --baseline scripts/generate-context-pack.py
```

See [CodeGraph measurement](docs/CODEGRAPH_MEASURE.md).

## Why

Most AI coding tools either wrap a model around shell commands or hide execution behind a chat UI.

mq-agent is different: it treats agent work as a controlled terminal workflow with explicit planning, tool routing, verification, memory and safety gates. Every action is traceable, every operation is gated, and the model never runs unsupervised.

## Use cases

mq-agent is useful when you want to:

- audit a repository before publishing
- generate a release readiness plan with explicit approval gates
- score README and publish quality without an API key
- inspect and fix CI failures with AI-generated steps
- run safe terminal workflows where the model cannot act without permission
- combine repo-signal, mq-mcp and mq-hal into one local agent workflow

## What it is

Not an AI wrapper script. An actual orchestrator with:

| Layer        | Responsibility               |
|--------------|------------------------------|
| **Planner**  | Decomposes goals into steps  |
| **Executor** | Runs steps through tools     |
| **Verifier** | Checks each result with AI   |
| **Memory**   | Session + persistent state   |
| **Safety**   | Enforces operation modes     |

## Quick start

```bash
# Install
uv pip install -e ".[dev,signal]"

# Check environment
mq-agent doctor

# Score a repo (no API key needed)
mq-agent score .

# AI-backed repo assessment (local Qwen via Ollama by default)
mq-agent signal .

# Read-only audit
mq-agent audit .
```

## Development flow

`main` is protected. Use a branch and pull request for all development and
release-prep changes:

```bash
git switch -c chore/release-vX.Y.Z
mq-agent release-check --dry-run
git push -u origin chore/release-vX.Y.Z
gh pr create --base main --head chore/release-vX.Y.Z
```

Merge the PR only after CI is green. Create release tags from the merged
`main` commit.

## Install

### Local development

```bash
uv pip install -e ".[dev,signal]"
```

### From GitHub

```bash
pipx install git+https://github.com/MCamner/mq-agent.git
```

### PyPI (planned)

```bash
pipx install mq-agent   # coming soon
```

Planning and verification default to local `qwen3.5:9b` via Ollama and need no
OpenAI credentials. Select `MQ_AGENT_PROVIDER=openai` explicitly for cloud
planning; OpenAI-backed commands, including mq-mcp reviews, require OpenAI
credentials. `score`, `doctor`, `repo-summary` and `tools` work without them.

## Demo

```text
$ mq-agent score .
╭──────────────────────── README Score ─────────────────────────╮
│ README score: 100/100  [██████████]                           │
│ ✓ title  ✓ install  ✓ usage  ✓ examples  ✓ badges            │
│ ✓ license  ✓ roadmap  ✓ contributing  (none missing)          │
╰───────────────────────────────────────────────────────────────╯
╭──────────────────── Publish Checklist ────────────────────────╮
│ Publish checklist: 16/16  [PASS]                              │
│ Repo looks publish-ready from the static checklist.           │
╰───────────────────────────────────────────────────────────────╯
```

See [docs/DEMO.md](docs/DEMO.md) for the full end-to-end walkthrough.

## CLI

```bash
mq-agent audit .                   # Read-only repo audit
mq-agent release-plan              # Show release plan
mq-agent release-check             # Validate release readiness (suggest mode)
mq-agent release-check --approve   # Execute checks
mq-agent ship status --target 1.25.0 # Read-only release decision
mq-agent ship proof --target 1.25.0  # Release evidence
mq-agent ship audit --target 1.25.0  # Post-release audit
mq-agent repo-summary .            # Quick repo overview
mq-agent run "pytest" --approve    # Safe shell execution
mq-agent fix-ci                    # Diagnose CI failures
mq-agent doctor                    # Check environment
mq-agent tools                     # List registered tools
mq-agent tools --mcp               # Include discovered MCP tools
mq-agent tools --describe <name>   # Show tool metadata and safety class
mq-agent mcp status                # Check mq-mcp reachability and tool counts
mq-agent mcp tools                 # List all MCP tools with safety classes
mq-agent run-tool <tool>           # Run an MCP tool through safety gates
mq-agent review file <path>        # Review one file through mq-mcp
mq-agent review diff               # Review current diff through mq-mcp
mq-agent review repo [path]        # Review repo through mq-mcp
mq-agent review file <path> --fast # Prefer Class A tools (mq-mcp routes)
mq-agent review diff --fast
mq-agent review file <path> --architecture-image docs/arch.png
mq-agent learn status              # Check mq-mcp learn system
mq-agent learn search <query>      # Search learned review patterns
mq-agent learn explain <pattern>   # Fetch pattern explanation
mq-agent dashboard                  # Operator snapshot: stack, brain, Ollama, contracts
mq-agent stack loop                 # Controlled autonomous stack loop
mq-agent stack loop --execute --approve
mqlaunch agent → 19                 # Manual stack loop plan from the menu
mq-agent tui                       # Launch Textual dashboard

# Examples of commands with explicit --dry-run support
mq-agent audit . --dry-run
mq-agent run-tool read_repo_file --arg path=README.md --dry-run
```

Review commands are pass-through orchestration for mq-mcp review tools. They
route to `review_file`, `review_diff`, `review_repo`, or supported risk review
tools through `MCPBridge`; mq-agent does not implement local review logic,
severity scoring, architecture reasoning, or risk classification.

## Safety modes

```text
read-only   → only read tools allowed
suggest     → plan shown, nothing executed (default for most commands)
execute     → runs after safety check (requires --approve for destructive ops)
dangerous   → no restrictions (requires explicit flag)
```

## Architecture

```text
mq_agent/
├── core/
│   ├── state.py          # AgentState, PlanStep, SafetyMode, StepStatus
│   ├── planner.py        # Plan generation via selected provider
│   ├── executor.py       # Tool routing + safety enforcement
│   ├── verification.py   # Result verification via selected provider
│   ├── memory.py         # Session + persistent memory
│   └── safety.py         # Safety gate (mode enforcement)
├── tools/
│   ├── git_tools.py      # git_status, git_log, git_diff, git_branch, git_remote
│   ├── shell_tools.py    # run_command (blocked pattern list)
│   ├── repo_tools.py     # repo_summary, list_files, read_file, find_files
│   ├── signal_tools.py   # repo_scan, repo_readme_score, repo_publish_checklist, repo_analyze
│   └── mcp_bridge.py     # HTTP bridge to mq-mcp
├── agents/
│   ├── audit_agent.py    # Repo audit (read-only)
│   ├── release_agent.py  # Release validation
│   ├── ci_agent.py       # CI failure diagnosis
│   ├── docs_agent.py     # Documentation audit
│   └── signal_agent.py   # repo-signal static scan + AI improvement plan
├── tui/
│   └── app.py            # Textual dashboard
├── prompts/
│   ├── planner.md        # System prompt for Planner
│   └── verifier.md       # System prompt for Verifier
└── tasks/
    ├── release.yaml      # Declarative release task
    ├── audit.yaml        # Declarative audit task
    └── fix_ci.yaml       # Declarative CI fix task
```

## Proof

- 408+ tests pass — `uv run pytest -v` — no OpenAI calls required
- `mq-agent score .` — 100/100 README, 16/16 publish checklist [PASS]
- `mq-agent doctor` — all required checks pass
- `mq-agent audit . --dry-run` — safe, read-only plan generation
- `mq-agent signal . --dry-run` — repo-signal assessment without execution
- Safety modes documented and enforced — dangerous patterns blocked at tool level
- `--dry-run` and `--json` are command-specific; check `mq-agent <command> --help`.
  For example, `doctor` supports neither flag; `tools` supports `--json` but not `--dry-run`.

```bash
uv run pytest tests/ -v
```

## Docs

- [Command reference](docs/COMMANDS.md)
- [Command surface](docs/COMMAND_SURFACE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [MQ control plane](docs/MQ_CONTROL_PLANE.md)
- [Memory engine](docs/MEMORY_ENGINE.md)
- [Safety contract](docs/SAFETY_CONTRACT.md)
- [Ollama-backed learn extraction](docs/LEARN_OLLAMA.md)
- [mq ecosystem](docs/MQ_ECOSYSTEM.md)
- [Skills](SKILLS.md)
- [Examples](docs/EXAMPLES.md)
- [Safety](docs/SAFETY.md)
- [Roadmap](docs/ROADMAP.md)
- [Release checklist](docs/RELEASE_CHECKLIST.md)
- [Release cockpit](docs/RELEASE_COCKPIT.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

## v1.25.0 development status

- [x] Read-only `ship status`, `ship proof`, and `ship audit`
- [x] Versioned `mq_release_cockpit.v1` JSON contract
- [x] Deterministic release states, bounded blockers, and one next action
- [x] Existing `stack release` remains the release engine

## Hybrid Retrieval v2 evidence collection status

Real-run collection is now a separate content-addressed layer over the v2
measurement engine.

- [x] `mq.hybrid-retrieval-suite.v1` describes operator-selected task cases
- [x] `mq.hybrid-retrieval-evidence-set.v1` binds exact live run fingerprints
- [x] `memory hybrid-evidence collect` executes fixture-backed live channels
- [x] `memory hybrid-evidence status` re-verifies every stored run reference
- [x] persisted evidence excludes query text, local paths and retrieved bodies
- [x] aggregate evidence reports task-class/channel coverage and quality metrics
- [x] CI verifies the collector with deterministic adapters but is not real-run evidence
- [ ] operator-local mq-mcp + Notebook + CodeGraph suite still must be executed

## Hybrid Retrieval v2 status

Hybrid Retrieval v2 broadens the existing zero-effect retrieval shadow into a
measured multi-channel surface while keeping mq-mcp semantic memory authoritative.

- [x] packaged `mq.hybrid-retrieval.v2` contract; v1 remains readable and callable
- [x] mq-mcp semantic vector, Notebook keyword/vector and CodeGraph MCP channels
- [x] deterministic reciprocal-rank fusion with per-reference channel/rank provenance
- [x] exact fixture-backed precision, recall, contradiction and stale-rate metrics
- [x] unavailable quality metrics stay null when no relevance fixture is supplied
- [x] per-channel latency and deterministic retrieval-payload token estimates
- [x] no raw query or retrieved body is emitted in the v2 evidence contract
- [x] active retrieval is unchanged and `promotion_eligible=false`
- [x] existing `context pack --codegraph auto` behavior is unchanged

## Outcome-derived Promotion Criteria status

Feedback activation readiness no longer treats two comparisons on two snapshots
as sufficient promotion evidence.

- [x] candidate evidence resolves through feedback experiment to exact
  `mq.execution-outcome.v1` records
- [x] missing/ambiguous correlation is insufficient evidence, never inferred
- [x] task-class calibration derives bounded sample size from observed population
- [x] temporal coverage derives from observed task-class cadence
- [x] candidate-linked real outcomes must meet the task-class success baseline
- [x] readiness fingerprints both calibration population and linked evidence
- [x] human approvals bind that readiness fingerprint and expire on evidence drift
- [x] existing blocker rules, human approval, Canary v2 and rollback remain intact
- [x] model routing's separate 50-outcome/90% evidence review is unchanged

## Session Checkpoints status

Workflow continuity now uses bounded resume references over the existing
workflow run state instead of capturing conversations or cloning runtime state.

- [x] content-addressed `mq.workflow-checkpoint.v1`
- [x] checkpoints can be created only from paused or failed workflow runs
- [x] exact run-file and workflow-template fingerprints are bound at creation
- [x] explicit owner labels and 1-168 hour expiry windows are enforced
- [x] only run id, repo name, step ids and bounded counters enter the checkpoint
- [x] task prose, tool args/results, repo paths, transcripts and file bodies are absent
- [x] status verification fails closed on owner, expiry, tamper or state drift
- [x] `workflow checkpoint resume --dry-run` performs zero-write verification
- [x] actual checkpoint resume requires explicit `--approve`
- [x] first resume persistence invalidates the checkpoint before tool execution

## Durable Task Follow-up status

Released as a read-only MVP in v1.42.0. Phases 0–3 are implemented: the
contract, a persistent, read-only PR/CI watcher, reports with opt-in macOS
notification, and status, doctor and launchd scheduling. `mq-agent follow-up
run` performs one bounded cycle and exits; `mqlaunch follow-up install`
(macos-scripts) schedules it, and `mq-hal follow-up` shows it. The phase 5
pilot ran through a restart within all limits. See [the contract](docs/DURABLE_TASK_FOLLOW_UP.md)
and [the phased roadmap](ROADMAP.md#planned--durable-task-follow-up).

- [x] packaged `mq.follow-up.v1` schema and immutable bounded Python records
- [x] pure state transitions with deadline, budget and timezone guards
- [x] separate PR-check, merge and verified-main completion goals
- [x] exact revision binding and separate snapshot/check freshness limits
- [x] storage, migration, retention and trust boundaries specified for phase 1
- [x] `mq-agent follow-up` create/list/show/pause/resume/cancel/run
- [x] private atomic store, fail-closed reads and a per-task `flock` lease
- [x] GET-only GitHub observer; required checks from protection and rulesets
- [x] bounded cycle with backoff, jitter, deadline and budget stops
- [x] immutable report per stopping point (`follow-up report`)
- [x] opt-in macOS notification with a separate, retried delivery queue
- [x] `follow-up status --json` (`mq.follow-up-status.v1`), `doctor`, heartbeat
- [x] `follow-up scheduler register|unregister` for an external installer
- [ ] launchd agent (macos-scripts) and HAL view (mq-hal)

## State Recovery v2 status

Portable runtime recovery now covers deterministic Notebook metadata/checkpoint
state without turning `mq-agent state` into a general backup mechanism.

- [x] `mq.state-snapshot.v2` manifests are content-addressed
- [x] every copied file carries size, SHA-256 and `sha256:` fingerprint evidence
- [x] Notebook Drive inventory, corpus catalog/checkpoint and sync state are
  allowlisted recovery components
- [x] the local Notebook semantic index is recoverable only while it remains
  versioned, non-canonical, disposable, and free of raw source text
- [x] schema/version mismatch fails closed before snapshot or restore
- [x] historical `mq.state-snapshot.v1` snapshots remain readable/restorable
- [x] `state restore --dry-run` verifies and resolves targets without writes
- [x] actual restore still requires explicit `--approve`
- [x] unrelated current state is never deleted
- [x] credentials, environment state, generic memory, Notebook source bodies,
  and remote vector-store state remain excluded

## Perception Review v2 status

The visual review path is now contract-bound end to end rather than stopping at
perception extraction.

- [x] mq-image-analyze emits content-addressed `perception.v1`
- [x] mq-mcp validates the canonical producer contract without reopening images
- [x] mq-mcp owns risk/architecture findings in `mq.perception-review.v1`
- [x] every finding carries the exact perception evidence reference
- [x] optional `mq.perception-review-receipt.v1` binds perception, review,
  reviewer runtime and an exact repo commit when requested
- [x] `mq-agent review perception` orchestrates the chain and fails closed on
  malformed/mismatched evidence or a refused requested receipt
- [x] Codex and Claude consume the same mq-mcp `review_perception` tool
- [x] receipts contain references only — no image bytes, OCR body, regions or
  local image paths

## v1.43.0 status

v1.43.0 adds an explicit, approved pull request merge and CodeGraph
measurement, and fixes how the TUI and stack status show results.

- [x] `follow-up continuation approve|show|revoke|execute` merges one PR at an
  approved head SHA through mq-mcp v2.5.0 or later, then verifies `main`; the
  merge is disabled in mq-mcp by default and the watcher stays read-only (#521)
- [x] `codegraph measure` and `codegraph validate` record a symbol lookup
  against reading the baseline files in full (#519)
- [x] `mq-agent tui` formats its status lines and shows square brackets in
  panel values (#515, #516)
- [x] stack status no longer lets a skipped rerun hide an executed result (#517)

## v1.42.1 status

v1.42.1 fixes two Durable Task Follow-up faults found after the MVP release.

- [x] `--completion main_verified` works for mq-agent: the required CI-mode
  gate now also runs on push to `main` (#510)
- [x] reports and `follow-up status` show no outcome when the observer
  stopped before reading CI, instead of a placeholder `running` (#511)

## v1.42.0 status

v1.42.0 adds Durable Task Follow-up as a read-only MVP and makes
`release-check` run each repository's own gate.

- [x] `mq-agent follow-up create` registers a PR once; a scheduler runs
  `follow-up run`, so the task survives closed chats and restarts (#491, #492)
- [x] completion is bound to the exact head SHA; every GitHub call is a `GET`,
  and the watcher never writes (#491, #492)
- [x] one report per stop and an opt-in macOS notification with its own
  retry queue (#493)
- [x] `follow-up status --json` and `doctor` for mq-hal and launchd
  scheduling via `mqlaunch follow-up install` (#494)
- [x] pilot through a restart within all limits set beforehand: stop latency
  15–259 s against 360 s, at most 4 `GET` per observation, no duplicate
  observations (#496–#503)
- [x] `release-check` runs `release-check.sh` when the repo has one, and
  never reports ready for a plan that did not execute (#470–#487)

## v1.41.0 status

v1.41.0 runs mq-image-analyze per call and fixes the release gate deadline.

- [x] `review --architecture-image` and `review perception` start the
  `mq-image` CLI instead of calling an MCP server on `:8766`, which atlas-one
  also uses; no default mq-image-analyze server is configured (#459)
- [x] every image path is checked before `mq-image` starts: allowed roots,
  regular file, image extension, judged on the symlink target (#459)
- [x] a failed visual observation stops the review instead of reaching mq-mcp
  as review flags (#459)
- [x] `stack release` gives `release-check.sh` 1200 s instead of 300 s (#460)

## v1.40.0 status

v1.40.0 adds an advisory model review to `pr review`.

- [x] `pr review --model-review` sends the PR's diff, as text, to mq-mcp
  `review_patch` (mq-mcp v2.4.0) and reports the findings as advisory; they
  never change the path-based risk, an oversized diff is `SKIPPED` and a
  refused or unreachable review is `ERROR` (#457)

## v1.39.0 status

v1.39.0 adds an advisory pull request review and a freshness check for task
packs, and records the first end-to-end Claude-to-Codex queue handoff.

- [x] `pr review <number>` classifies a PR's changed files by risk, plans the
  repo's `verify-changes` selection against the merge base and reports
  findings; it runs nothing from the PR and posts only with `--post` (#455)
- [x] task packs record the repo commit, clean/dirty state, contract version,
  vault commit and task class they were built from; `context check` answers
  `FRESH`, `STALE` or `UNKNOWN` (#453)
- [x] the queue handoff acceptance run is recorded in
  `docs/queue-handoff-acceptance-evidence.md` (#454)

## v1.38.0 status

v1.38.0 records measured token usage on execution records and fixes release
changelog handling and mq-agent's own verification coverage.

- [x] execution records carry `tokens` (input and output) when every model call
  in the run reported its counts; `route report` sums them per route over the
  measured records only (#451)
- [x] `verify-changes` in mq-agent covers its own code: pytest in the project
  environment and the skills distribution check (#450)
- [x] `stack release` keeps hand-written `[Unreleased]` notes and the
  changelog's existing list marker (#447)
- [x] Claude Code `code-reviewer` and `search-specialist` subagents and the
  `ultra-think` command are versioned in the repo (#448)

## v1.37.0 status

v1.37.0 adds a shared task queue for agent handoffs and fixes the route
verification rate, workflow timeouts and truncated step output.

- [x] `queue` coordinates task ownership, separate Git worktrees and structured
  Codex/Claude handoffs; completion requires a passing `verify-changes` receipt
  (#445)
- [x] `notebook sync --semantic` shows progress while fetching and embedding
  (#436)
- [x] `route report` and `route evidence-review` count `deterministic-local`
  runs in the verification-rate denominator (#444)
- [x] `repo-preflight` gives the selftest step room and records timeouts as
  `TIMEOUT` instead of `FAIL` (#439)
- [x] a workflow step's recorded output keeps its end, where failures are (#441)
- [x] repo reviews budget HTTP reads across sequential model calls (#435)

## v1.36.0 status

v1.36.0 adds changed-file verification with receipts and a machine-readable
memory review queue.

- [x] `verify-changes` runs the repo-owned checks in `.mq/verification.json` for
  files changed against a base, and binds the result to the working tree in a
  receipt under `.git/`
- [x] `verify-changes --check-receipt` validates the last receipt without
  running tests; repo-signal `doctor --verification` reads it
- [x] `memory review-status --json` forwards mqobsidian's
  `mqobsidian.memory-status.v1`; macos-scripts Pulse reads the held queues from it
- [x] semantic memory status reports `skipped` when the local provider omits
  the cloud probe
- [x] the notebook research synthesizer and `tools/model_runtime.py` send
  `think: false` to Ollama for every model

## v1.35.0 status

v1.35.0 checks every MCP call mq-agent makes against what the producers
publish, and hardens the gates around evidence.

- [x] `stack compatibility` checks MCP tool names, classes and arguments against
  each producer's committed tool surface (MQC019–MQC023), without a server
- [x] `--live` compares the running servers with their committed surface
  (MQC024, WARN only); `--repo-path NAME=PATH` points the gate at another checkout
- [x] `learn store <candidate-id> --validation …` stores one explicitly chosen
  inbox candidate; `learn extract` and `learn list` feed and show the inbox
- [x] mq-mcp and mq-image-analyze tools without a declared class are blocked,
  never classified by name
- [x] `review repo --risk` uses mq-mcp's `risk_review_repo`; a failed review
  exits 1
- [x] `route divergence` holds the new era to ten complete successful runs per
  route across fourteen days; automatic routing stays disabled

## v1.34.0 status

v1.34.0 consolidates the work landed since Policy Registry v2: the controlled
activation gate proven end to end, evidence-gated Hybrid Retrieval, Session
Checkpoints, State Recovery v2, Perception Review v2 and measured execution
completeness.

- [x] controlled activation proven on real `repo-review` evidence: approval,
  Canary v2, promotion, activation, post-activation check and exact rollback
- [x] Canary v2 correlates with real repo-review executions
- [x] separate promotion approval; `feedback activate` needs both receipts
- [x] `review repo` records `repo-review` execution outcomes, fails closed on
  unmeasured coverage
- [x] learned-routing readiness thresholds calibrated; automatic routing stays
  disabled
- [x] committed agent views are reproducible from committed sources
- [x] `context prepare` rebuilds views, exports context and verifies in one step

## v1.33.0 status

Policy Registry v2 makes task-class policy state explicitly recoverable and
addressable.

- [x] immutable content-fingerprinted `mq.feedback-policy-snapshot.v1`
- [x] activation binds before/after policy snapshots
- [x] rollback targets one exact activation event id
- [x] rollback verifies the activation's target/current snapshots
- [x] rollback appends a new resulting snapshot and policy event
- [x] legacy unbound activation events remain readable but cannot be used as a
  v1.33 rollback target
- [x] `feedback policy` surfaces current registry snapshot
- [x] default `--codegraph auto` semantics remain unchanged

## v1.32.0 status

Canary v2 replaces one-shot activation evidence with a bounded append-only
PLAN/RESULT contract.

- [x] `mq.feedback-canary.v1` is packaged and declared by mq-agent
- [x] `feedback canary-plan` binds candidate, approval and policy snapshot
- [x] `feedback canary-run` executes a bounded zero-effect experiment budget
- [x] `feedback canary-status` reads authoritative PLAN/RESULT evidence
- [x] PASS/FAIL/INSUFFICIENT_EVIDENCE is deterministic; no LLM verdict
- [x] activation requires a PASS result for the exact candidate and approval
- [x] activation re-verifies experiment/comparison evidence references
- [x] fallback delta remains unavailable until correlated feedback fallback
  evidence exists; missing measurement is never reported as zero
- [x] `--codegraph auto` remains unchanged

## v1.31.0 status

Evidence-Gated Activation and Recovery. v1.31 keeps v1.30's evidence-first
Feedback Engine and adds an explicit human-controlled path from a ready
candidate to a bounded canary, one task-class activation, post-activation
regression checking and deterministic rollback.

- [x] content-bound, expiring human approval receipts
- [x] post-approval zero-effect canary evidence
- [x] task-class-scoped append-only activation and rollback
- [x] non-destructive `MQ_FEEDBACK_ACTIVATION=off` kill switch
- [x] existing `context pack --codegraph auto` behavior remains unchanged;
  feedback policy is consumed only with `--codegraph policy`
- [x] structured measured runtime fallback evidence
- [x] perception review orchestration through mq-image-analyze
- [x] allowlisted runtime state snapshot/verify/restore
- [x] typed session-to-memory-observation handoff without auto-promotion
- [x] hybrid retrieval shadow mode with no effect on the active result
- [x] no autonomous/global activation or direct durable-memory writes

## v1.30.0 status

Evidence-Grounded Feedback and Governance Hardening. mq-agent can measure
zero-effect active-versus-shadow context experiments, derive bounded
improvement candidates, evaluate activation readiness without changing policy,
persist exact-code review receipts, and verify that protected-main workflows do
not depend on direct branch writes.

- [x] bounded append-only feedback evidence store and read-only operator surface
- [x] zero-effect active-versus-shadow repo-review experiments
- [x] deterministic comparison, relevance fixtures and reviewable candidates
- [x] ecosystem consumption through mq-mcp, mq-hal, mqlaunch and stable JSON
- [x] release hardening and real shadow-run evidence
- [x] read-only, task-class-scoped activation readiness; no activation command
- [x] exact-code review receipts verified and persisted by content address
- [x] documented shell hard blocks enforced at the tool boundary
- [x] protected-main workflow mutation risk detected by stack protection checks
- [x] no automatic activation, autonomous routing or direct feedback memory write

## v1.29.0 status

NotebookLM Knowledge Pipeline. The NotebookLM archive is now a governed MQ
knowledge source with deterministic corpus accounting, local retrieval,
incremental semantic sync, evidence provenance, and an Atlas-safe handoff.

- [x] deterministic NotebookLM corpus builder and versioned corpus index
- [x] metadata/text search baseline and quota-aware Google Drive inventory
- [x] bounded selective evidence retrieval with source-role provenance
- [x] cross-notebook research and interaction-gap analysis
- [x] local Ollama semantic retrieval experiment
- [x] operational P0-P5 build/status/sync/evidence/Atlas pipeline
- [x] reconciled manifest integrity gate with SHA-256-backed incremental sync
- [x] Atlas evidence workspace that never promotes derived material to claim evidence
- [x] signal/mq-mcp ingress provenance hardening and CI/release-gate parity

## v1.28.0 status

Runtime Provenance. Every identity layer — checkout, integration, remote,
installed, running, release — is observed separately and compared one edge at a
time, so an execution record can say which build produced it.

- [x] test: no test reads this machine's Keychain (#287)
- [x] docs: make the roadmaps and changelog describe what is on main (#286)
- [x] update project files (#282)
- [x] feat(memory): give mq-agent's memory a name and show where it came from (#285)
- [x] chore(release): a truncated section is not the changelog, so fail instead (#284)
- [x] chore(release): publish the release when the tag is pushed (#283)
- [x] fix(mcp): fail closed when port 8765 is already owned (#281)
- [x] fix: resolve rotated OpenAI key from macOS Keychain (#280)
- [x] feat: add GitHub branch protection workflow (#279)
- [x] chore(contracts): declare the provenance contract this repo produces — 5.4a0 (#278)
- [x] feat(provenance): show the evidence, and conclude nothing from it — 5.3b (#277)
- [x] feat(provenance): a remedy is only as precise as the evidence behind it (#276)
- [x] docs(provenance): a component in the stack is not a dependency — Phase 5.2e (#275)
- [x] feat(telemetry): an execution record says which code produced it (#274)
- [x] feat(contracts): vendor the runtime fingerprint, and answer the reader first (#273)
- [x] fix(provenance): a revision this contract cannot express is absent (#272)
- [x] fix(provenance): bind this runtime's identity to the code it imported (#271)
- [x] feat(skills): add deterministic task-aware skill selection (#270)
- [x] feat(provenance): compare a live component against its checkout — Phase 4b (#269)
- [x] docs(roadmap): a correct null is not proof that Phase 4 works (#268)
- [x] feat(provenance): verify the remote only when asked (#267)
- [x] feat(provenance): reduce observations to a status and one action — Phase 2b (#266)
- [x] feat(provenance): observe integration and release identity (#265)
- [x] feat(provenance): identify the running mq-agent runtime (#264)
- [x] test(packaging): prove runtime schemas ship in the wheel (#263)
- [x] chore(ci): lint tests with ruff (#262)
- [x] feat(provenance): freeze the runtime provenance contracts — Phase 0 (#261)

## v1.27.0 status

- [x] chore(release): prepare v1.27.0 and renumber the roadmap (#259)
- [x] feat(routing): open the evidence-integrity era (#258)
- [x] docs(roadmap): record the execution evidence integrity work (#257)
- [x] fix(evidence): a runtime that cannot be identified writes no production evidence (#256)
- [x] fix(cli): a run that never started is not a failed execution (#255)
- [x] feat(routing): a model that ran out of time was not unavailable (#254)
- [x] fix(routing): give the local route a budget its slow draws can finish inside (#253)
- [x] docs(roadmap): record operational verification of the verifier excerpt fix (#252)
- [x] docs(roadmap): record verifier excerpt integrity fix (#250) (#251)
- [x] fix: separate verifier excerpts from execution completeness (#250)
- [x] feat(routing): open the collection-integrity era (#249)
- [x] fix: enforce declared collection integrity (#248)
- [x] fix: back two claims the code did not actually make (#246)
- [x] feat(routing): open the era in which a review reads what it declared (#245)
- [x] fix(docs): tell the audit what it is auditing (#244)
- [x] feat(routing): open the era in which a review cannot be handed a secret (#243)
- [x] fix(tools): stop offering secret files to a reader (#241)
- [x] feat(routing): open the era in which a docs-review reads what it planned to (#239)
- [x] feat(executor): make a plan dependency something the runtime can execute (#238)
- [x] feat(planner): tell the planner what the tools actually take (#236)
- [x] feat(routing): record the plan-validation era at its real merge point (#234)
- [x] fix(executor): reject a call the tool cannot accept, before making it (#233)
- [x] feat(routing): report how two routes differ, at two levels and without a verdict (#231)
- [x] feat(routing): make the quality population expressible without touching readiness (#230)
- [x] feat(routing): give a routed decision only what it can finish reading (#227)
- [x] fix(routing): give the model the material the verifier checks against (#226)
- [x] chore(contracts): sync the vendored route outcome to canonical (#225)
- [x] fix(routing): pin the task class in the grammar instead of asking for it (#224)
- [x] feat(routing): add a second applied route that runs no model (ADR-010 D8) (#223)
- [x] chore(contracts): sync the vendored route outcome to canonical (ADR-010 D8) (#222)
- [x] fix(routing): bound evidence by what verifies, not by how much the model writes (#221)
- [x] feat(routing): apply a route for real, and move readiness to the routing layer (#220)
- [x] feat(contracts): vendor D6/D7 and stop the swarm claiming a route (#219)
- [x] chore(contracts): vendor the routing contract's execution correlation (#218)
- [x] feat(contracts): vendor canonical contracts and gate them against mqobsidian (#216) (#217)
- [x] feat(telemetry): record the model an execution actually used (#213) (#215)
- [x] feat: mq.execution-outcome.v1 — contract, one truthful emit point, and separate reporting (#206)
- [x] fix(context): state CodeGraph intentions, never tool names (#212)
- [x] feat(context): read the selection vocabulary from mqobsidian (#211)
- [x] feat: record how much evidence was grounded, not just pass/fail (#210)
- [x] feat: emit feedback-signal.v1 pack-usage records (#209)
- [x] fix: emit plain-text source headers, not HTML comments (#208)
- [x] feat: build local notebook packs from mqobsidian's profile (#207)
- [x] fix: resolve repo-signal from uv tool runtime
- [x] docs: sync roadmaps after v1.26.0 and open v1.27.0 (#204)

## v1.26.0 status

- [x] feat(stack): extend the compatibility gate across the whole stack — Phase 6 (#202)
- [x] fix(stack): a repo with no Python dependencies is SKIPPED, not UNAVAILABLE (#201)
- [x] feat(stack): enforce blocks_release in the release path — Phase 6 (#200)
- [x] feat(stack): operator surfaces and CI gates for compatibility — Phase 5 (#199)
- [x] feat(stack): fresh resolve for the compatibility gate — Phase 4 (#198)
- [x] ci(tests): type-check tests/ and fix the errors it surfaced (#197)
- [x] feat(stack): compatibility relationships and range overlap — Phase 3 (#196)
- [x] docs(agents): forbid direct access to the CodeGraph database (#195)
- [x] feat(stack): stack compatibility gate — Phase 0-2 (#194)
- [x] feat(docs): generate the command reference from the Typer app (#193)
- [x] docs: sync roadmaps after v1.25.1 and open v1.26.0 (#192)

## v1.25.1 status

- [x] fix(ship): audit completed releases as up to date (#190)

## v1.25.0 status

- [x] feat(ship): add v1.25 release cockpit (#188)
- [x] chore(skills): make the repo's skills discoverable by Claude Code (#187)
- [x] fix(types): clear the two mypy errors in the test suite (#186)
- [x] feat(memory): expose learn-writeback as its own delegator (#185)
- [x] fix(mcp): tell an unreachable server apart from a missing tool (#184)
- [x] feat(routing): expose per-decision routing history (#183)
- [x] feat(routing): make local-first routing evidence mean something (#182)
- [x] feat(routing): add evidence promotion review (#181)
- [x] feat(routing): add advisory shadow routing commands (#179)
- [x] feat(routing): define versioned model routing contracts (#178)
- [x] fix(context): consume blocker declarations (#177)
- [x] fix(run-tool): exit non-zero when the tool did not succeed (#176)
- [x] fix(codegraph): consume MCP-native task guidance (#175)
- [x] fix(stack): clarify repository product-readiness sweep (#174)

## v1.24.1 status

- [x] fix(ci): align Ruff check with repository default rules (#172)
- [x] fix(ci): include mqobsidian in stack gate checkout (#171)
- [x] fix(stack): stabilize post-v1.24 release planning (#170)

## v1.24.0 status

- [x] Released 2026-07-23; annotated tag and GitHub Release point to merged PR #168
- [x] fix(stack): route single-repo releases by contract (#169)
- [x] fix(release): sync docs during prepare (#167)
- [x] docs(release): plan mq-agent v1.24.0 (#166)
- [x] feat(stack): route protected releases through pull requests (#165)
- [x] fix(stack): block missing repo contracts and validate release_mode (#164)
- [x] docs(readme): update current release direction (#163)
- [x] docs(release): sync v1.23 status surfaces (#162)
- [x] feat(models): harden Ollama runtime diagnostics (#161)
- [x] feat(stack): close the release_mode value set and name what each one means (#160)
- [x] fix(release): re-gate on the repo's own release-check after the bump (#159)
- [x] docs(roadmap): record the release-mode gap and what v1.23.0 taught (#158)
- [x] feat(stack): make branch protection a release contract, not a push error (#157)

## v1.23.0 status

- [x] `mq-agent stack release --all` — multi-repo release plan over the single-repo primitive; every repo categorized ready / blocked / up-to-date
- [x] Refuses a target version whose tag already exists, locally or on `origin` — the shape that otherwise aborts mid-release after the commit
- [x] Re-verifies on-main and a clean tree against the live repo before any mutation, so a plan built on main cannot cut a tag once the checkout moved
- [x] `stack release --all --preflight` — read-only refusal surface: dirty, off-main, unpushed, tag exists, version mismatch, and each repo's own `release-check.sh`
- [x] `repo_release_check.v1` contract adopted by all 8 stack repos behind one canonical read-only entrypoint
- [x] `stack release --all --execute --approve` — fail-fast gate, dependency-ordered execute, stop-on-first-failure; repos after a failure are `SKIPPED` and an already-released repo is never rolled back
- [x] Release paths converged: each repo's `release.sh` syncs `.mq/repo-contract.json` or aborts, so the contract cannot drift regardless of which path runs

## v1.22.0 status

- [x] `mq-agent obsidian inbox list|read|rank` — the promotion inbox surface `mqlaunch` delegates to, read only through mqobsidian's canonical `truth-export-index.json`; no raw-vault fallback
- [x] Policy-weighted ranking with review-needed vs auto-promotable routing — weights and thresholds are mqobsidian data, the formula and routing are mq-agent code
- [x] `mq-agent obsidian promote|reject|defer|rollback|deprecate` — five explicit verbs, preview by default, `--confirm` to apply; writes delegated to mqobsidian's write-ahead journal
- [x] Traceable source evidence required before promotion; an unresolvable ref never becomes provenance
- [x] Reads fail closed on stale, missing, or drifted truth surfaces
- [x] `inbox_promotion_orchestration.v1` in the repo contract, validated against the payload the CLI actually emits
- [ ] **Blocked** — `repo-signal` / `mq-mcp` evidence adapters, pending producer contracts (mqobsidian DEC-004)

## v1.21.0 status

- [x] Stable versioned JSON payloads for the five surfaces `mq-hal` reads: `stack cockpit`, `stack brain-gate`, `run --stack`, `stack release-check`, `dashboard`
- [x] Contract tests for the fields `mq-hal stack`, `brain-status`, `release-status` and `next-action` depend on
- [x] `mq_hal_operator_contract.v1` in the repo contract, plus the documented `mq-agent → mq-hal` read contract
- [x] `mq_stack_loop_audit.v1` — approved stack-loop executions append one audit record for read-only display by `mq-hal`

## v1.20.0 status

- [x] `mq-agent stack loop` — controlled planning and approved one-step execution
- [x] Explicit loop contract schema and documented rollback behaviour
- [x] mqlaunch menu entry for manual `mq-agent stack loop` planning

## v1.18.0 status

- [x] `mq-agent memory ingest` — local mqobsidian Markdown index
- [x] `mq-agent memory query` / `memory search-vault` — read-only vault search
- [x] `mq-agent memory summarize` — section summary across truth, reviews, learn, releases, architecture and decisions
- [x] `mq-agent memory link` — read-only link candidates between notes
- [x] `docs/MEMORY_ENGINE.md`
- [x] Write-backed links deferred to a later explicit approval flow

## v1.19.0 status

- [x] `mq-agent dashboard` — read-only operator snapshot for stack health, contracts, mqobsidian truth freshness and Ollama profile status
- [x] `mq-agent tui` — starts with the same operator snapshot before command execution

## v1.17.0 status

- [x] `mq-agent models` — first-class Ollama model runtime command group
- [x] `mq-agent models list/current/doctor/switch/bench`
- [x] Model profiles persisted in `~/.mq-agent/models.json`
- [x] `mq-agent stack run` surfaces the active model profile in the Ollama check
- [x] v1.17.0 release docs/status sync
- [x] Full suite and stack gates before PR

## v1.16.0 status

- [x] `mq-agent stack run` — one runtime gate for repo-signal, mq-mcp, Ollama, brain export rendering and release readiness
- [x] `mq-agent run --stack` — canonical root alias for the stack runtime pipeline
- [x] Runtime output supports `--json` and `--markdown`
- [x] `docs/MQ_CONTROL_PLANE.md` — system map for signal, review, learn, memory and release
- [x] v1.17.0 set as next focus: Ollama runtime

## v1.15.0 status

- [x] `mq-agent stack cockpit` — one merged view of the whole stack: version, branch, contract, release gate, brain-export freshness, next action per repo
- [x] Flag contract enforced across the command surface: `--dry-run` never writes, `--json` machine-readable, `--brain` respects `--dry-run`, `--approve` required for write flows (locked by `tests/test_flag_contract.py`)
- [x] `mq-agent brain structure` — standard mqobsidian export structure: check, `--init --approve`, legacy detection
- [x] `mq-agent stack brain-gate` — pre-release checklist: contract-check + release-check + truth-export dry-run + vault structure + review→brain write path
- [x] Fixed: `signal --brain --dry-run` no longer writes to the brain
- [x] `docs/STACK_COCKPIT.md`, `docs/VAULT_STRUCTURE.md`, `docs/BRAIN_GATE.md` — reference docs
- [x] 56 new tests (511 total)

## v1.14.0 status

- [x] `mq-agent stack release --repo <name>` — orchestrated single-repo release pipeline
- [x] Dry-run by default; `--execute` applies; `--bump patch|minor|major` or explicit `--version`
- [x] Release-check pre-gate, version bump, contract sync, changelog from release-notes draft
- [x] Release commit, tag, push, closing `truth-export` to mqobsidian
- [x] Abort on first failed step with pre-commit rollback — no half-released repos
- [x] `docs/STACK_RELEASE.md` — reference doc
- [x] 27 new tests (455 total)

## v1.13.0 status

- [x] `mq-agent stack truth-export` — durable stack truth note (contract + release gates) to mqobsidian
- [x] `mq-agent stack export` kept as backwards-compatible alias
- [x] Default note path: `~/mqobsidian/memory/stack-truth/YYYY-MM-DD-mq-stack-truth.md`
- [x] `stack contract-check --ci` / `stack release-check --ci` — CI mode with SKIPPED for missing repos
- [x] `mq-stack-gate.yml` split: fast `--ci` gate on PRs, full multi-repo gate on main/nightly
- [x] `docs/STACK_TRUTH_EXPORT.md` — reference doc
- [x] 25 new tests (439 total)

## v1.12.0 status

- [x] `.github/workflows/mq-stack-gate.yml` — CI workflow for MQ stack gates
- [x] CI checks out active MQ stack repos and links them to expected `~/...` paths
- [x] `mq-agent stack contract-check --json` runs on pull requests and pushes to `main`
- [x] `mq-agent stack release-check --json` runs on pull requests and pushes to `main`
- [x] Stack drift and release blockers now fail CI before merge

## v1.11.0 status

- [x] `mq-agent stack contract-check` — validates `.mq/repo-contract.json` across all stack repos
- [x] `mq-agent stack contract-check --json` — machine-readable output
- [x] `_contract_entry()` helper with READY / REVIEW / DRIFT / BLOCKED status model
- [x] `schemas/mq_stack_repo_contract.schema.json` — JSON Schema for contract manifests
- [x] `.mq/repo-contract.json` deployed to all 8 MQ stack repos
- [x] `docs/STACK_CONTRACT_GATE.md` — reference doc
- [x] 19 new tests (408 total)

## v1.10.0 status

- [x] `mq-agent stack release-notes` — draft notes from git commits since last tag, per repo
- [x] `mq-agent stack release-notes --repo <name>` — single repo filter
- [x] `mq-agent stack release-notes --json` — machine-readable output
- [x] `docs/STACK_RELEASE_NOTES.md` — reference doc
- [x] 13 new tests (389 total)

## v1.9.0 status

- [x] `mq-agent stack report` — score, trend, alert, readiness per repo in one table
- [x] `mq-agent stack report --json` — machine-readable
- [x] `mq-agent stack release-check` — local release gate across all stack repos (exit 1 on blocker)
- [x] `mq-agent stack release-check --json` — GO/NO-GO with per-repo detail
- [x] `docs/STACK_REPORT.md` — reference with example output and workflow
- [x] 15 new tests (376 total)

## v1.8.0 status

- [x] `mq-agent stack alert` — exits 1 when a repo drops ≥ threshold or falls below min-score
- [x] `mq-agent stack sweep --alert` — inline alert check at the end of a sweep
- [x] `--threshold N` / `--min-score N` — configurable thresholds
- [x] `--json` — machine-readable alert list, CI-friendly exit codes
- [x] `docs/STACK_ALERT.md` — reference with CI integration examples
- [x] 18 new tests (361 total)

## v1.7.0 status

- [x] `mq-agent stack sweep` appends every run to `~/.mq-agent/sweep-history.jsonl`
- [x] `mq-agent stack history` — tabular trend view across last N sweeps
- [x] `mq-agent stack history --diff` — delta table between last two sweeps
- [x] `mq-agent stack history --json` / `--limit N` — scripting and filtering
- [x] `docs/STACK_HISTORY.md` — reference with example output and JSON scripting
- [x] 13 new tests (343 total)

## v1.6.0 status

- [x] `mq-agent stack sweep` — loop repo-signal over all mq-stack repos in one pass
- [x] `mq-agent stack sweep --brain` — write a brain note per repo to mqobsidian
- [x] `mq-agent stack sweep --decide` — consolidated health ADR via `brain_record_decision`
- [x] `mq-agent stack sweep --dry-run` — preview without writes
- [x] `mq-agent stack sweep --json` — machine-readable summary table
- [x] mqlaunch agent menu item 18 — Stack health sweep
- [x] `docs/STACK_HEALTH.md` — multi-repo sweep reference with example output

## v1.5.0 status

- [x] End-to-end demo flow: `mq-agent signal . --brain` → `mq-agent review repo . --brain` → `mq-agent release-check --dry-run`
- [x] `mqlaunch/commands/demo-flow.sh` — standalone chain script
- [x] mqlaunch agent menu item 17 — Demo flow (full stack)
- [x] `docs/DEMO.md` rewritten as canonical v1.5.0 reference

## v1.4.0 status

- [x] `mq-image-analyze` MCP endpoint registered for visual perception tools
- [x] `mq-agent run-tool observe_architecture` routes through mq-image-analyze
- [x] `mq-agent run-tool image_ocr` routes through mq-image-analyze
- [x] `mq-agent review file|diff|repo --architecture-image <path>` adds `visual_architecture_observation.v1` context
- [x] Image-analysis tools remain delegated; mq-agent does not implement perception locally

## v1.3.0 status

- [x] Architecture-memory context surfaced automatically after review findings (`list_architecture_decisions`)
- [x] `--fast` flag on all review commands — mq-mcp routes to Class A tools
- [x] `mq-agent learn status/search/explain` — read-only access to mq-mcp learned patterns
- [x] Optional Ollama-backed learn extraction documented as an mq-mcp-owned policy
- [x] `MultiMCPBridge._call_optional_tool()` — silent None when tool not available
- [x] 292 tests pass — `uv run pytest -v` — no OpenAI calls required

## v1.1.0 status

- [x] `mq-agent review file/diff/repo` — pass-through review orchestration via mq-mcp
- [x] `--security`, `--architecture`, `--risk` flags forwarded to mq-mcp review contracts
- [x] `--dry-run` on all review commands — shows planned mq-mcp call without executing
- [x] `validate_orchestration_contract` in `mq-agent doctor`
- [x] 252 tests pass — `uv run pytest -v` — no OpenAI calls required for test suite

## v1.0.0 status

- [x] Stable orchestration platform — all contracts locked, full docs, complete examples
- [x] `cli/render.py` + `core/diagnostics.py` — orchestration logic extracted from main.py
- [x] `Planner` wired to `MqAgentConfig.effective_model()` — config-driven model selection
- [x] 237 tests pass — `uv run pytest -v` — no OpenAI calls required for test suite

## v0.9.0 status

- [x] 14-test orchestration contract suite locking PlanStep, StepResult,
      AgentManifest, AgentState, tool registry, and run_task delegation
- [x] `mq_agent/config.py` — MqAgentConfig dataclass with load/save
      and MQ_AGENT_MODEL env override
- [x] Docstrings clarifying PlanStep vs StepResult boundary and
      SwarmRunner's role as a separate runtime
- [x] 218 tests pass — `uv run pytest -v` — no OpenAI calls required

## v0.8.0 status

- [x] Controlled task runner workflows — `mq-agent task list/run`
- [x] Browser-safe URL inspection and release verification
- [x] Multi-agent swarm planning and dry-run workflows
- [x] Orchestration stabilization checkpoint — `docs/ARCHITECTURE.md`
- [x] Contract tests for no-API command behavior and registry stability
- [x] 211 tests pass — `uv run pytest -v` — no OpenAI calls required

## v0.5.1 status

- [x] Planner (local Qwen3.5:9b by default, structured JSON output)
- [x] Executor (tool registry, dry-run, safety gate)
- [x] Verifier (local Qwen3.5:9b by default, per-step verification)
- [x] Memory (session + persistent JSON)
- [x] Safety (read-only / suggest / execute / dangerous)
- [x] Git tools, shell tools, repo tools
- [x] MCP bridge (mq-mcp over HTTP) with safety classification
- [x] Audit agent, Release agent, CI agent, Docs agent, Signal agent
- [x] Textual TUI, with JSON output and dry-run options on supported commands
- [x] `mq-agent doctor` — full environment check
- [x] `mq-agent mcp status` / `mq-agent mcp tools` — MCP inspection
- [x] `mq-agent tools --describe <name>` — tool metadata and safety class
- [x] `mq-agent run-tool <tool>` — MCP tool through safety gates
- [x] MCP safety classes: read-only / write-capable / subprocess / dangerous / unknown
- [x] mqlaunch bridge — 19-item agent menu + 6 direct prompt commands
- [x] `scripts/smoke-mqlaunch.sh` — verifies `mqlaunch agent ...` reaches mq-agent
- [x] `docs/MQLAUNCH_INTEGRATION.md` — bridge architecture and usage
- [x] `docs/COMMAND_SURFACE.md` — single source of truth for command counts
- [x] 94 tests pass — `uv run pytest -v` — no OpenAI calls required
- [x] Semantic repository memory — `mq-agent memory status / build / refresh`
- [x] `mq-agent memory doctor` — diagnose memory environment with actionable fixes
- [x] `mq-agent memory status --json` / `mq-agent memory doctor --json` — machine-readable output

## Semantic repository memory

mq-agent v0.5.0 adds semantic repository memory via repo-signal.

```bash
mq-agent memory status                # check vector store and repo-signal
mq-agent memory doctor                # diagnose environment with actionable fixes
mq-agent memory build .               # preview upload (dry-run default)
mq-agent memory refresh . --approve   # upload when ready
mq-agent memory status --json         # machine-readable output
```

Memory upload is explicit and gated. mq-agent never uploads silently.

### Verified output

```text
$ mq-agent memory status
╭────────────────────────────── Semantic Memory ───────────────────────────────╮
│ status:       ready                                                          │
│ vector store: vs_69ffa9a4ef5c81919d7d237c3ecdc260 (canonical)                │
│ repo-signal:  available                                                      │
│ repo:         /path/to/mq-agent                                              │
╰──────────────────────────────────────────────────────────────────────────────╯

$ mq-agent memory build .
[dry-run] Would run: repo-signal semantic-upload
Add --no-dry-run to execute, or use memory refresh --approve.

$ mq-agent memory doctor
╭──────────────────────── Memory Doctor ───────────────────────────╮
│ ✓ vector store: vs_69ffa9a4ef5c81919d7d237c3ecdc260 (canonical)              │
│ ✓ repo-signal: available                                         │
│ ✓ repo path: /path/to/mq-agent                                   │
╰──────────────────────────────────────────────────────────────────╯
```

See [docs/SEMANTIC_MEMORY.md](docs/SEMANTIC_MEMORY.md).

## mqlaunch integration

`mq-agent` is fully wired into `mqlaunch` as both a direct command surface and
an interactive menu.

```bash
mqlaunch agent
mqlaunch agent score .
mqlaunch agent audit .
mqlaunch agent doctor
mqlaunch agent release-check --dry-run
mqlaunch agent mcp-status
mqlaunch agent mcp-tools
```

See [docs/COMMAND_SURFACE.md](docs/COMMAND_SURFACE.md) for the canonical
command surface and [docs/MQLAUNCH_INTEGRATION.md](docs/MQLAUNCH_INTEGRATION.md)
for bridge details.

## Roadmap

The isolated [mq-eval experiment](experiments/mq-eval/README.md) contains pinned
task fixtures, deterministic verifiers and a local sandboxed runner that
compares two adapters. No model has been evaluated with it.

See [docs/ROADMAP.md](docs/ROADMAP.md) for the current roadmap.

Current release is v1.36.0: changed-file verification receipts and a machine-readable memory review queue.
The next focus is collecting current-era `docs-review` routing evidence:
ten complete successful runs per route across at least fourteen days.
Automatic routing remains disabled pending explicit operator promotion review.

The current development tree also provides `verify-changes`: repo-owned checks
and source-bound receipts, with stale evidence detected before reuse.
See [verification rules and limits](docs/VERIFY_CHANGES.md).

Across these workflows, mq-agent owns orchestration, mqobsidian owns durable
memory, mq-mcp owns review and runtime reasoning, and mqlaunch remains a thin
delegation surface.

## Notes

Do not commit API keys, local secrets, or private environment files.

### Explicit checkout paths for compatibility checks

When multiple Git worktrees exist, pass a repeatable `--repo-path NAME=PATH`
option to `mq-agent stack compatibility` to select the checkout used for both
committed tool-contract validation and optional `--live` comparison:

```bash
mq-agent stack compatibility --repo-path "mq-mcp=$HOME/mq-mcp-main" --live
```

Unknown repository names, duplicate overrides and missing directories are
rejected. Without this option, repository discovery is unchanged. The option
only reads the selected worktrees and does not switch branches or modify them.

## Local model consolidation

Routing, planning, verification and all local profiles default to `qwen3.5:9b`.
Local failures do not fall back to OpenAI. Nomic embeddings are unchanged.
Use `MQ_AGENT_PROVIDER=openai MQ_AGENT_MODEL=<cloud-model> mq-agent plan <goal>`
only for an explicitly selected cloud task; the existing OpenAI credentials are
required for that selection. Set `MQ_AGENT_VERIFIER_MODEL` separately when a
cloud task needs a different verification model. Credentials are not required
for local inference. Routing allowlists and execution safety gates are unchanged.

OpenAI vector-store status/refresh also requires explicit
`MQ_AGENT_PROVIDER=openai`. Existing remote stores are preserved; local Nomic
indexes are not rebuilt or changed by this consolidation.

## Verify changed files

Run repo-owned checks selected from changed files and validate local receipts:

```bash
mq-agent verify-changes . --plan
mq-agent verify-changes .
mq-agent verify-changes . --check-receipt
```

[Verification rules, receipts and limits](docs/VERIFY_CHANGES.md).
`mqlaunch verify-changes` delegates to the same command with the caller's repo.

## Approved PR continuation

`mq-agent follow-up continuation approve|show|revoke|execute` adds an explicit,
expiring, SHA-bound squash-merge approval. It requires the matching mq-mcp
executor with its server flag enabled. The ordinary watcher stays read-only.
[Commands, deployment and recovery](docs/PR_CONTINUATION.md).
