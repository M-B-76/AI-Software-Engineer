from pathlib import Path

import pytest

from ai_software_engineer.orchestration.orchestrator import (
    ConversationTurn,
    InferenceRequiredError,
    PreInferenceOrchestrator,
    PreparedInference,
)
from ai_software_engineer.orchestration.planner import (
    DeterministicPlanner,
    ToolKind,
    UserRequest,
)
from ai_software_engineer.orchestration.tools import ToolResult
from ai_software_engineer.orchestration.verification import EvidenceVerifier
from ai_software_engineer.repositories.ingestion import FileKind
from ai_software_engineer.repositories.snapshot import RepositoryIngestion
from ai_software_engineer.retrieval.chunks import ChunkMetadata, SourceChunk
from ai_software_engineer.retrieval.hybrid import Evidence


def _fake_evidence(name: str, score: float, content_length: int = 20) -> Evidence:
    chunk = SourceChunk(
        id=name,
        content="x" * content_length,
        metadata=ChunkMetadata(
            repository_id="repo-1",
            path=Path(f"{name}.py"),
            language="python",
            kind=FileKind.SOURCE,
            symbol=name,
            start_line=1,
            end_line=1,
        ),
    )
    return Evidence(chunk=chunk, score=score, sources=("semantic",))


def test_planner_selects_retrieval_tools_from_request() -> None:
    plan = DeterministicPlanner().plan(
        UserRequest("Analyze the dependency impact of this class")
    )

    assert [step.tool for step in plan.steps] == [
        ToolKind.REPOSITORY_SEARCH,
        ToolKind.SYMBOL_LOOKUP,
        ToolKind.KNOWLEDGE_GRAPH_QUERY,
    ]


def test_planner_adds_file_inspection_for_a_named_file() -> None:
    plan = DeterministicPlanner().plan(UserRequest("What does service.py do?"))

    assert ToolKind.FILE_INSPECTION in [step.tool for step in plan.steps]


