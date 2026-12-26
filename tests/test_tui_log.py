"""The TUI formats its own text and never reads values or command output as markup."""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest

from mq_agent.tui.app import MQAgentApp

SNAPSHOT = {
    "checked_at": "2026-01-01T00:00:00+00:00",
    "overall": "OK",
    "next_action": "none",
    "stack": {},
    "brain": {},
    "ollama": {},
}
OUTPUT = [
    "[tool.ruff] line-length",
    "[bold]kept[/bold] list[int]",
    "unbalanced [/red] tag",
    "\x1b[32mgreen\x1b[0m done",
]


def log_lines(app: MQAgentApp) -> list[str]:
    log = app.query_one("#log")
    return [getattr(line, "text", line).rstrip() for line in log.lines]  # type: ignore[attr-defined]


@pytest.fixture
def snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    # import_module, because the package exports a function with the module's name.
    module = importlib.import_module("mq_agent.tools.operator_dashboard")
    monkeypatch.setattr(module, "operator_dashboard", lambda: json.dumps(SNAPSHOT))


@pytest.mark.asyncio
async def test_startup_lines_show_no_markup_tags(snapshot: None) -> None:
    app = MQAgentApp()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        lines = log_lines(app)
        assert "mq-agent ready." in lines
        assert "dashboard refreshed: 2026-01-01T00:00:00+00:00" in lines
        assert "Select a command from the sidebar and press Enter." in lines


@pytest.mark.asyncio
@pytest.mark.parametrize("code, status", [(0, "✓ exit 0"), (3, "exit 3")])
async def test_command_output_is_not_read_as_markup(
    snapshot: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, code: int, status: str
) -> None:
    (tmp_path / "out.txt").write_text("\n".join(OUTPUT) + "\n", encoding="utf-8")
    fake = tmp_path / "mq-agent"
    fake.write_text(f'#!/bin/sh\n/bin/cat "{tmp_path}/out.txt"\nexit {code}\n', encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))

    app = MQAgentApp()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.selected_command = "doctor"
        await app.action_run_selected()
        for task in list(app._command_tasks):
            await task
        await pilot.pause()
        lines = log_lines(app)
        start = lines.index("▶ mq-agent doctor")
        assert lines[start + 1 :] == [*OUTPUT[:3], "green done", status]


@pytest.mark.asyncio
async def test_error_text_with_brackets_is_kept(
    snapshot: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("bad [/value] in list[int]")

    monkeypatch.setattr("mq_agent.tui.app.asyncio.create_subprocess_exec", broken)
    app = MQAgentApp()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await app.action_run_selected()
        for task in list(app._command_tasks):
            await task
        await pilot.pause()
        assert "Error: bad [/value] in list[int]" in log_lines(app)


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["fix list[int] in [tool.ruff]", "[red]stop[/red]", "bad [/value] tag"])
async def test_panel_values_are_not_read_as_markup(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    data = {
        **SNAPSHOT,
        "next_action": value,
        "stack": {"gate": value},
        "brain": {"path": value},
        "ollama": {"model": value},
    }
    module = importlib.import_module("mq_agent.tools.operator_dashboard")
    monkeypatch.setattr(module, "operator_dashboard", lambda: json.dumps(data))
    app = MQAgentApp()
    async with app.run_test(size=(200, 50)) as pilot:
        await pilot.pause()
        for name in ("stack", "brain", "ollama", "next"):
            panel = app.query_one(f"#panel-{name}")
            shown = "\n".join(panel.render_line(y).text for y in range(panel.size.height))
            assert value in shown
            assert name.capitalize() in shown
            assert "[b]" not in shown
