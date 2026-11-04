from pathlib import Path

import pytest

from ai_software_engineer.orchestration.orchestrator import (
    InferenceRequiredError,
    PreInferenceOrchestrator,
    PreparedInference,
)
from ai_software_engineer.orchestration.planner import (
    DeterministicPlanner,
    ToolKind,
    UserRequest,
)
from ai_software_engineer.orchestration.verification import EvidenceVerifier
from ai_software_engineer.repositories.snapshot import RepositoryIngestion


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
