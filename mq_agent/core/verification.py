import json
import os
from pathlib import Path

from openai import OpenAI

from mq_agent.config import load_config
from mq_agent.tools.execution_outcome import model_call_started, record_model_tokens, usage_tokens

from .state import PlanStep, StepStatus

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "verifier.md"

_DEFAULT_MODEL = "gpt-4o-mini"
RESULT_EXCERPT_LIMIT = 4000

_FALLBACK_SYSTEM = """\
You are a verification agent. Determine whether a step completed successfully.
Be strict: errors, empty output where content was expected, and exceptions mean failure.
A long result is shown as its start and its end. result_excerpt_omitted_chars
counts the characters this verifier left out of the middle to bound its own
input; the step produced them. It is never a failure and never evidence that the
step ran incompletely: judge from what is shown. Runtime fan-out completeness
comes only from fan_out.complete.
Return JSON: {"success": true/false, "reason": "brief explanation", "issues": []}
"""


def _bounded_excerpt(text: str) -> tuple[str, int]:
    """The start and end of a long result, and how many characters lie between.

    Head-only excerpts cut off where results conclude: a pytest run states its
    verdict on the last line. The omitted count is a number, not a flag named
    "truncated", which qwen3.5:9b read as a failed step in 9 of 9 live cases.
    """
    if len(text) <= RESULT_EXCERPT_LIMIT:
        return text, 0
    half = RESULT_EXCERPT_LIMIT // 2
    omitted = len(text) - RESULT_EXCERPT_LIMIT
    return (
        f"{text[:half]}\n[... {omitted} characters not shown ...]\n{text[-half:]}",
        omitted,
    )


class Verifier:
    """Uses the selected provider to verify whether each step's output indicates success."""

    def __init__(self, client: OpenAI):
        self.client = client
        config = load_config()
        default_model = _DEFAULT_MODEL if config.effective_provider() == "openai" else config.effective_model()
        self._model = os.environ.get("MQ_AGENT_VERIFIER_MODEL", default_model)
        self._system_prompt = (
            PROMPT_PATH.read_text() if PROMPT_PATH.exists() else _FALLBACK_SYSTEM
        )

    def verify(self, step: PlanStep) -> tuple[bool, str]:
        if step.status == StepStatus.FAILED:
            return False, step.error or "Step failed with no error message"

        if step.status == StepStatus.SKIPPED:
            return True, step.result or "Step skipped"

        if step.status == StepStatus.PENDING:
            return False, "Step never ran"

        if step.fan_out_complete is False:
            return False, (
                "Incomplete fan-out: executed "
                f"{step.executed_call_count} of {step.source_item_count} source items"
            )

        result_text = str(step.result)
        excerpt, omitted = _bounded_excerpt(result_text)
        fan_out = None
        if step.fan_out_complete is not None:
            fan_out = {
                "source_item_count": step.source_item_count,
                "executed_call_count": step.executed_call_count,
                "complete": step.fan_out_complete,
            }

        model_call_started()
        response = self.client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": self._system_prompt},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "step": step.description,
                            "tool": step.tool,
                            "result_excerpt": excerpt,
                            "result_excerpt_omitted_chars": omitted,
                            "result_length": len(result_text),
                            "fan_out": fan_out,
                        }
                    ),
                },
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        record_model_tokens(*usage_tokens(response))

        data = json.loads(response.choices[0].message.content or "{}")
        success = bool(data.get("success", True))
        reason = data.get("reason", "")

        step.verified = success
        step.verification_note = reason
        return success, reason

    def verify_plan(self, steps: list[PlanStep]) -> dict:
        results = []
        for step in steps:
            ok, note = self.verify(step)
            results.append({"step": step.description, "passed": ok, "note": note})

        return {
            "results": results,
            "all_passed": all(r["passed"] for r in results),
            "failures": [r for r in results if not r["passed"]],
        }
