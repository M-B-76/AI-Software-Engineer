from dataclasses import dataclass

from ai_software_engineer.repositories.snapshot import RepositorySnapshot
from ai_software_engineer.retrieval.hybrid import Evidence

from .inference import InferenceProvider
from .planner import DeterministicPlanner, ExecutionPlan, UserRequest
from .tools import RetrievalToolExecutor, ToolResult
from .verification import EvidenceVerifier, VerificationResult


class InferenceRequiredError(RuntimeError):
    """Raised when orchestration reaches the model-inference boundary without a configured provider."""


@dataclass(frozen=True)
class PreparedInference:
    plan: ExecutionPlan
    tool_results: tuple[ToolResult, ...]
    verification: VerificationResult


@dataclass(frozen=True)
class InferenceAnswer:
    text: str
    citations: tuple[Evidence, ...]


_SYSTEM_PROMPT = (
    "You are a repository-aware software engineering assistant. "
    "Answer only using the provided repository evidence and cite it using its [n] marker. "
    "If the evidence does not support an answer, say so explicitly instead of guessing."
)

_INSUFFICIENT_EVIDENCE_ANSWER = InferenceAnswer(
    text="I don't have enough grounded evidence in this repository to answer that.",
    citations=(),
)


class PreInferenceOrchestrator:
    def __init__(
        self,
        planner: DeterministicPlanner | None = None,
        verifier: EvidenceVerifier | None = None,
        inference_provider: InferenceProvider | None = None,
    ) -> None:
        self._planner = planner or DeterministicPlanner()
        self._verifier = verifier or EvidenceVerifier()
        self._inference_provider = inference_provider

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

    def infer(self, prepared: PreparedInference) -> InferenceAnswer:
        if not prepared.verification.passes:
            return _INSUFFICIENT_EVIDENCE_ANSWER

        if self._inference_provider is None:
            raise InferenceRequiredError(
                "No inference provider is configured; pass one (e.g. OllamaInferenceProvider) to generate answers"
            )

        evidence = tuple(
            item for result in prepared.tool_results for item in result.evidence
        )
        answer_text = self._inference_provider.generate(
            _SYSTEM_PROMPT, _build_prompt(prepared.plan.request.text, evidence)
        )
        return InferenceAnswer(text=answer_text, citations=evidence)


def _build_prompt(question: str, evidence: tuple[Evidence, ...]) -> str:
    blocks = "\n\n".join(
        f"[{index}] {item.chunk.metadata.path.as_posix()} "
        f"(lines {item.chunk.metadata.start_line}-{item.chunk.metadata.end_line})\n{item.chunk.content}"
        for index, item in enumerate(evidence, start=1)
    )
    return f"Question: {question}\n\nRepository evidence:\n{blocks}"
