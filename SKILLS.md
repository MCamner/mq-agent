# Skills

mq-agent ships with built-in skills for structured AI agent workflows and mq
ecosystem integrations.

Skills live in `skills/`. Most map directly to CLI commands and agent classes;
integration skills document how mq-agent should route work to neighboring mq
tools.

The table below is generated from SKILL.md frontmatter by
`./scripts/check-skills.sh --fix`. Do not edit it by hand.

## Built-in skills

<!-- BEGIN GENERATED SKILLS TABLE -->
| Skill | Description |
| ----- | ----------- |
| [ci-diagnosis](skills/ci-diagnosis/SKILL.md) | Use when CI is failing. Diagnoses test, lint, and type check failures and generates fix steps. |
| [github-branch-protection](skills/github-branch-protection/SKILL.md) | Inspect or configure GitHub default-branch protection with pull-request enforcement, repository-specific status checks, and explicit mutation approval. Use when GitHub reports that main or the default branch is unprotected. |
| [mq-agent-worker](skills/mq-agent-worker/SKILL.md) | Starts and monitors explicitly authorized background Codex or Claude tasks through mq-agent's durable worker, including pause, revocation and crash recovery. |
| [mq-contract-owner-migration](skills/mq-contract-owner-migration/SKILL.md) | Use when an MQ contract must change across repositories. Enforces canonical-owner-first schema changes, tests, merge evidence, exact vendoring into consumers, and drift-gate verification. |
| [mq-evidence-integrity](skills/mq-evidence-integrity/SKILL.md) | Use before producing, correlating, labelling or counting MQ evidence (execution outcomes, feedback experiments, relevance fixtures, hybrid retrieval labels, readiness populations). Blocks synthetic, backdated, reconstructed or mislabelled evidence and checks that the producer did real work on the right target. |
| [mq-feedback-control-plane](skills/mq-feedback-control-plane/SKILL.md) | Use when operating or changing mq-agent's evidence-gated feedback control plane: readiness, human approval, post-approval canary, task-class activation, regression checks, rollback, kill switch, or policy consumption. |
| [mq-interactive-command-design](skills/mq-interactive-command-design/SKILL.md) | Designs MQ interactive commands and launcher flows with clear choices, safe defaults, validation loops, and approval gates. Use for mqlaunch, mq-agent command flows, or guided repo operations. |
| [mq-mcp-review-orchestration](skills/mq-mcp-review-orchestration/SKILL.md) | Use when adding or changing mq-agent workflows that route review, risk, security, architecture, or repo-aware cognition work through mq-mcp. |
| [mq-package-verification](skills/mq-package-verification/SKILL.md) | Verify MQ Python distributions from built artifacts in an isolated installation when packaging, entrypoints, dependencies, or bundled schemas and assets change. Use for "works in checkout but fails after install", "test the wheel", or "verify packaged resources". |
| [mq-secrets-public-safe](skills/mq-secrets-public-safe/SKILL.md) | Scans MQ repos for secrets, private paths, unsafe generated context, and public-boundary leaks before commits, releases, or publishing. Use before public PRs, generated AGENTS/CLAUDE files, CI changes, or repo publication. |
| [mq-state-recovery-audit](skills/mq-state-recovery-audit/SKILL.md) | Use when reviewing or changing MQ local-state inventory, snapshot, verification, restore, disaster recovery, allowlists, hashes, or secret/privacy boundaries. |
| [mq-subagent-driven-development](skills/mq-subagent-driven-development/SKILL.md) | Executes MQ implementation plans task-by-task using isolated implementer/reviewer roles, spec-compliance review, code-quality review, and strict approval gates. Use after an MQ plan exists. |
| [mq-verified-reporting](skills/mq-verified-reporting/SKILL.md) | Use when writing a PR description, commit message, status report or gate summary in an MQ repo. Every number, status and claim must come from tool output in this session; covers known traps in shell loops, lint scope, merge permissions and branch state. |
| [mq-worktree-safe](skills/mq-worktree-safe/SKILL.md) | Creates an isolated Git worktree for MQ repo work with ignored-directory verification, clean-baseline checks, and approval gates. Use before implementation, refactors, dependency updates, risky experiments, or cross-repo MQ changes. |
| [mq-writing-plans](skills/mq-writing-plans/SKILL.md) | Writes MQ implementation plans with exact files, repo ownership, gates, tests, rollback notes, and small executable tasks. Use before multi-step MQ changes, cross-repo work, roadmap implementation, or agent handoff. |
| [openai-vector-store-refresh](skills/openai-vector-store-refresh/SKILL.md) | Check, refresh, and verify OpenAI vector stores for an MQ repo's semantic repository memory; use for Codex or Claude sessions that need safe vector-store updates. |
| [release-readiness](skills/release-readiness/SKILL.md) | Use when preparing an mq-agent release. Validates git state, version alignment, changelog, tests, CI, the stack contract gate, and release-notes draft. |
| [repo-audit](skills/repo-audit/SKILL.md) | Use when auditing a repository for code quality, git state, structure, and test coverage. Read-only, safe to run anywhere. |
| [repo-aware](skills/repo-aware/SKILL.md) | Use when inspecting, explaining, planning, reviewing, or changing an existing repository. Combine local files, repo signals, conventions, Git state, docs, tests, release flow, and AI-readiness evidence before acting. |
| [repo-release-gate](skills/repo-release-gate/SKILL.md) | Use when adding, fixing or reviewing a repository's root release-check.sh (the repo_release_check.v1 gate that `mq-agent release-check` and `stack release --preflight` run), or when `mq-agent release-check` gives a verdict that does not match the repo. Covers the contract, read-only rules, the missing-venv trap and how to prove a gate. |
| [signal-assessment](skills/signal-assessment/SKILL.md) | Use when scoring a repository's README quality, publish readiness, and generating an AI-backed improvement plan via repo-signal. |
| [stack-operations](skills/stack-operations/SKILL.md) | Use when working on mq-agent stack commands — sweep, report, alert, history, cockpit, release-check, release-notes, contract-check, release, loop, brain-gate, truth-export — or the .mq/repo-contract.json stack contract. |
| [verifier-mq-agent-tui](skills/verifier-mq-agent-tui/SKILL.md) | Verify a change to `mq-agent tui` by running it in an isolated tmux session and capturing the screen, instead of rerunning tests. Use when asked to verify that a TUI change really works, before committing one, or when a TUI fix needs before-and-after evidence. Not for other mq-agent commands. |
| [visual-analysis](skills/visual-analysis/SKILL.md) | Use when analyzing images, screenshots, or comparing visual assets. Covers object detection, palette extraction, content flags, reverse prompts, UI analysis, and image comparison via mq-image-analyze. |
<!-- END GENERATED SKILLS TABLE -->

