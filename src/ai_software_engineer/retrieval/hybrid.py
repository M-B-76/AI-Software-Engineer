import re
from dataclasses import dataclass

from ai_software_engineer.repositories.snapshot import RepositorySnapshot

from .chunks import SourceChunk
from .vector_store import InMemoryVectorStore


@dataclass(frozen=True)
class Evidence:
    chunk: SourceChunk
    score: float
    sources: tuple[str, ...]


class HybridRetriever:
    """Combines semantic, exact, symbol, and dependency retrieval signals."""

    def __init__(
        self,
        snapshot: RepositorySnapshot,
        chunks: tuple[SourceChunk, ...],
        vector_store: InMemoryVectorStore,
    ) -> None:
        self._snapshot = snapshot
        self._chunks = chunks
        self._by_id = {chunk.id: chunk for chunk in chunks}
        self._vector_store = vector_store
        self._vector_store.upsert(chunks)

    def retrieve(self, query: str, limit: int = 10) -> tuple[Evidence, ...]:
        if not query.strip():
            raise ValueError("Query must not be empty")
        if limit < 1:
            raise ValueError("Retrieval limit must be positive")

        candidates: dict[str, tuple[float, set[str]]] = {}
        for result in self._vector_store.search(
            query, limit=max(limit * 3, 10), repository_id=self._snapshot.repository_id
        ):
            self._add(candidates, result.chunk, max(0.0, result.score), "semantic")

        terms = set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_.]*", query.lower()))
        for chunk in self._chunks:
            content = chunk.content.lower()
            exact_matches = sum(term in content for term in terms)
            if exact_matches:
                self._add(
                    candidates,
                    chunk,
                    0.25 * exact_matches,
                    "exact",
                )
            if chunk.metadata.symbol:
                symbol_parts = set(chunk.metadata.symbol.lower().split("."))
                matched_parts = symbol_parts & terms
                if matched_parts:
                    self._add(
                        candidates,
                        chunk,
                        0.75 * len(matched_parts),
                        "symbol",
                    )

        for dependency in self._snapshot.index.dependencies.all():
            if any(term in dependency.target.lower() for term in terms):
                for chunk in self._chunks:
                    if chunk.metadata.path == dependency.source:
                        self._add(candidates, chunk, 0.5, "dependency")

        ranked = sorted(
            (
                Evidence(chunk=self._by_id[chunk_id], score=score, sources=tuple(sources))
                for chunk_id, (score, sources) in candidates.items()
            ),
            key=lambda evidence: evidence.score,
            reverse=True,
        )
        return tuple(ranked[:limit])

    @staticmethod
    def _add(
        candidates: dict[str, tuple[float, set[str]]],
        chunk: SourceChunk,
        score: float,
        source: str,
    ) -> None:
        current_score, sources = candidates.get(chunk.id, (0.0, set()))
        sources.add(source)
        candidates[chunk.id] = (current_score + score, sources)
