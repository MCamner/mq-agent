---
name: repo-release-gate
description: Use when adding, fixing or reviewing a repository's root release-check.sh (the repo_release_check.v1 gate that `mq-agent release-check` and `stack release --preflight` run), or when `mq-agent release-check` gives a verdict that does not match the repo. Covers the contract, read-only rules, the missing-venv trap and how to prove a gate.
---

# Repo Release Gate

`mq-agent release-check <repo>` trusts the repo's own gate. When the repo has
an executable `release-check.sh` at its root, that script's status is the
verdict, with no planner or model. Without one, a local model plans the check,
and that path guessed wrong commands (pytest in a Java repo, flake8 in a ruff
repo). A wrong verdict is usually a missing or broken gate, not an mq-agent bug.

## When to use

- A repo has no root `release-check.sh`, or only a checklist script elsewhere
- `mq-agent release-check` says BLOCKED or "Not checked" and the repo is fine
- Writing or reviewing a gate's checks, flags or JSON output

## When not to use

- Releasing mq-agent itself — use `release-readiness`
- Running the cross-repo release pipeline — use `stack-operations`
- CI is red and the cause is unknown — use `ci-diagnosis`

## Evals

### Should trigger

- "atlas-one's release check ran pytest and found 0 tests"
- "add a release-check.sh to this repo"
- "release-check says ruff is not installed, but it is"
- "is this gate read-only?"

### Should not trigger

- "is mq-agent ready to release?" → use `release-readiness`
- "run stack release for mq-hal" → use `stack-operations`
- "why is CI failing on main?" → use `ci-diagnosis`

## Contract

Source of truth: `_run_release_check` in `mq_agent/tools/stack_release.py`.
Read it before changing a gate. In short:

- The root file is `release-check.sh` and must be executable. It is run as
  `./release-check.sh --dry-run --json` from the repo root.
- With `--json` it prints one `repo_release_check.v1` object: `schema`,
  `repo`, `status` (READY or BLOCKED), `blockers[]`, `warnings[]`,
  `evidence{}`. It exits 0, because the status carries the verdict.
- A non-zero exit, invalid JSON or a missing file counts as BLOCKED.
- The run has a 1200 s deadline.

## Rules

1. **Mirror CI.** Run the same checks the repo's workflows run. Read
   `.github/workflows/*.yml`; do not guess the test command from the language.
2. **Read-only.** The gate may not write into the worktree, including ignored
   files. Compile into `mktemp -d`, not `out/` or `build/`. A step that
   regenerates a tracked file in place stays CI-only; say so in the header.
3. **No activated venv.** mq-agent runs the gate from a plain subprocess. A
   tool installed only in the repo's `.venv` must be found there explicitly
   (prefer `.venv/bin/<tool>`, fall back to PATH for CI).
4. **Bash 3.2.** macOS runs `/bin/bash` 3.2. Guard empty arrays with
   `${arr[@]+"${arr[@]}"}`.

## Verify a gate

Each step needs its output as evidence:

1. `./release-check.sh` exits 0 and `./release-check.sh --dry-run --json`
   prints `"status": "READY"`. Also run it under `/bin/bash`.
2. `git status --porcelain --ignored | shasum` is the same before and after.
3. In a temporary clone, break a check (wrong `VERSION`, a test that does not
   compile). The gate must report BLOCKED and name the failing checks.
4. `mq-agent release-check <repo> --no-dry-run` shows the gate step and the
   same verdict. Only `--no-dry-run` is needed; `--approve` is not.

What this does not cover: writes inside an ignored directory that already
existed before the run do not change the porcelain listing.

## Reading `mq-agent release-check`

- The default is plan-only and ends "Not checked". Add `--no-dry-run`.
- A repo with a gate needs no model; Ollama may be down. Without a gate the
  check is planned, and an unreachable Ollama exits 1 with "Ollama is not
  reachable".
- The planned path (repos without a gate) runs every step, resolves paths
  against the target repo and fails `ready` on any failed or skipped step.
  If its verdict looks wrong, add a gate rather than tuning the plan.

## Report format

Return: gate present (yes/no), verdict and blockers, read-only result, the
negative test result, and what was not verified.
