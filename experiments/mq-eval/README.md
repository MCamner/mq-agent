# mq-eval experiment — stage 1

An isolated fixture and verifier experiment. It is not imported by the
`mq-agent` runtime or included in its wheel.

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

Answer-key directory separation is not access control. A future runner must
isolate candidates and expose only the selected input, never the `Suite`
object, answer keys or repository filesystem. The loader's optional trusted
suite hash must come from outside a mutable suite when integrity matters.
Result binding checks are semantic guards, not a complete result validator or
exporter. Canonical eval schemas remain owned by mqobsidian.

Stage 1 covers malformed and tampered suites, duplicate case IDs, raw-byte
hashes, case/result binding, chronology, clean controls and plausible wrong
answers. `tests/test_mq_eval_stage1.py` in the repository root runs these tests
in a child Python process with plugin autoload disabled. Inside that process,
network connections, DNS and further child processes are refused; this guard
is tested too. Regeneration is checked twice without Git or network access.
This is a test guard, not an operating-system sandbox for untrusted agents.

The root CI job already checks out canonical mqobsidian contracts. Its normal
pytest run validates the suite directly against that owner's schema without
vendoring a copy. To run the same check locally:

```sh
MQ_EVAL_CANONICAL_ROOT="${MQ_OBSIDIAN_DIR:-$HOME/mqobsidian}" \
  python -m pytest tests/test_mq_eval_stage1.py -q
```

Without a canonical checkout the schema check is explicitly skipped; setting
an invalid path fails. The normal root release tests include the offline
verifier tests, and CI/release lint includes this experiment. There is no agent
runner, timeout enforcement, result export or comparison support in stage 1;
those belong to later stages. Timeout values are suite metadata only.

The source commit is a baseline, not a claim that synthetic mutations existed
at that commit. Input hashes identify those mutations. Published suite versions
are immutable: future changes to inputs, keys or expectations need a new suite
version; do not silently regenerate a previously released version.
