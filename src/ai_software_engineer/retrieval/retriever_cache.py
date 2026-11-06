from ai_software_engineer.repositories.snapshot import RepositorySnapshot

from .chunks import SourceChunk, SourceChunker
from .embeddings import LocalHashEmbeddingProvider
from .hybrid import HybridRetriever
from .vector_store import InMemoryVectorStore

_cache: dict[str, tuple[int, tuple[SourceChunk, ...], HybridRetriever]] = {}


def get_or_build_retrieval(
    snapshot: RepositorySnapshot,
) -> tuple[tuple[SourceChunk, ...], HybridRetriever]:
    """Reuses the chunked retriever for a repository as long as its snapshot is unchanged.

    Chunking a repository and embedding every chunk is the expensive part of
    answering a query, and was previously redone on every single request even
    though a repository's snapshot only changes when it is re-indexed. Keying
    on id(snapshot) (identity, not equality) means a new snapshot from
    re-indexing always invalidates the cache, since RepositoryService replaces
    rather than mutates its snapshot on re-index.
    """
    cached = _cache.get(snapshot.repository_id)
    if cached is not None and cached[0] == id(snapshot):
        return cached[1], cached[2]

    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(snapshot, chunks, InMemoryVectorStore(LocalHashEmbeddingProvider()))
    _cache[snapshot.repository_id] = (id(snapshot), chunks, retriever)
    return chunks, retriever


def evict(repository_id: str) -> None:
    _cache.pop(repository_id, None)


def clear() -> None:
    _cache.clear()


def cache_size() -> int:
    return len(_cache)
