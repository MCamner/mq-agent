import re
import subprocess
from pathlib import Path

from mq_agent.core.tool_contract import produces

_EXCLUDE_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build", ".eggs"}


#: Files that are never worth offering to a reader.
#:
#: Discovery output is consumed by later steps, so anything listed here is
#: something a review will actually open. `.DS_Store` is binary, and its content
#: reached the evidence material the first time the dependency chain worked.
_EXCLUDE_FILES = {".DS_Store"}

#: Files that must not be offered to a reader.
#:
#: A secret in the material is quotable evidence: it is what the model is asked
#: to review and what its citations are checked against, and a review is
#: something people paste into issues and chat. Excluding at discovery is the
#: only place that helps — once a secret is in the material it has already been
#: sent to a model, and filtering the answer leaves the exposure and hides the
#: trace of it.
_SECRET_FILES = {
    ".env",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials",
}

#: Matched as prefixes, because a key is routinely kept under a qualified name.
#: `id_rsa_work` and `id_rsa.bak` are the same secret as `id_rsa`, and an exact
#: list would miss both. `id_rsa.pub` goes with them: it is harmless to read and
#: it is not documentation, so nothing is lost by leaving it out.
_SECRET_PREFIXES = ("id_dsa", "id_ecdsa", "id_ed25519", "id_rsa")
_SECRET_SUFFIXES = {".key", ".keystore", ".p12", ".pem", ".pfx"}

#: `.env.example` is documentation, and a docs audit that cannot see it is
#: worse off. Only these spellings are readable; `.env.local` is not.
_ENV_TEMPLATE_SUFFIXES = {"example", "sample", "template", "dist"}


def _is_secret(name: str) -> bool:
    if name in _SECRET_FILES or Path(name).suffix in _SECRET_SUFFIXES:
        return True
    if name.startswith(_SECRET_PREFIXES):
        return True
    if name.startswith(".env."):
        return name.rsplit(".", 1)[-1] not in _ENV_TEMPLATE_SUFFIXES
    return False


def _excluded(path: Path) -> bool:
    return (
        bool(_EXCLUDE_DIRS & set(path.parts))
        or path.name in _EXCLUDE_FILES
        or _is_secret(path.name)
    )


def _usable(root_as_given: str, found: Path, root_resolved: Path) -> str:
    """A path the caller can hand straight to a reader.

    These tools declare that they produce paths, so a later step may be built
    from what they return. A name relative to a search root the consumer never
    saw is only meaningful inside this function — `read_file` given
    `tool_contract.py` looks in the wrong place and truthfully reports that no
    such file exists. Keeping the caller's own root on the front makes the
    output usable in the frame the caller is actually in.
    """
    return str(Path(root_as_given) / found.relative_to(root_resolved))


def repo_summary(path: str = ".") -> str:
    p = Path(path).resolve()

    branch = _git(["branch", "--show-current"], p)
    recent = _git(["log", "--oneline", "-5"], p)
    status = _git(["status", "--short"], p) or "clean"

    all_files = [f for f in p.rglob("*") if f.is_file() and not _excluded(f)]
    py_files = sum(1 for f in all_files if f.suffix == ".py")

    lines = [
        f"Repo:   {p.name}",
        f"Branch: {branch}",
        f"Files:  {len(all_files)} total, {py_files} Python",
        f"Status: {status}",
        "",
        "Recent commits:",
        recent or "(none)",
    ]
    return "\n".join(lines)


def _globs(pattern: str) -> list[str]:
    """The glob patterns one search pattern stands for.

    Planners write search patterns the way a shell or a regex would:
    `*.{py,toml}`, `setup.*|pyproject.*`, `*changelog*` for CHANGELOG.md. glob
    has no alternation and pathlib matches case-sensitively, so each of those
    matched nothing although the files existed. `|` separates alternatives,
    `{a,b}` expands as a shell expands it, and letters match either case — as
    the macOS filesystem itself does.
    """
    alternatives = [part.strip() for part in pattern.split("|") if part.strip()]
    expanded = [g for part in alternatives or [pattern] for g in _expand_braces(part)]
    return list(dict.fromkeys(_caseless(g) for g in expanded))


def _expand_braces(pattern: str) -> list[str]:
    match = re.search(r"\{([^{}]*,[^{}]*)\}", pattern)
    if not match:
        return [pattern]
    head, tail = pattern[: match.start()], pattern[match.end():]
    return [g for option in match.group(1).split(",") for g in _expand_braces(head + option + tail)]


def _caseless(pattern: str) -> str:
    out, in_class = [], False
    for char in pattern:
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        if char.isalpha() and not in_class:
            out.append(f"[{char.lower()}{char.upper()}]")
        else:
            out.append(char)
    return "".join(out)


@produces("paths")
def list_files(path: str = ".", pattern: str = "*") -> str:
    p = Path(path).resolve()
    files = sorted(
        {f for g in _globs(pattern) for f in p.glob(g) if f.is_file() and not _excluded(f)}
    )
    return "\n".join(_usable(path, f, p) for f in files[:100])


def read_file(path: str = "", file_path: str = "") -> str:
    resolved = path or file_path
    if not resolved:
        return "Error: provide path or file_path argument"
    p = Path(resolved)
    if not p.exists():
        return f"File not found: {resolved}"
    if p.stat().st_size > 200_000:
        return f"File too large to read: {resolved} ({p.stat().st_size} bytes)"
    return p.read_text(errors="replace")


def write_file(path: str, content: str) -> str:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return f"Written: {path} ({len(content)} chars)"


@produces("paths")
def find_files(path: str = ".", pattern: str = "*.py") -> str:
    p = Path(path).resolve()
    # Files only, as list_files: every item is a path a consumer such as
    # read_file can open. A matched directory made read_file fail with
    # "Is a directory" and halted an execute-mode release check.
    files = sorted(
        {f for g in _globs(pattern) for f in p.rglob(g) if f.is_file() and not _excluded(f)}
    )
    return "\n".join(_usable(path, f, p) for f in files[:200])


def run_task_tool(task_name: str, dry_run: bool = False) -> str:
    """Run a named task from the tasks/ directory in the current working directory."""
    from mq_agent.core.task_runner import find_task_files, load_task, run_task

    _STATUS_ICON = {"ok": "✓", "error": "✗", "dry-run": "~", "unknown-tool": "?"}

    task_files = find_task_files(Path.cwd() / "tasks")
    for tf in task_files:
        candidate = load_task(tf)
        if tf.stem == task_name or candidate.name == task_name:
            results = run_task(candidate, dry_run=dry_run)
            lines = [f"Task: {candidate.name}"]
            for r in results:
                icon = _STATUS_ICON.get(r.status, "?")
                snippet = r.output.replace("\n", " ")[:120]
                lines.append(f"  {icon} {r.step} ({r.tool}): {snippet}")
            all_ok = all(r.status in ("ok", "dry-run") for r in results)
            lines.append("  All steps passed" if all_ok else "  Some steps failed")
            return "\n".join(lines)

    return f"Task not found: {task_name}"


def _git(cmd: list[str], cwd: Path) -> str:
    result = subprocess.run(["git"] + cmd, cwd=cwd, capture_output=True, text=True)
    return result.stdout.strip()