def test_orchestrator_prepares_verified_inference_input(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    prepared = PreInferenceOrchestrator().prepare(
        UserRequest("Find the Service run method"),
        snapshot,
    )

    assert prepared.verification.passes is True
    assert prepared.tool_results[0].evidence


def test_orchestrator_executes_every_planned_tool(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "from pathlib import Path\n\n\nclass Service:\n    def run(self):\n        return Path('.')\n",
        encoding="utf-8",
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    prepared = PreInferenceOrchestrator().prepare(
        UserRequest("Analyze the dependency impact of the Service class on pathlib"),
        snapshot,
    )

    assert [result.tool for result in prepared.tool_results] == [
        ToolKind.REPOSITORY_SEARCH,
        ToolKind.SYMBOL_LOOKUP,
        ToolKind.KNOWLEDGE_GRAPH_QUERY,
    ]
    assert any(result.tool is ToolKind.SYMBOL_LOOKUP and result.evidence for result in prepared.tool_results)
    assert any(
        result.tool is ToolKind.KNOWLEDGE_GRAPH_QUERY and result.evidence
        for result in prepared.tool_results
    )


def test_inference_stops_at_explicit_model_boundary(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text("def run():\n    pass\n", encoding="utf-8")
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    prepared = PreInferenceOrchestrator().prepare(
        UserRequest("Find run"),
        snapshot,
    )

    with pytest.raises(InferenceRequiredError, match="inference provider is configured"):
        PreInferenceOrchestrator().infer(prepared)


def test_verifier_rejects_missing_evidence() -> None:
    result = EvidenceVerifier().verify(())

    assert result.passes is False
    assert result.reasons == ("No tool results were produced",)


def test_infer_returns_insufficient_evidence_answer_without_calling_provider() -> None:
    class FailingProvider:
        def generate(self, system_prompt: str, user_prompt: str) -> str:
            raise AssertionError("Provider must not be called without grounded evidence")

    orchestrator = PreInferenceOrchestrator(inference_provider=FailingProvider())
    prepared = PreparedInference(
        plan=DeterministicPlanner().plan(UserRequest("anything")),
        tool_results=(),
        verification=EvidenceVerifier().verify(()),
    )

    answer = orchestrator.infer(prepared)

    assert answer.citations == ()
    assert "enough grounded evidence" in answer.text


def test_infer_generates_grounded_answer_with_citations(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    class StubProvider:
        def __init__(self) -> None:
            self.prompts: list[tuple[str, str]] = []

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.prompts.append((system_prompt, user_prompt))
            return "The Service.run method returns True [1]."

    provider = StubProvider()
    orchestrator = PreInferenceOrchestrator(inference_provider=provider)
    prepared = orchestrator.prepare(UserRequest("Find the Service run method"), snapshot)

    answer = orchestrator.infer(prepared)

    assert answer.text == "The Service.run method returns True [1]."
    assert answer.citations
    assert provider.prompts
    assert "Find the Service run method" in provider.prompts[0][1]


def test_infer_caps_evidence_per_tool_and_overall() -> None:
    # A single tool's own result set is capped and sorted by its own score.
    search_evidence = tuple(_fake_evidence(f"search{i}", score=i / 10) for i in range(10))
    # A different tool scores every match 1.0 (flat), as symbol/dependency lookups do.
    graph_evidence = tuple(_fake_evidence(f"graph{i}", score=1.0) for i in range(10))

    class StubProvider:
        def __init__(self) -> None:
            self.prompts: list[tuple[str, str]] = []

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.prompts.append((system_prompt, user_prompt))
            return "answer"

    provider = StubProvider()
    orchestrator = PreInferenceOrchestrator(inference_provider=provider)
    tool_results = (
        ToolResult(tool=ToolKind.REPOSITORY_SEARCH, evidence=search_evidence),
        ToolResult(tool=ToolKind.KNOWLEDGE_GRAPH_QUERY, evidence=graph_evidence),
    )
    prepared = PreparedInference(
        plan=DeterministicPlanner().plan(UserRequest("anything")),
        tool_results=tool_results,
        verification=EvidenceVerifier().verify(tool_results),
    )

    answer = orchestrator.infer(prepared)

    # Each tool contributes its own top items; the flat-scoring tool does not
    # crowd out the genuinely-ranked search results.
    citation_ids = {item.chunk.id for item in answer.citations}
    assert {"search9", "search8", "search7"} <= citation_ids
    assert any(name.startswith("graph") for name in citation_ids)
    assert len(answer.citations) <= 9


def test_infer_truncates_oversized_evidence_content() -> None:
    evidence = (_fake_evidence("huge", score=1.0, content_length=5000),)

    class StubProvider:
        def __init__(self) -> None:
            self.prompts: list[tuple[str, str]] = []

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.prompts.append((system_prompt, user_prompt))
            return "answer"

    provider = StubProvider()
    orchestrator = PreInferenceOrchestrator(inference_provider=provider)
    prepared = PreparedInference(
        plan=DeterministicPlanner().plan(UserRequest("anything")),
        tool_results=(ToolResult(tool=ToolKind.REPOSITORY_SEARCH, evidence=evidence),),
        verification=EvidenceVerifier().verify(
            (ToolResult(tool=ToolKind.REPOSITORY_SEARCH, evidence=evidence),)
        ),
    )

    orchestrator.infer(prepared)

    prompt = provider.prompts[0][1]
    assert "(truncated)" in prompt
    assert prompt.count("x") < 5000


def test_infer_includes_conversation_history_in_the_prompt(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    class StubProvider:
        def __init__(self) -> None:
            self.prompts: list[tuple[str, str]] = []

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.prompts.append((system_prompt, user_prompt))
            return "answer"

    provider = StubProvider()
    orchestrator = PreInferenceOrchestrator(inference_provider=provider)
    prepared = orchestrator.prepare(UserRequest("What does it return?"), snapshot)
    history = (
        ConversationTurn(role="user", content="What does the Service class do?"),
        ConversationTurn(role="assistant", content="It runs and returns a value."),
    )

    orchestrator.infer(prepared, history=history)

    prompt = provider.prompts[0][1]
    assert "Conversation so far:" in prompt
    assert "What does the Service class do?" in prompt
    assert "It runs and returns a value." in prompt
    assert prompt.index("Conversation so far:") < prompt.index("Question:")


def test_infer_caps_history_length() -> None:
    class StubProvider:
        def __init__(self) -> None:
            self.prompts: list[tuple[str, str]] = []

        def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.prompts.append((system_prompt, user_prompt))
            return "answer"

    evidence = (_fake_evidence("item", score=1.0),)
    provider = StubProvider()
    orchestrator = PreInferenceOrchestrator(inference_provider=provider)
    tool_results = (ToolResult(tool=ToolKind.REPOSITORY_SEARCH, evidence=evidence),)
    prepared = PreparedInference(
        plan=DeterministicPlanner().plan(UserRequest("anything")),
        tool_results=tool_results,
        verification=EvidenceVerifier().verify(tool_results),
    )
    history = tuple(
        ConversationTurn(role="user", content=f"message {i}") for i in range(20)
    )

    orchestrator.infer(prepared, history=history)

    prompt = provider.prompts[0][1]
    assert "message 19" in prompt
    assert "message 0" not in prompt


def test_infer_flags_a_citation_outside_the_given_evidence_range() -> None:
    evidence = (_fake_evidence("item", score=1.0),)

    class FabricatingProvider:
        def generate(self, system_prompt: str, user_prompt: str) -> str:
            return "This claim is backed by evidence [1] and also [7]."

    orchestrator = PreInferenceOrchestrator(inference_provider=FabricatingProvider())
    tool_results = (ToolResult(tool=ToolKind.REPOSITORY_SEARCH, evidence=evidence),)
    prepared = PreparedInference(
        plan=DeterministicPlanner().plan(UserRequest("anything")),
        tool_results=tool_results,
        verification=EvidenceVerifier().verify(tool_results),
    )

    answer = orchestrator.infer(prepared)

    assert answer.citations_valid is False
    assert "wasn't actually provided" in answer.text


def test_infer_accepts_citations_within_the_given_evidence_range() -> None:
    evidence = (_fake_evidence("item", score=1.0),)

    class HonestProvider:
        def generate(self, system_prompt: str, user_prompt: str) -> str:
            return "This claim is backed by evidence [1]."

    orchestrator = PreInferenceOrchestrator(inference_provider=HonestProvider())
    tool_results = (ToolResult(tool=ToolKind.REPOSITORY_SEARCH, evidence=evidence),)
    prepared = PreparedInference(
        plan=DeterministicPlanner().plan(UserRequest("anything")),
        tool_results=tool_results,
        verification=EvidenceVerifier().verify(tool_results),
    )

    answer = orchestrator.infer(prepared)

    assert answer.citations_valid is True
    assert answer.text == "This claim is backed by evidence [1]."
