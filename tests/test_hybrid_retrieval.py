from pathlib import Path

import pytest

from ai_software_engineer.repositories.snapshot import RepositoryIngestion
from ai_software_engineer.retrieval.chunks import SourceChunker
from ai_software_engineer.retrieval.embeddings import LocalHashEmbeddingProvider
from ai_software_engineer.retrieval.hybrid import HybridRetriever
from ai_software_engineer.retrieval.vector_store import InMemoryVectorStore


def test_hybrid_retrieval_combines_exact_symbol_and_dependency_evidence(
    tmp_path: Path,
) -> None:
    (tmp_path / "service.py").write_text(
        "from models import Repository\nclass Service:\n"
        "    def run(self):\n        return Repository()\n",
        encoding="utf-8",
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(
        snapshot,
        chunks,
        InMemoryVectorStore(LocalHashEmbeddingProvider()),
    )

    results = retriever.retrieve("Service Repository", limit=2)

    assert results
    method_result = next(
        result for result in results if result.chunk.metadata.symbol == "Service.run"
    )
    assert {"exact", "symbol", "dependency"} <= set(method_result.sources)
    assert all(0 <= result.score <= 1 for result in results)


def test_hybrid_retrieval_validates_query_and_limit(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text("def run():\n    pass\n", encoding="utf-8")
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(
        snapshot,
        chunks,
        InMemoryVectorStore(LocalHashEmbeddingProvider()),
    )

    with pytest.raises(ValueError, match="empty"):
        retriever.retrieve(" ")
    with pytest.raises(ValueError, match="positive"):
        retriever.retrieve("run", limit=0)
