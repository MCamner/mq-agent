# Approved PR continuation

Follow-up phase 4 adds an **explicit** continuation command. `follow-up run`,
the launchd watcher and the workflow runner stay read-only. The first action is
`squash_merge` to `main`; no arbitrary actions, branch deletion, force push,
GitHub auto-merge or admin-bypass mode are supported.

## Ownership and deployment

mq-agent owns private approvals, authorization, intent/receipt persistence and
main verification. mq-mcp owns the GitHub executor and the only PUT request.
Install the matching mq-agent first (including `follow-up continuation broker`),
then the matching mq-mcp. Enable `MQ_MCP_ALLOW_GITHUB_MERGE=1` in the server's
trusted environment and restart it. The default is disabled. A missing or old
broker/server fails closed. This change does not install or enable either one.

The two local processes must run as the same OS user, use the same private
`MQ_PR_CONTINUATION_ROOT` (default `~/.mq/pr-continuation/v1/`) and the same
GitHub.com login. The broker trusts that user's private files; this is not
cross-user authentication or protection against that user rewriting the store.
Approvals are created only by the explicit CLI, never by an MCP approval tool.
Runtime schema: `schemas/pr_merge_approval.schema.json`, owned by mq-agent.
It is separate from the unchanged public follow-up task schemas.

## Commands

Review the PR and copy its full head SHA first:

```sh
mq-agent follow-up continuation approve --repo OWNER/REPO --pr 123 \
  --head REVIEWED_40_CHARACTER_SHA --hours 1 --confirm
mq-agent follow-up continuation show APPROVAL_ID
mq-agent follow-up continuation execute APPROVAL_ID --wait-seconds 3600
mq-agent follow-up continuation revoke APPROVAL_ID
```

`approve` reads live policy through `github_merge_preflight`, validates the
explicit head, and binds operator, repo, PR, squash action, head, main revision,
policy fingerprint and expiry (1–24 hours). It never replaces an existing id.
Changing head, main or policy needs a new reviewed approval. Waiting holds no
lock and can be stopped with `revoke` or by exiting the command. Revocation is
serialized with dispatch: it can stop a waiting approval, but cannot undo an
already in-flight network operation. A busy transaction is reported, not ignored.

`execute` makes one bounded attempt by default. `--wait-seconds` optionally
keeps this explicit command alive, polling at `--interval` (default 30 seconds).
It is not installed into the watcher. After restart, use the same approval id;
there is no automatic replay of a mutating workflow step.

## Dispatch and recovery

1. mq-mcp reads the approval, GitHub identity, current PR and current branch
   protection/rules and required check runs. Missing, ambiguous, skipped,
   incomplete, stale (>24 h) or future CI evidence cannot authorize a merge.
   The PR must be open, non-draft, mergeable and `mergeable_state=clean`.
2. The mq-agent broker acquires the per-approval OS lock, checks actor/policy
   and lifetime again, and durably records `attempted` **before** granting
   dispatch. Store errors prevent dispatch. The broker holds the lock until
   the executor closes its pipe (including on process exit).
3. While holding this transaction, mq-mcp re-fetches preconditions and expiry.
   Its sole write is `PUT /repos/O/R/pulls/N/merge` with `sha=REVIEWED_HEAD`
   and `merge_method=squash`. GitHub compares the head at this boundary and
   applies server-side rules. There is no auto-merge registration or bypass flag.
4. Even after a successful PUT, mq-mcp observes the merged PR with GET before
   recording the merge revision. A timeout/lost response leaves an uncertain
   attempt. Subsequent execution only reconciles with GET, never sends PUT again.
   A crash before PUT may therefore consume an approval without merging; review
   the remote state before explicitly creating a replacement approval.
5. A merge receipt is not verified main. mq-agent reuses `GitHubObserver` and
   `completion_satisfied(main_verified)` on GitHub.com. The exact merge revision
   must still be current main and every required check must pass on it. A later
   main revision yields `main_changed`; failed/missing evidence never yields
   `main_verified`. Successful verification is stored with its timestamp and
   remains historical evidence, not a live health claim.

All preflight reads are snapshots. GitHub only offers an atomic head-SHA
condition for this merge API, not an atomic comparison of the local policy/base
fingerprint; those are rechecked immediately before the request. GitHub remains
the final authority for branch protection during the request.

## Results and rollback

`waiting` and `main_pending` mean the bounded wait ended without claiming the
whole task complete. `denied`, `uncertain` and `main_changed` need operator
attention (exit 2). `main_verified` is the successful full completion result.
`show` distinguishes approved, revoked, attempted and merged, with separate
intent/receipt/verification fields. Provider text and credentials are not stored.

Stop invoking `execute` and disable the server environment flag to disable
writes. Existing approvals/journals remain for read-only inspection. The old
watcher continues unchanged. No automatic purge is provided.

## Verification

```sh
python -m pytest tests/test_pr_continuation*.py tests/test_follow_up*.py -q
MQ_MCP_TEST_ROOT=../mq-mcp python -m pytest tests/test_pr_continuation_integration.py -q
```

The cross-repo integration uses a real private broker process and a fake `gh`
subprocess. It tests one PUT, a lost response and GET-only recovery. No live
merge or deployment is claimed by these tests.
