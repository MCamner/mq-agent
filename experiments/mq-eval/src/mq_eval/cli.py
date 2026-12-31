"""Exit codes: 0 clean, 1 failed cases or a worse candidate, 2 invalid input,
3 incomplete or not comparable."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .adapters import ADAPTERS
from .comparison import compare, load_results
from .runner import run_suite
from .suite import Suite

ROOT = Path(__file__).resolve().parents[2]


def _run(suite: Suite, args) -> int:
    runs = run_suite(suite, ADAPTERS[args.adapter], args.out, run_id=args.run_id)
    rows = [{'case_id': r.result['case_id'], 'run': r.result['run']['status'],
             'verification': r.result['verification']['status'],
             'comparable': r.result['comparability']['valid'],
             'counts': {m['name']: m['value'] for m in r.result['measurements'] if m['unit'] == 'count'},
             'details': list(r.details)} for r in runs]
    print(json.dumps({'adapter': args.adapter, 'out': str(args.out), 'cases': rows}, indent=2))
    statuses = {row['verification'] for row in rows}
    return 3 if statuses - {'PASS', 'FAIL'} else 1 if 'FAIL' in statuses else 0


def _compare(suite: Suite, args) -> int:
    report = compare(suite, load_results(args.baseline), load_results(args.candidate))
    print(json.dumps(report, indent=2))
    return {'BLOCKED': 3, 'CANDIDATE_WORSE': 1, 'CONFLICTING_EVIDENCE': 1}.get(report['verdict'], 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='mq-eval', description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT, help='directory holding suites/ and fixtures/')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('validate', help='load the suite and check every binding')
    run = commands.add_parser('run', help='run one adapter over every case')
    run.add_argument('--adapter', choices=sorted(ADAPTERS), required=True)
    run.add_argument('--out', type=Path, required=True, help='new directory for result files')
    run.add_argument('--run-id')
    diff = commands.add_parser('compare', help='compare two result directories')
    diff.add_argument('--baseline', type=Path, required=True)
    diff.add_argument('--candidate', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        suite = Suite.load(args.root)
        if args.command == 'run':
            return _run(suite, args)
        if args.command == 'compare':
            return _compare(suite, args)
        print(json.dumps({'suite_sha256': suite.sha256, 'cases': len(suite.manifest['cases'])}))
        return 0
    except (OSError, ValueError) as exc:
        print(f'mq-eval: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
