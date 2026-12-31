# mq-eval experiment

An isolated bench that runs an adapter on fixed tasks and checks its answers.
It is not imported by the `mq-agent` runtime or included in its wheel.

Six cases cover code review, CI debugging and documentation checks. Each task
class has a broken positive case and a clean negative control. Inputs and
script-generated answer keys live in separate directories. The suite binds
both byte hashes, verifier version and the exact public source commit recorded
in `fixtures/source/pinned.json`. Controlled mutations are synthetic; these
cases do not establish agent quality or constitute a human-reviewed benchmark.

From the repository root, using an environment with pytest installed:

```sh
python -m pytest experiments/mq-eval/tests -q
python experiments/mq-eval/tools/generate_fixtures.py --check
python experiments/mq-eval/tools/generate_fixtures.py --capture . --check
```

The first two commands use only local fixture files. The last also audits the
snapshot against two Git blobs at the pinned commit; it never fetches. To
regenerate fixtures deterministically from the stored snapshot, omit `--check`.

Trusted callers load `mq_eval.suite.Suite` from this experiment's `src/` and
call `mq_eval.verifiers.verify(suite, case_id, response)`. Candidate responses
follow the `response_contract` in each input. Review and documentation checks
match issue identity, path, line and severity, counting misses and false alarms.
CI checks accept a constrained single return-string replacement and interpret
trusted classification rules against regression and control checks. They do
not execute candidate code or arbitrary patches.

Answer-key directory separation is not access control. The runner isolates
candidates and exposes only the selected input, never the `Suite` object,
answer keys or repository filesystem. The loader's optional trusted
suite hash must come from outside a mutable suite when integrity matters.
Result binding checks are semantic guards, not a complete result validator.
Canonical eval schemas remain owned by mqobsidian.

The suite and verifier tests cover malformed and tampered suites, duplicate
case IDs, raw-byte hashes, case/result binding, chronology, clean controls and plausible wrong
answers. `tests/test_mq_eval_stage1.py` in the repository root runs these tests
in a child Python process with plugin autoload disabled. Inside that process,
network connections, DNS and further child processes are refused; this guard
is tested too. Regeneration is checked twice without Git or network access.
This is a test guard, separate from the sandbox described below. Tests marked
`sandbox` start real child processes and are exempt from it.

The root CI job already checks out canonical mqobsidian contracts. Its normal
pytest run validates the suite directly against that owner's schema without
vendoring a copy. To run the same check locally:

```sh
MQ_EVAL_CANONICAL_ROOT="${MQ_OBSIDIAN_DIR:-$HOME/mqobsidian}" \
  python -m pytest tests/test_mq_eval_stage1.py -q
```

Without a canonical checkout the schema check is explicitly skipped; setting
an invalid path fails. The normal root release tests include the offline
verifier tests, and CI/release lint includes this experiment.

## Running and comparing

From this directory, on macOS:

```sh
export PYTHONPATH=src
python -m mq_eval.cli validate
python -m mq_eval.cli run --adapter baseline --out /tmp/eval-baseline
python -m mq_eval.cli run --adapter regression --out /tmp/eval-regression
python -m mq_eval.cli compare --baseline /tmp/eval-baseline --candidate /tmp/eval-regression
```

The last command exits with 1 and `CANDIDATE_WORSE`: the `regression` adapter
stops its review after the first finding. Both adapters are deterministic local
scripts that exist to test the bench. They are not agents.

`run` writes one `mq.eval-result.v1` file per case and refuses an existing
output directory. Each file records three separate facts:

| Outcome | `run.status` | `verification` | Comparable |
| --- | --- | --- | --- |
| Correct answer | `completed` | `PASS` | yes |
| Wrong or unreadable answer | `completed` | `FAIL` | yes |
| Case timeout | `timeout` | `UNAVAILABLE` | no |
| Crash, denied access, output limit, no sandbox | `error` | `UNAVAILABLE` | no |

Token and cost values are absent with a reason, never zero.

`compare` reuses the F3 verdict names. A missing or unfinished case, or a
different suite, target, answer key, verifier, runtime or execution policy,
gives `BLOCKED`. Results that contradict themselves are rejected as invalid.

| Exit code | Meaning |
| --- | --- |
| 0 | All cases passed, or the candidate is not worse |
| 1 | A case failed, or the candidate is worse or conflicting |
| 2 | Invalid input |
| 3 | Incomplete or not comparable |

## Isolation

Each case runs in a new temporary directory under macOS `sandbox-exec`, with
network and child processes denied. It can read its own workspace, system
libraries and the Python installation. CPU time, output, open files and wall
time are limited. Tests try to read a real answer key, write to the host, open
a connection, fork and run forever.

Known limits:

- Memory is not bounded: macOS rejects the relevant resource limits.
- File metadata, such as existence and size, is visible outside the workspace.
- There is no Linux backend. Without `sandbox-exec` every case ends as `error`;
  nothing runs unprotected. Linux CI tests the runner and comparison with
  trusted in-process adapters, and the macOS CI job runs the real sandbox.

See [docs/extraction-decision.md](docs/extraction-decision.md) for the evidence
on moving the bench to its own repository.

## Suite versions

The source commit is a baseline, not a claim that synthetic mutations existed
at that commit. Input hashes identify those mutations. Published suite versions
are immutable: future changes to inputs, keys or expectations need a new suite
version; do not silently regenerate a previously released version.
