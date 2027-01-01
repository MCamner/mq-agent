# Should mq-eval get its own repository?

**Status:** decided 2027-01-01 by the operator: keep `mq-eval` in `mq-agent` for now.
**Evidence recorded:** 2026-12-30.

The plan sets two conditions for a separate repository: the bench can be
installed and run on its own, and it verifies something the F3 feedback engine
in `mq-agent` does not.

| Condition | Observed | Met |
| --- | --- | --- |
| No `mq-agent` import | Installed in an environment without `mq-agent`; all six cases ran | Yes |
| Runs from an installed package alone | The wheel has no suite or fixtures; `--root` must point at a checkout | No |
| Adds to F3 | F3 compares metrics of recorded experiments. This bench checks task answers against executable keys | Yes |
| Has a consumer | None. The only adapters are the two test adapters in this directory | No |
| Runs on Linux | Runner logic is tested there; the sandbox backend is macOS only | Partly |

## Decision

Keep the experiment in `mq-agent` for now. A separate repository would add a
release process, a contract declaration and CI for a tool nobody uses yet.

Reconsider when at least one real configuration has been evaluated, or when a
second repository needs the bench. Before a move, package the suite and
fixtures, and decide whether Linux needs its own sandbox backend.
