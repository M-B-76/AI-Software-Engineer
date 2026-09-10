from pathlib import Path

import pytest

from ai_software_engineer.orchestration.orchestrator import (
    InferenceRequiredError,
    PreInferenceOrchestrator,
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


def test_inference_stops_at_explicit_model_boundary(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text("def run():\n    pass\n", encoding="utf-8")
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    prepared = PreInferenceOrchestrator().prepare(
        UserRequest("Find run"),
        snapshot,
    )

    with pytest.raises(InferenceRequiredError, match="Azure/LLM"):
        PreInferenceOrchestrator().infer(prepared)


def test_verifier_rejects_missing_evidence() -> None:
    result = EvidenceVerifier().verify(())

    assert result.passes is False
    assert result.reasons == ("No tool results were produced",)
