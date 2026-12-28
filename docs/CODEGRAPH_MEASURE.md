# CodeGraph measurement

`mq-agent codegraph measure` runs one CodeGraph symbol lookup and counts its
output against reading the baseline files in full. The result is a
`codegraph-measurement.v1` record. mqobsidian owns that format; mq-agent runs the
measurement.

```bash
mq-agent codegraph measure "trace render_pack" --repo ../mqobsidian \
  --symbol render_pack --baseline scripts/generate-context-pack.py \
  --verify-command "python3 -m unittest tests.test_context_pack_queries" \
  --output render-pack.json
mq-agent codegraph validate render-pack.json
```

Without `--output` the record goes to stdout. An existing file is never
overwritten. Nothing is stored anywhere else, and the record is not evidence for
routing or memory promotion.

## What counts as a hit

CodeGraph exits 0 when a symbol is missing and can answer with a different,
similar symbol. The command therefore records a hit only when the output defines
the exact symbol name in one of the `--baseline` files. Anything else is recorded
as a miss: 0 CodeGraph lines, no reduction, and `fallback.used: true`.

The measurement stops with exit 1 if the index is missing, has pending changes
or belongs to another worktree.

## Fields

| Field | Source |
| --- | --- |
| `codegraph_lines` | Lines printed by `codegraph node SYMBOL`; 0 for a miss |
| `baseline_lines` | Total lines in the `--baseline` files |
| `source_reads` | 0 for a hit; the number of baseline files for a miss |
| `reduction_pct` | Computed from the two line counts, so stored under `inferred` |
| `verification.result` | Exit status of `--verify-command`; `not-run` without it |
| `correctness_claimed` | True only for a hit whose verification passed |

A failing verification command is a result, not an error: the record says `fail`
and the exit status is 0. The command runs in the repository without a shell.

## Limits

- One repository and one symbol per run. The `cross-repo-contract` task type is
  not produced.
- Baseline files must be all Python or all shell, the only single-repo task types
  in the contract.
- Absolute and home paths are refused in the task, symbol and verification
  command, because the records are meant to be publishable.