## Skill to command mapping

| Skill | Command |
| ----- | ------- |
| repo-audit | `mq-agent audit .` |
| release-readiness | `mq-agent release-check` |
| repo-release-gate | `./release-check.sh --dry-run --json`, `mq-agent release-check <repo> --no-dry-run` |
| signal-assessment | `mq-agent signal .` |
| ci-diagnosis | `mq-agent fix-ci` |
| visual-analysis | `mq-image analyze`, `mq-image analyze-ui`, `mq-image compare` |
| mq-mcp-review-orchestration | `mq-agent review file/diff/repo` |
| mq-contract-owner-migration | canonical owner first + `mq-agent stack contract-check` |
| mq-feedback-control-plane | `mq-agent feedback <activation-readiness\|approve\|canary-run\|activate\|post-activation-check\|rollback\|policy>` |
| mq-state-recovery-audit | `mq-agent state <inventory\|snapshot\|verify\|restore>` |
| stack-operations | `mq-agent stack <status\|report\|sweep\|history\|alert\|release-check\|release-notes\|contract-check\|release\|cockpit\|run\|loop\|brain-gate\|truth-export>` |

## Safety modes

All skills respect the safety gate:

| Mode      | Behaviour                          |
|-----------|------------------------------------|
| read-only | Only read tools allowed            |
| suggest   | Plan shown, nothing executed       |
| execute   | Runs after safety check            |
| dangerous | No restrictions                    |

All commands support `--dry-run` and `--json`.
