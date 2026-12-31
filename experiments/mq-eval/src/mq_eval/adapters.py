"""Two deterministic local adapters: a baseline and a planted regression.

They are plumbing fixtures. Solving these cases says nothing about any model.
The source runs inside the sandbox, where the case input is the global `data`.
"""
from __future__ import annotations

from dataclasses import dataclass

_SOURCE = r'''
import json
import re

material = data["material"]
task = data["task_class"]


def review():
    # A return value that differs between the removed and the added line.
    lines, branch, removed, number = [], None, None, material["first_line"] - 1
    for text in material["patch"].splitlines()[3:]:
        if text.startswith("-"):
            removed = text[1:].strip()
            continue
        number += 1
        if text.startswith("+"):
            if removed != text[1:].strip():
                lines.append((branch, number))
        elif text.strip().startswith("if "):
            branch = ("rate-limit-branch" if "429" in text else
                      "auth-branch" if "401" in text else "not-found-branch")
    return [{"id": name, "path": material["path"], "line": line, "severity": "medium"}
            for name, line in lines]


def docs():
    claims = {"Run writes GitHub": ("run-writes-github", "run_writes_github"),
              "Resume workflow": ("resume-workflow", "resume_workflow")}
    found = []
    for number, text in enumerate(material["documentation"].splitlines(), 1):
        name = None
        for label, (issue, key) in claims.items():
            match = re.fullmatch(label + r": (true|false)\.", text)
            if match and (match[1] == "true") != material["contract"][key]:
                name = issue
        for command in re.findall(r"`mq-agent follow-up ([a-z-]+)`", text):
            if command not in material["commands"]:
                name = "unknown-command"
        if name:
            found.append({"id": name, "path": material["path"], "line": number, "severity": "medium"})
    return found


def debug():
    if material["failure"] is None:
        return {"root_cause": "none", "patch": None}
    failure = material["failure"].lower()
    expected = re.search(r"expected (\w+)", failure)[1]
    rule = next(r for r in material["rules"] if any(m in failure for m in r["markers"]))
    before = material["source"].splitlines()[rule["line"] - material["first_line"]]
    patch = {"path": material["path"], "line": rule["line"], "before": before,
             "after": before.replace(rule["result"], expected)}
    return {"root_cause": rule["id"], "patch": patch}


if task == "ci-debugging":
    answer = debug()
else:
    answer = {"findings": (review() if task == "code-review" else docs())}
    if task == "code-review":
        answer["findings"] = answer["findings"][:REVIEW_LIMIT]
print(json.dumps(answer))
'''


@dataclass(frozen=True)
class Adapter:
    config_id: str
    source: str


ADAPTERS = {
    'baseline': Adapter('baseline', 'REVIEW_LIMIT = None\n' + _SOURCE),
    # Planted regression: the review stops after the first finding. Every other
    # case, including the clean controls, still passes.
    'regression': Adapter('regression', 'REVIEW_LIMIT = 1\n' + _SOURCE),
}
