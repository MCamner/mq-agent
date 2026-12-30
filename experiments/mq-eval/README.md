# mq-eval experiment — stage 1 in progress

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

Remaining stage-1 work: broader malformed-suite/result-binding tests, canonical
contract validation, CI integration and final roadmap documentation. There is
no agent runner, timeout enforcement, result export or comparison support in
this increment; those belong to later stages.
