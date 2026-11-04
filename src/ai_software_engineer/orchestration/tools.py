import re
from dataclasses import dataclass
from pathlib import Path

from ai_software_engineer.repositories.index import SymbolLocation
from ai_software_engineer.repositories.snapshot import RepositorySnapshot
from ai_software_engineer.retrieval.chunks import SourceChunk, SourceChunker
from ai_software_engineer.retrieval.embeddings import LocalHashEmbeddingProvider
from ai_software_engineer.retrieval.hybrid import Evidence, HybridRetriever
from ai_software_engineer.retrieval.vector_store import InMemoryVectorStore

from .planner import ToolKind


@dataclass(frozen=True)
class ToolResult:
    tool: ToolKind
    evidence: tuple[Evidence, ...]


def _query_terms(query: str) -> tuple[str, ...]:
    return tuple(set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_.]*", query.lower())))


def _raw_query_terms(query: str) -> tuple[str, ...]:
    """Case-preserving terms, since symbol names are matched by exact identifier case."""
    return tuple(set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_.]*", query)))


_FILE_PATH_PATTERN = re.compile(r"[\w][\w\-./]*\.[a-zA-Z0-9]{1,8}\b")


class RetrievalToolExecutor:
    def __init__(self, snapshot: RepositorySnapshot) -> None:
        chunks = SourceChunker().chunk(snapshot)
        self._snapshot = snapshot
        self._retriever = HybridRetriever(
            snapshot,
            chunks,
            InMemoryVectorStore(LocalHashEmbeddingProvider()),
        )
        self._chunks_by_symbol: dict[tuple[Path, str], SourceChunk] = {
            (chunk.metadata.path, chunk.metadata.symbol): chunk
            for chunk in chunks
            if chunk.metadata.symbol is not None
        }
        self._chunks_by_path: dict[Path, list[SourceChunk]] = {}
        for chunk in chunks:
            self._chunks_by_path.setdefault(chunk.metadata.path, []).append(chunk)
        for path_chunks in self._chunks_by_path.values():
            path_chunks.sort(key=lambda chunk: chunk.metadata.start_line)

    def execute(self, tool: ToolKind, query: str, limit: int = 10) -> ToolResult:
        if tool is ToolKind.REPOSITORY_SEARCH:
            return ToolResult(tool=tool, evidence=self._retriever.retrieve(query, limit))
        if tool is ToolKind.SYMBOL_LOOKUP:
            return ToolResult(tool=tool, evidence=self._lookup_symbols(query, limit))
        if tool is ToolKind.KNOWLEDGE_GRAPH_QUERY:
            return ToolResult(tool=tool, evidence=self._lookup_dependencies(query, limit))
        if tool is ToolKind.FILE_INSPECTION:
            return ToolResult(tool=tool, evidence=self._inspect_file(query, limit))
        raise ValueError(f"Unsupported tool: {tool}")

    def _lookup_symbols(self, query: str, limit: int) -> tuple[Evidence, ...]:
        evidence: list[Evidence] = []
        seen: set[str] = set()
        for term in _raw_query_terms(query):
            for location in self._snapshot.index.symbols.find(term):
                chunk = self._chunk_for_symbol(location)
                if chunk is None or chunk.id in seen:
                    continue
                seen.add(chunk.id)
                evidence.append(Evidence(chunk=chunk, score=1.0, sources=("symbol_lookup",)))
        return tuple(evidence[:limit])

    def _chunk_for_symbol(self, location: SymbolLocation) -> SourceChunk | None:
        return self._chunks_by_symbol.get((location.path, location.symbol.qualified_name))

    def _lookup_dependencies(self, query: str, limit: int) -> tuple[Evidence, ...]:
        terms = _query_terms(query)
        evidence: list[Evidence] = []
        seen: set[str] = set()
        for dependency in self._snapshot.index.dependencies.all():
            target = dependency.target.lower()
            if not any(term in target for term in terms):
                continue
            for chunk in self._chunks_by_path.get(dependency.source, []):
                if chunk.id in seen:
                    continue
                seen.add(chunk.id)
                evidence.append(
                    Evidence(chunk=chunk, score=1.0, sources=("dependency_graph",))
                )
        return tuple(evidence[:limit])

    def _inspect_file(self, query: str, limit: int) -> tuple[Evidence, ...]:
        evidence: list[Evidence] = []
        seen: set[str] = set()
        for match in _FILE_PATH_PATTERN.finditer(query):
            candidate = match.group().strip("./")
            for path, path_chunks in self._chunks_by_path.items():
                if path.as_posix() != candidate and path.name != candidate:
                    continue
                for chunk in path_chunks:
                    if chunk.id in seen:
                        continue
                    seen.add(chunk.id)
                    evidence.append(Evidence(chunk=chunk, score=1.0, sources=("file_inspection",)))
        return tuple(evidence[:limit])
