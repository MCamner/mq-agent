"""Tool-result normalization (Phase 4).

Raw tool output must not become workflow truth. ``normalize_result`` maps an
arbitrary tool result (or a timeout/exception) onto the bounded, sanitized
shape the workflow state records::

    {"ok": bool, "summary": str, "code": str, "data": dict}

``code`` is one of: PASS, FAIL, TIMEOUT, ERROR, DONE.
Only a bounded, secret-sanitized subset of the raw output is kept under ``data``.
"""
from __future__ import annotations

import re
from typing import Any

from .state import sanitize_result

_PASS_WORDS = {"pass", "passed", "ok", "success", "succeeded", "green"}
_FAIL_WORDS = {"fail", "failed", "error", "errored", "red"}
_MAX_SUMMARY_LEN = 280
_MAX_TEXT_LEN = 2000
#: mq-mcp tools embed their exit status as a leading "[exit N ...]" marker.
_EXIT_RE = re.compile(
    r"^(?:[\w-]+(?: [\w-]+)* )?\[exit\s+(-?\d+)(?:\s+\([^]\n]*\))?\]$"
)
# Legacy producer failures have no exit header. Match only their leading
# diagnostic, never arbitrary words inside returned source or test output.
_LEGACY_FAILURE_RE = re.compile(
    r"^(?:unknown repo:|repo path does not exist:|invalid path:|could not\b|"
    r"error:|[a-z_][\w ]* failed(?: \([^\n)]*\))?:|pytest timed out\b)", re.IGNORECASE,
)
#: The exit code mq-mcp tools use for a subprocess that hit its time limit.
_TIMEOUT_EXIT = "124"


#: Of the kept text, how much comes from the start; the rest is the end.
_HEAD_LEN = 500


def _bounded_text(text: str) -> str:
    """Keep the start and the end of long output.

    A failing check usually prints its error last, after thousands of passing
    lines, so a plain prefix would keep everything except the reason (#440).
    """
    if len(text) <= _MAX_TEXT_LEN:
        return text
    marker = f"\n… [{len(text)} chars, middle omitted] …\n"
    tail_len = _MAX_TEXT_LEN - _HEAD_LEN - len(marker)
    return text[:_HEAD_LEN] + marker + text[-tail_len:]


def _extract_mcp_text(raw: list) -> str:
    """Concatenate text from (possibly nested) MCP content blocks."""
    texts: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            text = node.get("text")
            if isinstance(text, str):
                texts.append(text)
            for key in ("content", "result"):
                if isinstance(node.get(key), (list, dict)):
                    walk(node[key])

    walk(raw)
    return "\n".join(texts).strip()


def _normalize_text(text: str) -> dict[str, Any]:
    """Derive ok/summary/code from free-text tool output."""
    if not text:
        return {"ok": True, "summary": "(no output)", "code": "DONE", "data": {}}
    first_line = text.splitlines()[0]
    match = _EXIT_RE.match(first_line)
    if match is not None and match.group(1) == _TIMEOUT_EXIT:
        return {
            "ok": False,
            "summary": first_line[:_MAX_SUMMARY_LEN],
            "code": "TIMEOUT",
            "data": {"text": _bounded_text(text)},
        }
    if match is not None:
        ok = match.group(1) == "0"
    else:
        ok = _LEGACY_FAILURE_RE.match(first_line) is None
    summary = first_line[:_MAX_SUMMARY_LEN]
    return {
        "ok": ok,
        "summary": summary,
        "code": "PASS" if ok else "FAIL",
        "data": {"text": _bounded_text(text)},
    }



def _has_explicit_failure(raw: Any) -> bool:
    """Preserve failure metadata across MCP content/wrapper envelopes."""
    if isinstance(raw, list):
        return any(_has_explicit_failure(item) for item in raw)
    if not isinstance(raw, dict):
        return False
    if raw.get("isError") is True or raw.get("ok") is False or raw.get("error"):
        return True
    if any(raw.get(key) not in (None, 0) for key in ("returncode", "exit_code")):
        return True
    if any(str(raw.get(key) or "").lower() in _FAIL_WORDS for key in ("status", "code")):
        return True
    return any(
        _has_explicit_failure(raw.get(key))
        for key in ("content", "structuredContent", "result")
    )


def _coerce_summary(raw: dict[str, Any], fallback: str) -> str:
    for key in ("summary", "message", "detail", "title"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:_MAX_SUMMARY_LEN]
    return fallback


def normalize_result(
    raw: Any,
    *,
    timed_out: bool = False,
    error: BaseException | None = None,
) -> dict[str, Any]:
    """Normalize a raw tool result (or failure) into the workflow result shape."""
    if timed_out:
        return {"ok": False, "summary": "step timed out", "code": "TIMEOUT", "data": {}}
    if error is not None:
        return {
            "ok": False,
            "summary": f"tool raised: {error}"[:_MAX_SUMMARY_LEN],
            "code": "ERROR",
            "data": {},
        }

    # mq-mcp's bridge returns a plain string on transport/HTTP errors.
    if isinstance(raw, str):
        return {
            "ok": False,
            "summary": raw[:_MAX_SUMMARY_LEN],
            "code": "ERROR",
            "data": {},
        }

    # mq-mcp tool results arrive as MCP content blocks (possibly nested lists).
    if isinstance(raw, list) or (
        isinstance(raw, dict) and isinstance(raw.get("content"), list)
    ):
        blocks = raw if isinstance(raw, list) else [raw]
        result = _normalize_text(_extract_mcp_text(blocks))
        if _has_explicit_failure(raw):
            result.update(ok=False, code="FAIL")
        return result

    if not isinstance(raw, dict):
        return {
            "ok": True,
            "summary": str(raw)[:_MAX_SUMMARY_LEN],
            "code": "DONE",
            "data": {},
        }

    data = sanitize_result(raw)

    ok: bool
    if _has_explicit_failure(raw):
        ok = False
    elif isinstance(raw.get("ok"), bool):
        ok = raw["ok"]
    elif raw.get("returncode") == 0 or raw.get("exit_code") == 0:
        ok = True
    elif raw.get("returncode") not in (None, 0) or raw.get("exit_code") not in (None, 0):
        ok = False
    else:
        status_word = str(raw.get("status") or raw.get("code") or "").lower()
        if status_word in _PASS_WORDS:
            ok = True
        elif status_word in _FAIL_WORDS:
            ok = False
        else:
            ok = True  # best-effort: a structured result without a failure signal

    code = "PASS" if ok else "FAIL"
    summary = _coerce_summary(raw, "passed" if ok else "failed")
    return {"ok": ok, "summary": summary, "code": code, "data": data}
