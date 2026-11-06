import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ai_software_engineer.repositories.snapshot import RepositorySnapshot

from .chunks import SourceChunk
from .vector_store import InMemoryVectorStore

# Common English words carry no retrieval signal but still count toward the
# exact/symbol score denominator, so a long chunk that only matches these by
# chance (more words = more surface area) can outscore a short, precisely
# relevant one that only matches the query's actual meaningful terms.
_STOPWORDS = frozenset(
    {
        "a", "an", "the", "this", "that", "these", "those", "it", "its",
        "is", "are", "was", "were", "be", "been", "being",
        "how", "what", "when", "where", "why", "who", "which",
        "do", "does", "did", "doing", "done",
        "in", "on", "at", "by", "for", "of", "to", "with", "from", "as", "into",
        "and", "or", "but", "if", "then", "than", "so",
        "i", "you", "he", "she", "we", "they", "them", "their",
        "can", "could", "would", "should", "will", "shall", "may", "might",
        "has", "have", "had", "not", "no",
    }
)


@dataclass(frozen=True)
class Evidence:
    chunk: SourceChunk
    score: float
    sources: tuple[str, ...]
    # Per-signal raw score before weighting, e.g. {"semantic": 0.82, "exact": 0.5}
    # - diagnostic detail explaining why this result was ranked where it was.
    component_scores: dict[str, float] = field(default_factory=dict)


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
        # Precomputed once per snapshot (this retriever is cached across
        # queries) instead of re-tokenizing every chunk's content on every
        # single query - on a large repository (tens of thousands of
        # chunks), that re-tokenization was the dominant cost of a query,
        # including a "cached" one: ~10s for django/django's ~45k symbols.
        self._chunk_terms: dict[str, frozenset[str]] = {
            chunk.id: frozenset(re.findall(r"[a-zA-Z_][a-zA-Z0-9_.]*", chunk.content.lower()))
            for chunk in chunks
        }

    def retrieve(
        self,
        query: str,
        limit: int = 10,
        path_prefix: str | None = None,
        language: str | None = None,
        symbols_only: bool = False,
    ) -> tuple[Evidence, ...]:
        if not query.strip():
            raise ValueError("Query must not be empty")
        if limit < 1:
            raise ValueError("Retrieval limit must be positive")

        def matches_filters(chunk: SourceChunk) -> bool:
            if path_prefix and not chunk.metadata.path.as_posix().startswith(path_prefix):
                return False
            if language and chunk.metadata.language != language:
                return False
            if symbols_only and chunk.metadata.symbol is None:
                return False
            return True

        scoped_chunks = tuple(chunk for chunk in self._chunks if matches_filters(chunk))
        scoped_ids = {chunk.id for chunk in scoped_chunks}

        candidates: dict[str, dict[str, float | set[str]]] = {}
        for result in self._vector_store.search(
            query, limit=max(limit * 3, 10), repository_id=self._snapshot.repository_id
        ):
            if result.chunk.id not in scoped_ids:
                continue
            self._add(candidates, result.chunk, max(0.0, min(result.score, 1.0)), "semantic")

        raw_terms = set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_.]*", query.lower()))
        terms = raw_terms - _STOPWORDS or raw_terms
        chunks_by_path: dict[Path, list[SourceChunk]] = defaultdict(list)
        for chunk in scoped_chunks:
            chunks_by_path[chunk.metadata.path].append(chunk)
            content_terms = self._chunk_terms[chunk.id]
            exact_matches = len(terms & content_terms)
            if exact_matches:
                self._add(
                    candidates,
                    chunk,
                    exact_matches / len(terms),
                    "exact",
                )
            if chunk.metadata.symbol:
                symbol_parts = set(chunk.metadata.symbol.lower().split("."))
                matched_parts = symbol_parts & terms
                if matched_parts:
                    self._add(
                        candidates,
                        chunk,
                        len(matched_parts) / len(terms),
                        "symbol",
                    )

        # Substring containment (unlike the exact-match set intersection above) means
        # even a short, stopword-filtered term can spuriously match inside an
        # unrelated identifier (e.g. "in" inside "routing"), so require a minimum
        # length before a term is allowed to match this way.
        dependency_terms = {term for term in terms if len(term) >= 4}
        for dependency in self._snapshot.index.dependencies.all():
            if any(term in dependency.target.lower() for term in dependency_terms):
                for chunk in chunks_by_path.get(dependency.source, ()):
                    self._add(candidates, chunk, 1.0, "dependency")

        ranked = sorted(
            (
                self._to_evidence(self._by_id[chunk_id], values)
                for chunk_id, values in candidates.items()
            ),
            key=lambda evidence: evidence.score,
            reverse=True,
        )
        return tuple(ranked[:limit])

    @staticmethod
    def _to_evidence(chunk: SourceChunk, values: dict[str, float | set[str]]) -> Evidence:
        scores = values["scores"]
        sources = values["sources"]
        assert isinstance(scores, dict)
        assert isinstance(sources, set)
        return Evidence(
            chunk=chunk,
            score=_weighted_score(values),
            sources=tuple(sorted(sources)),
            component_scores={source: float(score) for source, score in scores.items()},
        )

    @staticmethod
    def _add(
        candidates: dict[str, dict[str, float | set[str]]],
        chunk: SourceChunk,
        score: float,
        source: str,
    ) -> None:
        values = candidates.setdefault(chunk.id, {"scores": {}, "sources": set()})
        scores = values["scores"]
        sources = values["sources"]
        assert isinstance(scores, dict)
        assert isinstance(sources, set)
        scores[source] = max(float(scores.get(source, 0.0)), score)
        sources.add(source)


def _weighted_score(values: dict[str, float | set[str]]) -> float:
    scores = values["scores"]
    assert isinstance(scores, dict)
    weighted = (
        0.35 * float(scores.get("semantic", 0.0))
        + 0.25 * float(scores.get("exact", 0.0))
        + 0.25 * float(scores.get("symbol", 0.0))
        + 0.15 * float(scores.get("dependency", 0.0))
    )
    return min(max(weighted, 0.0), 1.0)
