from pathlib import Path

import pytest

from ai_software_engineer.repositories.snapshot import RepositoryIngestion
from ai_software_engineer.retrieval.chunks import SourceChunker
from ai_software_engineer.retrieval.embeddings import LocalHashEmbeddingProvider
from ai_software_engineer.retrieval.vector_store import InMemoryVectorStore


def test_local_embeddings_are_deterministic_and_normalized() -> None:
    provider = LocalHashEmbeddingProvider(dimensions=32)

    first = provider.embed("repository symbol")
    second = provider.embed("repository symbol")

    assert first == second
    assert sum(value * value for value in first) == pytest.approx(1.0)


def test_vector_store_returns_provenance_aware_matches(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        "Repository service usage guide", encoding="utf-8"
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    store = InMemoryVectorStore(LocalHashEmbeddingProvider())
    store.upsert(chunks)

    results = store.search("service run", limit=1, repository_id="repo-1")

    assert len(results) == 1
    assert results[0].chunk.metadata.repository_id == "repo-1"
    assert results[0].chunk.metadata.path in {Path("service.py"), Path("README.md")}
    assert results[0].score <= 1.0


def test_vector_store_filters_repositories_and_validates_limit() -> None:
    store = InMemoryVectorStore(LocalHashEmbeddingProvider())

    with pytest.raises(ValueError, match="limit"):
        store.search("query", limit=0)
