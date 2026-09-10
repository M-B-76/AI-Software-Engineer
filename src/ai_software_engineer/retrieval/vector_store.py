from dataclasses import dataclass
from typing import Protocol

from .chunks import ChunkMetadata, SourceChunk
from .embeddings import EmbeddingProvider


@dataclass(frozen=True)
class VectorRecord:
    chunk: SourceChunk
    vector: tuple[float, ...]


@dataclass(frozen=True)
class SearchResult:
    chunk: SourceChunk
    score: float


class VectorStore(Protocol):
    def upsert(self, chunks: tuple[SourceChunk, ...]) -> None:
        ...

    def search(
        self,
        query: str,
        limit: int = 10,
        repository_id: str | None = None,
    ) -> tuple[SearchResult, ...]:
        ...


class InMemoryVectorStore:
    def __init__(self, provider: EmbeddingProvider) -> None:
        self._provider = provider
        self._records: dict[str, VectorRecord] = {}

    def upsert(self, chunks: tuple[SourceChunk, ...]) -> None:
        for chunk in chunks:
            self._records[chunk.id] = VectorRecord(
                chunk=chunk,
                vector=self._provider.embed(chunk.content),
            )

    def search(
        self,
        query: str,
        limit: int = 10,
        repository_id: str | None = None,
    ) -> tuple[SearchResult, ...]:
        if limit < 1:
            raise ValueError("Search limit must be positive")
        query_vector = self._provider.embed(query)
        results = (
            SearchResult(
                chunk=record.chunk,
                score=_dot(query_vector, record.vector),
            )
            for record in self._records.values()
            if repository_id is None
            or record.chunk.metadata.repository_id == repository_id
        )
        return tuple(sorted(results, key=lambda result: result.score, reverse=True)[:limit])


def _dot(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    if len(left) != len(right):
        raise ValueError("Embedding dimensions do not match")
    return sum(left_value * right_value for left_value, right_value in zip(left, right))
