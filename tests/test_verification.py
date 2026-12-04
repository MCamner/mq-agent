"""Verification bounds text without inventing runtime truncation."""
from __future__ import annotations

import json
from types import SimpleNamespace

from mq_agent.core.executor import Executor
from mq_agent.core.safety import SafetyGate, SafetyMode
from mq_agent.core.state import AgentState, PlanStep, StepStatus
from mq_agent.core.tool_contract import produces
from mq_agent.core.verification import Verifier


class _CapturingClient:
    def __init__(self, response: dict | None = None):
        self.response = response or {"success": True, "reason": "complete"}
        self.sent: dict = {}
        self.chat = self

    @property
    def completions(self):
        return self

    def create(self, **kwargs):
        self.sent = kwargs
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=json.dumps(self.response))
                )
            ]
        )


@produces("paths")
def _nineteen() -> str:
    return "\n".join(f"file-{index}.py" for index in range(19))


def _long_reader(path: str) -> str:
    return f"{path}:" + ("x" * 300)


def test_complete_fan_out_with_bounded_excerpt_is_not_runtime_truncation() -> None:
    source = PlanStep(index=0, description="find", tool="find")
    read = PlanStep(
        index=1,
        description="read all",
        tool="read",
        for_each={"step": 0, "as": "path"},
    )
    state = AgentState(goal="audit", safety_mode=SafetyMode.DANGEROUS)
    state.plan = [source, read]
    executor = Executor(
        SafetyGate(SafetyMode.DANGEROUS),
        {"find": _nineteen, "read": _long_reader},
    )
    executor.run_plan(state)
    assert len(str(read.result)) > 4000

    client = _CapturingClient()
    verifier = Verifier.__new__(Verifier)
    verifier.client = client  # type: ignore[assignment]
    verifier._model = "test-model"
    verifier._system_prompt = "test"

    passed, _ = verifier.verify(read)

    payload = json.loads(client.sent["messages"][1]["content"])
    assert passed is True
    assert "result_excerpt_truncated" not in payload
    assert payload["result_excerpt_omitted_chars"] == len(str(read.result)) - 4000
    assert payload["fan_out"] == {
        "source_item_count": 19,
        "executed_call_count": 19,
        "complete": True,
    }


def test_incomplete_fan_out_fails_from_executor_metadata_without_model() -> None:
    client = _CapturingClient()
    verifier = Verifier.__new__(Verifier)
    verifier.client = client  # type: ignore[assignment]
    verifier._model = "test-model"
    verifier._system_prompt = "test"
    step = PlanStep(
        index=1,
        description="read capped collection",
        tool="read_file",
        status=StepStatus.SUCCESS,
        source_item_count=43,
        executed_call_count=25,
        fan_out_complete=False,
    )

    passed, reason = verifier.verify(step)

    assert passed is False
    assert "25 of 43" in reason
    assert client.sent == {}


def _bounded_payload(result: str) -> dict:
    client = _CapturingClient()
    verifier = Verifier.__new__(Verifier)
    verifier.client = client  # type: ignore[assignment]
    verifier._model = "test-model"
    verifier._system_prompt = "test"
    step = PlanStep(index=0, description="run tests", tool="run_command",
                    status=StepStatus.SUCCESS, result=result)
    verifier.verify(step)
    return json.loads(client.sent["messages"][1]["content"])


def test_a_long_result_keeps_its_end() -> None:
    # A pytest run puts its verdict on the last line. A head-only excerpt cut
    # "3057 passed" off, and qwen3.5:9b rejected 9 of 9 long results from live
    # release checks, every time citing result_excerpt_truncated: true.
    result = "collected 3057 items\n" + ("." * 20_000) + "\n3057 passed, 4 skipped in 172.19s"
    payload = _bounded_payload(result)

    excerpt = payload["result_excerpt"]
    assert excerpt.startswith("collected 3057 items")
    assert excerpt.endswith("3057 passed, 4 skipped in 172.19s")
    assert payload["result_length"] == len(result)
    assert payload["result_excerpt_omitted_chars"] == len(result) - 4000
    assert "truncat" not in json.dumps(payload).lower()


def test_a_short_result_is_sent_whole() -> None:
    payload = _bounded_payload("3 passed")

    assert payload["result_excerpt"] == "3 passed"
    assert payload["result_excerpt_omitted_chars"] == 0


def test_the_prompt_says_an_omitted_middle_is_not_a_failure() -> None:
    from mq_agent.core.verification import _FALLBACK_SYSTEM

    assert "result_excerpt_omitted_chars" in _FALLBACK_SYSTEM
    assert "truncat" not in _FALLBACK_SYSTEM.lower()
