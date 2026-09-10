from dataclasses import dataclass

from ai_software_engineer.repositories.snapshot import RepositorySnapshot

from .planner import DeterministicPlanner, ExecutionPlan, UserRequest
from .tools import RetrievalToolExecutor, ToolResult
from .verification import EvidenceVerifier, VerificationResult


class InferenceRequiredError(RuntimeError):
    """Raised when orchestration has reached the model-inference boundary."""


@dataclass(frozen=True)
class PreparedInference:
    plan: ExecutionPlan
    tool_results: tuple[ToolResult, ...]
    verification: VerificationResult


class PreInferenceOrchestrator:
    def __init__(
        self,
        planner: DeterministicPlanner | None = None,
        verifier: EvidenceVerifier | None = None,
    ) -> None:
        self._planner = planner or DeterministicPlanner()
        self._verifier = verifier or EvidenceVerifier()

    def prepare(
        self, request: UserRequest, snapshot: RepositorySnapshot
    ) -> PreparedInference:
        plan = self._planner.plan(request)
        executor = RetrievalToolExecutor(snapshot)
        results = tuple(
            executor.execute(step.tool, request.text)
            for step in plan.steps
            if step.tool.value == "repository_search"
        )
        verification = self._verifier.verify(results)
        return PreparedInference(plan, results, verification)

    def infer(self, prepared: PreparedInference) -> None:
        raise InferenceRequiredError(
            "Inference provider is not configured; Azure/LLM integration is required"
        )
