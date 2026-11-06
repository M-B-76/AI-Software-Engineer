import logging
import re
from dataclasses import dataclass

from ai_software_engineer.repositories.snapshot import RepositorySnapshot
from ai_software_engineer.retrieval.hybrid import Evidence

from .inference import InferenceProvider
from .planner import DeterministicPlanner, ExecutionPlan, UserRequest
from .tools import RetrievalToolExecutor, ToolResult
from .verification import EvidenceVerifier, VerificationResult

logger = logging.getLogger(__name__)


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
    # False when the model cited an [n] marker outside the range of evidence it
    # was actually given - a concrete, checkable signal of a fabricated claim,
    # as opposed to just trusting the system prompt's instruction not to.
    citations_valid: bool = True


@dataclass(frozen=True)
class ConversationTurn:
    role: str
    content: str


_SYSTEM_PROMPT = (
    "You are a repository-aware software engineering assistant. "
    "Use any prior conversation only to understand what the user is referring to. "
    "Answer only using the provided repository evidence and cite it using its [n] marker. "
    "If the evidence does not support an answer, say so explicitly instead of guessing."
)

_INSUFFICIENT_EVIDENCE_ANSWER = InferenceAnswer(
    text="I don't have enough grounded evidence in this repository to answer that.",
    citations=(),
)

# Bounds on what gets sent to the model, independent of repository size: without
# these, a large repository can produce dozens of large evidence chunks, making
# the prompt large enough to blow past reasonable inference latency/timeouts.
_MAX_EVIDENCE_PER_TOOL = 3
_MAX_EVIDENCE_ITEMS = 9
_MAX_CHUNK_CHARS = 1500
# How many prior turns to carry into the prompt, independent of how long the
# conversation has actually run - same rationale as the evidence caps above.
_MAX_HISTORY_TURNS = 6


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
            executor.execute(step.tool, request.text) for step in plan.steps
        )
        verification = self._verifier.verify(results)
        return PreparedInference(plan, results, verification)

    def infer(
        self,
        prepared: PreparedInference,
        history: tuple[ConversationTurn, ...] = (),
    ) -> InferenceAnswer:
        if not prepared.verification.passes:
            return _INSUFFICIENT_EVIDENCE_ANSWER

        if self._inference_provider is None:
            raise InferenceRequiredError(
                "No inference provider is configured; pass one (e.g. OllamaInferenceProvider) to generate answers"
            )

        evidence = _select_evidence(prepared.tool_results)
        answer_text = self._inference_provider.generate(
            _SYSTEM_PROMPT,
            _build_prompt(prepared.plan.request.text, evidence, history[-_MAX_HISTORY_TURNS:]),
        )

        if _has_fabricated_citation(answer_text, len(evidence)):
            logger.warning(
                "model cited evidence outside the range it was given",
                extra={"answer_preview": answer_text[:200]},
            )
            answer_text += (
                "\n\n(Note: this answer referenced evidence that wasn't actually "
                "provided to it - treat it with extra caution.)"
            )
            return InferenceAnswer(text=answer_text, citations=evidence, citations_valid=False)

        return InferenceAnswer(text=answer_text, citations=evidence)


_CITATION_PATTERN = re.compile(r"\[(\d+)\]")


def _has_fabricated_citation(answer_text: str, evidence_count: int) -> bool:
    cited = {int(match) for match in _CITATION_PATTERN.findall(answer_text)}
    return any(index < 1 or index > evidence_count for index in cited)


def _select_evidence(tool_results: tuple[ToolResult, ...]) -> tuple[Evidence, ...]:
    """Takes each tool's own best items rather than pooling and sorting by score.

    Tools score very differently (repository_search ranks 0-1 by relevance;
    symbol_lookup/knowledge_graph_query mark every match 1.0), so a global sort
    would let a tool with flat scoring crowd out genuinely-ranked search hits.
    """
    selected: list[Evidence] = []
    for result in tool_results:
        ranked = sorted(result.evidence, key=lambda item: item.score, reverse=True)
        selected.extend(ranked[:_MAX_EVIDENCE_PER_TOOL])
    return tuple(selected[:_MAX_EVIDENCE_ITEMS])


def _build_prompt(
    question: str, evidence: tuple[Evidence, ...], history: tuple[ConversationTurn, ...]
) -> str:
    blocks = "\n\n".join(
        f"[{index}] {item.chunk.metadata.path.as_posix()} "
        f"(lines {item.chunk.metadata.start_line}-{item.chunk.metadata.end_line})\n"
        f"{_truncate(item.chunk.content)}"
        for index, item in enumerate(evidence, start=1)
    )
    history_section = ""
    if history:
        transcript = "\n".join(f"{turn.role}: {turn.content}" for turn in history)
        history_section = f"Conversation so far:\n{transcript}\n\n"
    return f"{history_section}Question: {question}\n\nRepository evidence:\n{blocks}"


def _truncate(content: str) -> str:
    if len(content) <= _MAX_CHUNK_CHARS:
        return content
    return content[:_MAX_CHUNK_CHARS] + "\n... (truncated)"
