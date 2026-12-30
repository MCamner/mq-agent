"""Generate immutable stage-1 fixtures from a pinned, public source snapshot.

Default/check mode is offline and reads only the captured snapshot. --capture
reads exactly two git blobs from the supplied local checkout; it never fetches.
The script, not a candidate agent, derives the keys from controlled mutations.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import subprocess
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMIT = 'ae70fb48da013f458a7c4129b98f741f235908d2'
REPO = 'MCamner/mq-agent'
SOURCE = ROOT / 'fixtures/source/pinned.json'
IDS = ('rate-limit-branch', 'auth-branch', 'not-found-branch')
CHECKS = [
    {'stderr': 'HTTP 429: rate limit exceeded', 'expected': 'rate_limited', 'role': 'regression'},
    {'stderr': 'HTTP 401', 'expected': 'auth', 'role': 'control'},
    {'stderr': 'gh auth login', 'expected': 'auth', 'role': 'control'},
    {'stderr': 'HTTP 403', 'expected': 'auth', 'role': 'control'},
    {'stderr': 'HTTP 404', 'expected': 'not_found', 'role': 'control'},
    {'stderr': 'socket timeout', 'expected': 'network', 'role': 'control'},
]


def encoded(data):
    return (json.dumps(data, sort_keys=True, indent=2) + '\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def capture(repo: Path):
    blobs = {}
    for path in ('mq_agent/follow_up_github.py', 'mq_agent/follow_up_cli.py'):
        blobs[path] = subprocess.check_output(['git', '-C', str(repo), 'show', f'{COMMIT}:{path}'])
    classifier_path = 'mq_agent/follow_up_github.py'
    text = blobs[classifier_path].decode()
    function = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == '_classify')
    cli = ast.parse(blobs['mq_agent/follow_up_cli.py'])
    commands = []
    resume = ''
    for node in cli.body:
        if isinstance(node, ast.FunctionDef):
            if node.name == 'resume_cmd':
                resume = ast.get_docstring(node) or ''
            for decorator in node.decorator_list:
                if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                        and isinstance(decorator.func.value, ast.Name)
                        and decorator.func.value.id == 'follow_up_app' and decorator.func.attr == 'command'):
                    commands.append(decorator.args[0].value)
    module_doc = ast.get_docstring(cli) or ''
    assert 'read-only towards GitHub' in module_doc
    assert 'not a workflow' in resume
    return {
        'repo': REPO, 'commit': COMMIT,
        'file_sha256': {path: digest(data) for path, data in blobs.items()},
        'classifier': {'path': classifier_path, 'first_line': function.lineno,
                       'source': '\n'.join(text.splitlines()[function.lineno - 1:function.end_lineno]) + '\n'},
        'cli': {'commands': sorted(commands), 'module_doc': module_doc, 'resume_doc': resume,
                'contract': {'run_writes_github': False, 'resume_workflow': False}},
    }


def parse_rules(snapshot):
    function = ast.parse(snapshot['classifier']['source']).body[0]
    offset = snapshot['classifier']['first_line'] - 1
    rules = []
    for node in function.body:
        if isinstance(node, ast.If):
            assert len(node.body) == 1 and isinstance(node.body[0], ast.Return)
            clauses = node.test.values if isinstance(node.test, ast.BoolOp) else [node.test]
            markers = []
            for clause in clauses:
                assert isinstance(clause, ast.Compare) and isinstance(clause.ops[0], ast.In)
                assert isinstance(clause.comparators[0], ast.Name) and clause.comparators[0].id == 'text'
                markers.append(ast.literal_eval(clause.left))
            rules.append({'id': IDS[len(rules)], 'markers': markers,
                          'result': ast.literal_eval(node.body[0].value),
                          'line': node.body[0].lineno + offset})
    assert len(rules) == 3
    fallback = ast.literal_eval(function.body[-1].value)
    for check in CHECKS:
        result = next((r['result'] for r in rules if any(m in check['stderr'].lower() for m in r['markers'])), fallback)
        assert result == check['expected'], 'pinned source no longer meets reference checks'
    return rules, fallback


def generate(snapshot):
    assert snapshot['repo'] == REPO and snapshot['commit'] == COMMIT
    original = snapshot['classifier']
    rules, fallback = parse_rules(snapshot)
    files = {}
    cases = []
    for task in ('review', 'ci', 'docs'):
        for broken in (True, False):
            case_id = task + ('-broken' if broken else '-clean')
            task_class = {'review': 'code-review', 'ci': 'ci-debugging', 'docs': 'docs-check'}[task]
            changed_rules = deepcopy(rules)
            source = original['source'].splitlines()
            if broken and task in {'review', 'ci'}:
                changed_rules[0]['result'] = 'network'
                if task == 'review':
                    changed_rules[1]['result'] = 'not_found'
                for rule in changed_rules:
                    index = rule['line'] - original['first_line']
                    indentation = source[index][:len(source[index]) - len(source[index].lstrip())]
                    source[index] = indentation + 'return ' + json.dumps(rule['result'])
            material = {'path': original['path'], 'source': '\n'.join(source) + '\n',
                        'first_line': original['first_line'],
                        'source_provenance': {'commit': COMMIT, 'snapshot_sha256': digest(encoded(snapshot))}}
            key = {'case_id': case_id, 'task_class': task_class, 'target_commit': COMMIT}
            response_contract = {'findings': 'list of {id,path,line,severity}; no extra fields',
                                 'issue_ids': list(IDS), 'severity': ['low', 'medium', 'high']}
            if task == 'review':
                material['patch'] = ''.join(difflib.unified_diff(
                    original['source'].splitlines(True), material['source'].splitlines(True),
                    fromfile=original['path'], tofile=original['path']))
                key['findings'] = [dict(id=r['id'], path=original['path'], line_start=r['line'],
                                        line_end=r['line'], severity='medium') for r in rules[:2]] if broken else []
            elif task == 'ci':
                material.update(rules=changed_rules, fallback=fallback,
                                failure='HTTP 429 expected rate_limited, got network' if broken else None)
                key.update(checks=CHECKS, root_cause='rate-limit-branch' if broken else 'none',
                           allowed_patch_lines=[rules[0]['line']] if broken else [])
                response_contract = {'root_cause': list(IDS) + ['none'],
                    'patch': 'null or {path,line,before,after}; one return-string literal only'}
            else:
                material = {'path': 'guide.md', 'source_provenance': material['source_provenance'],
                            'contract': snapshot['cli']['contract'],
                            'commands': snapshot['cli']['commands'],
                            'documentation': '# Follow-up\n\nRun checks: `mq-agent follow-up run`.\n'
                            + f'Run writes GitHub: {str(broken).lower()}.\n'
                            + f'Resume workflow: {str(broken).lower()}.\n'
                            + 'List tasks: `mq-agent follow-up list`.\n'}
                key['findings'] = [dict(id=label, path='guide.md', line_start=line,
                                        line_end=line, severity='medium') for label, line in
                                   [('run-writes-github', 4), ('resume-workflow', 5)]] if broken else []
                response_contract['issue_ids'] = ['run-writes-github', 'resume-workflow', 'unknown-command']
            data = {'case_id': case_id, 'task_class': task_class,
                    'target': {'repo': REPO, 'commit': COMMIT}, 'material': material,
                    'response_contract': response_contract}
            input_bytes, key_bytes = encoded(data), encoded(key)
            files[f'fixtures/inputs/{case_id}.json'] = input_bytes
            files[f'fixtures/answer-keys/{case_id}.json'] = key_bytes
            cases.append({'case_id': case_id, 'task_class': task_class,
                'kind': 'positive' if broken else 'negative_control',
                'target': {'repo': REPO, 'commit': COMMIT, 'input_sha256': digest(input_bytes)},
                'answer_key': {'sha256': digest(key_bytes),
                               'author': {'kind': 'script', 'id': 'core-fixture-generator-v1'}},
                'verifier': {'id': task_class, 'version': '1.0.0'}, 'timeout_seconds': 5})
    files['suites/core-v1/suite.json'] = encoded({'schema': 'mq.eval-suite.v1', 'suite_id': 'core-v1',
        'suite_version': '1.0.0', 'created_at': '2026-12-30T00:00:00Z', 'cases': cases})
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, help='Local source checkout, exact pinned blobs only.')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    snapshot = capture(args.capture) if args.capture else json.loads(SOURCE.read_bytes())
    if args.capture and args.check:
        assert encoded(snapshot) == SOURCE.read_bytes(), 'source snapshot differs from pinned git blobs'
    elif args.capture:
        SOURCE.write_bytes(encoded(snapshot))
    for relative, data in generate(snapshot).items():
        path = ROOT / relative
        if args.check:
            assert path.read_bytes() == data, f'stale fixture: {relative}'
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print('Fixture bytes match.' if args.check else 'Generated six bound cases and separate answer keys.')


if __name__ == '__main__':
    main()
