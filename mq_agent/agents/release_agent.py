from pathlib import Path

from openai import OpenAI

from ..core.executor import Executor
from ..core.planner import Planner
from ..core.safety import SafetyGate
from ..core.state import AgentState, PlanStep, SafetyMode, StepStatus
from ..core.verification import Verifier
from ..tools import TOOL_REGISTRY

#: Seconds a release-check command may run. The mq-agent suite takes 3–7
#: minutes locally; this leaves headroom without letting a hung command stall
#: the check indefinitely.
RELEASE_COMMAND_TIMEOUT = 900

DEFAULT_RELEASE_STEPS = [
    "Run test suite",
    "Validate pyproject.toml / packaging configuration",
    "Verify CHANGELOG.md exists and is updated",
    "Check README.md badges and links",
    "Confirm git working tree is clean",
    "Run publish checklist",
    "Generate release notes summary",
]


class ReleaseAgent:
    """Plans and validates a release. Safe by default — requires --approve for writes."""

    def __init__(self, client: OpenAI):
        self.client = client
        self.planner = Planner(client)
        self.verifier = Verifier(client)

    def create_plan(self, path: str = ".") -> list[str]:
        """Return the static release plan steps."""
        return list(DEFAULT_RELEASE_STEPS)

    @staticmethod
    def has_gate(path: str) -> bool:
        """The repo has its own release gate, so no model plans or judges it."""
        return (Path(path) / "release-check.sh").exists()

    def run_check(
        self, path: str = ".", dry_run: bool = True, approve: bool = False
    ) -> dict:
        mode = SafetyMode.EXECUTE if approve else SafetyMode.SUGGEST

        if self.has_gate(path):
            return self._run_repo_gate(Path(path), mode, dry_run=dry_run)

        state = AgentState(
            goal="Validate that the repository is ready for a release. "
                 "Check tests, packaging, changelog, README, and git cleanliness.",
            safety_mode=mode,
            dry_run=dry_run,
            working_dir=path,
        )

        tools_allowed = [
            "git_status", "git_log", "git_diff",
            "repo_summary", "read_file", "list_files", "find_files",
            "run_command",
        ]

        state.plan = self.planner.create_plan(state, tools_allowed)
        # A release check runs the test suite, which takes minutes; under
        # run_command's 120 s default it could only time out. The floor is
        # applied here rather than asked of the planner, which did not pass a
        # timeout, and not to the global default other agents rely on.
        for step in state.plan:
            if step.tool == "run_command":
                planned = step.args.get("timeout")
                if not isinstance(planned, int) or planned < RELEASE_COMMAND_TIMEOUT:
                    step.args = {**step.args, "timeout": RELEASE_COMMAND_TIMEOUT}

        safety = SafetyGate(mode)
        # Each step is a separate check; one failure must not leave the rest
        # unrun. Every step still passes the safety gate on its own.
        executor = Executor(
            safety, TOOL_REGISTRY, dry_run=dry_run, continue_on_failure=True,
        )
        executor.run_plan(state)

        verification = self.verifier.verify_plan(state.plan)

        # The verifier counts a skipped step as passed and cannot see a dry run,
        # so its verdict alone said "ready" for a plan nothing executed. A
        # release is checked once a step actually ran, and ready only when every
        # step ran and passed: a skipped check is not a passed one.
        ran = [s.status in (StepStatus.SUCCESS, StepStatus.FAILED) for s in state.plan]
        checked = not dry_run and any(ran)
        complete = checked and all(ran)

        return {
            "mode": mode.value,
            "dry_run": dry_run,
            "plan": [s.description for s in state.plan],
            "steps": [
                {
                    "description": s.description,
                    "status": s.status.value,
                    "result": s.result,
                    "error": s.error,
                }
                for s in state.plan
            ],
            "verification": verification,
            "checked": checked,
            "ready": complete and verification["all_passed"],
        }

    def _run_repo_gate(
        self, path: Path, mode: SafetyMode, *, dry_run: bool
    ) -> dict:
        """The repository's own release gate, in place of a planned check.

        A planned check let the model choose the commands: flake8 in a repo
        linted by ruff, search patterns matching nothing, pytest outside the
        project environment. `release-check.sh` is the repo's canonical
        read-only releasability check (`repo_release_check.v1`, already run by
        `stack release --preflight`), so its status is the verdict and no model
        plans or judges it. Only --no-dry-run is needed: --approve allows
        writes, and the gate writes nothing — all seven MQ gates left their
        worktrees untouched when run.
        """
        from ..tools.stack_release import _run_release_check

        step = PlanStep(
            index=0,
            description="Run the repository's release gate (./release-check.sh --dry-run --json)",
            tool="release-check.sh",
        )
        if dry_run:
            step.status = StepStatus.SKIPPED
            step.result = "Not run: the gate runs only with --no-dry-run"
            ok = False
        else:
            ok, blockers = _run_release_check(path.resolve())
            step.status = StepStatus.SUCCESS if ok else StepStatus.FAILED
            step.result = "READY" if ok else "\n".join(blockers)
            step.error = None if ok else "\n".join(blockers)

        checked = step.status in (StepStatus.SUCCESS, StepStatus.FAILED)
        passed = checked and ok
        note = step.error or step.result or ""
        results = [{"step": step.description, "passed": passed, "note": note}]
        return {
            "mode": mode.value,
            "dry_run": dry_run,
            "gate": "release-check.sh",
            "plan": [step.description],
            "steps": [
                {
                    "description": step.description,
                    "status": step.status.value,
                    "result": step.result,
                    "error": step.error,
                }
            ],
            "verification": {
                "results": results,
                "all_passed": passed,
                "failures": [r for r in results if not r["passed"]],
            },
            "checked": checked,
            "ready": passed,
        }
