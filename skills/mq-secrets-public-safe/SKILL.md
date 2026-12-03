---
name: mq-secrets-public-safe
description: Scans MQ repos for secrets, private paths, unsafe generated context, and public-boundary leaks before commits, releases, or publishing. Use before public PRs, generated AGENTS/CLAUDE files, CI changes, or repo publication.
---

# MQ Secrets Public Safe

Use this skill before publishing, committing generated context, opening public PRs, or changing CI/CD.

## MQ principle

Public output must contain contracts and portable placeholders, not private machine state.

## Scan targets

Check:

- secrets
- tokens
- session cookies
- private absolute paths
- hostnames/usernames
- local-only config
- generated context surfaces
- CI/CD env usage

## Fast scan

```bash
git status --short
git diff --stat
git grep -n '/Users/' || true
git grep -niE '<your-username>|<your-hostname>|<location>' || true   # tune locally; do not commit real identifiers
git grep -n 'ghp_\|github_pat_\|sk-[A-Za-z0-9]\|xoxb-' || true
git grep -n 'JSESSIONID\|password\|passwd\|secret\|token\|api_key' || true
```

When a match is a safe example, mark it explicitly as example/test/docs.

## Gotchas

- In this macOS zsh, `grep` is an alias for `ugrep --ignore-files`. It honors
  `.gitignore`, so `grep -r` silently skips `.env` and other ignored files and
  a secret scan can report "0 matches" while a key sits in `.env`. `git grep`
  only sees tracked files, which is right for "what is published" but not for
  "what is on disk". For on-disk scans use `rg -uu -I` (exclude `.git`,
  `node_modules`, `.venv*`, `site-packages`, binaries) or `/usr/bin/grep -r`.
- Before trusting an empty result, run a positive control: plant a fake value
  in an ignored `.env`, confirm the scan finds it, then remove it.
- Recursive scans of `~` stall in iCloud-synced `~/Documents`. Scope the scan.

## MQ generated-context rule

Allowed:

```text
$MQ_OBSIDIAN_DIR
<path-to-repo>
<set-via-env>
```

Not allowed in public committed files:

```text
/Users/<name>/...
C:\Users\<name>\...
real PAT/token/session/cookie values
machine-specific server names unless intentionally documented
```

## CI/CD rules

Check:

- secrets are referenced through GitHub Actions secrets or environment variables
- no secrets are echoed in logs
- no deploy IDs or tokens are hardcoded
- destructive workflows require branch/environment protection
- public-safe scan runs before publishing generated files

## Rotation response

If a real secret is found:

1. Do not print it.
2. Identify file and type only.
3. Recommend immediate rotation.
4. Recommend removal from Git history if committed.
5. Add prevention gate.

Output:

```md
## Secret/public-safe finding

- File: `path`
- Type: token/private-path/session-cookie/etc.
- Committed? yes/no/unknown
- Risk: low/medium/high
- Required action: rotate/remove/sanitize
```

## Final report

```md
## Public-safe summary

| Check | Result | Notes |
|---|---|---|
| Private paths | pass/fail | |
| Tokens/secrets | pass/fail | |
| Generated context | pass/fail | |
| CI/CD leakage | pass/fail | |

## Required fixes
- <fix>

## Safe to publish?
Yes/No
```

## Evals

### Should trigger

- "check this for secrets before I open the PR"
- "is this generated AGENTS.md safe to publish?"
- "I changed the workflow env vars — anything leaking?"
- "scan before we make this repo public"

### Should not trigger

- "audit code quality and test coverage" → use `repo-audit`
- "score the README for publish readiness" → use `signal-assessment`
- "the release gate is red" → use `release-readiness`

## Guardrails

Never:

- display full secret values
- commit cleanup without approval
- assume generated files are safe without scanning
- replace secrets with fake-looking real tokens; use placeholders only
