from dataclasses import dataclass

from ai_software_engineer.repositories.snapshot import RepositorySnapshot
from ai_software_engineer.retrieval.chunks import SourceChunker
from ai_software_engineer.retrieval.embeddings import LocalHashEmbeddingProvider
from ai_software_engineer.retrieval.hybrid import Evidence, HybridRetriever
from ai_software_engineer.retrieval.vector_store import InMemoryVectorStore

from .planner import ToolKind


@dataclass(frozen=True)
class ToolResult:
    tool: ToolKind
    evidence: tuple[Evidence, ...]


class RetrievalToolExecutor:
    def __init__(self, snapshot: RepositorySnapshot) -> None:
        chunks = SourceChunker().chunk(snapshot)
        self._snapshot = snapshot
        self._retriever = HybridRetriever(
            snapshot,
            chunks,
            InMemoryVectorStore(LocalHashEmbeddingProvider()),
        )

    def execute(self, tool: ToolKind, query: str, limit: int = 10) -> ToolResult:
        if tool is not ToolKind.REPOSITORY_SEARCH:
            raise ValueError(f"Tool is not available before inference: {tool}")
        return ToolResult(
            tool=tool,
            evidence=self._retriever.retrieve(query, limit),
        )
