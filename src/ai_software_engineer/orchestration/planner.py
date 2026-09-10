from dataclasses import dataclass
from enum import StrEnum


class ToolKind(StrEnum):
    REPOSITORY_SEARCH = "repository_search"
    SYMBOL_LOOKUP = "symbol_lookup"
    KNOWLEDGE_GRAPH_QUERY = "knowledge_graph_query"


@dataclass(frozen=True)
class UserRequest:
    text: str


@dataclass(frozen=True)
class PlanStep:
    tool: ToolKind
    purpose: str


@dataclass(frozen=True)
class ExecutionPlan:
    request: UserRequest
    steps: tuple[PlanStep, ...]


class DeterministicPlanner:
    def plan(self, request: UserRequest) -> ExecutionPlan:
        if not request.text.strip():
            raise ValueError("Request must not be empty")

        steps = [
            PlanStep(
                tool=ToolKind.REPOSITORY_SEARCH,
                purpose="Retrieve grounded repository evidence",
            )
        ]
        lowered = request.text.lower()
        if any(term in lowered for term in ("symbol", "class", "function", "method")):
            steps.append(
                PlanStep(
                    tool=ToolKind.SYMBOL_LOOKUP,
                    purpose="Resolve relevant repository symbols",
                )
            )
        if any(
            term in lowered
            for term in ("dependency", "architecture", "impact", "relationship")
        ):
            steps.append(
                PlanStep(
                    tool=ToolKind.KNOWLEDGE_GRAPH_QUERY,
                    purpose="Collect structural repository relationships",
                )
            )
        return ExecutionPlan(request=request, steps=tuple(steps))
