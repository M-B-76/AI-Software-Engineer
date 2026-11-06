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
    # Diagnostics: the per-signal scores that explain how the final score was built.
    assert set(method_result.component_scores) == set(method_result.sources)
    assert all(0 <= value <= 1 for value in method_result.component_scores.values())


def test_hybrid_retrieval_ignores_stopwords_in_exact_matching(tmp_path: Path) -> None:
    # A short, precisely relevant function versus a huge, mostly-irrelevant
    # one whose only "relevance" is incidentally containing common English
    # words from the question (how/does/this/work/in) many times over.
    (tmp_path / "relevant.py").write_text(
        "def analyze_param():\n"
        "    '''Handles dependency injection for a parameter.'''\n"
        "    pass\n",
        encoding="utf-8",
    )
    filler_lines = "\n".join(f"    # line {i}: how this works in practice" for i in range(80))
    (tmp_path / "irrelevant.py").write_text(
        f"def unrelated():\n{filler_lines}\n    pass\n",
        encoding="utf-8",
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(
        snapshot,
        chunks,
        InMemoryVectorStore(LocalHashEmbeddingProvider()),
    )

    results = retriever.retrieve("How does dependency injection work in this codebase?", limit=2)

    assert results
    assert results[0].chunk.metadata.symbol == "analyze_param"


def test_hybrid_retrieval_falls_back_to_raw_terms_for_an_all_stopword_query(
    tmp_path: Path,
) -> None:
    (tmp_path / "service.py").write_text("def run():\n    pass\n", encoding="utf-8")
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(
        snapshot,
        chunks,
        InMemoryVectorStore(LocalHashEmbeddingProvider()),
    )

    # "is" and "this" are both stopwords; must not raise ZeroDivisionError.
    results = retriever.retrieve("is this it", limit=5)

    assert isinstance(results, tuple)


def test_hybrid_retrieval_filters_by_path_prefix(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "service.py").write_text(
        "class Service:\n    def run(self):\n        pass\n", encoding="utf-8"
    )
    (tmp_path / "b" / "service.py").write_text(
        "class Service:\n    def run(self):\n        pass\n", encoding="utf-8"
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(snapshot, chunks, InMemoryVectorStore(LocalHashEmbeddingProvider()))

    results = retriever.retrieve("Service run", limit=10, path_prefix="a/")

    assert results
    assert all(result.chunk.metadata.path.as_posix().startswith("a/") for result in results)


def test_hybrid_retrieval_filters_by_language(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        pass\n", encoding="utf-8"
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(snapshot, chunks, InMemoryVectorStore(LocalHashEmbeddingProvider()))

    results = retriever.retrieve("Service run", limit=10, language="javascript")

    assert results == ()


def test_hybrid_retrieval_symbols_only_excludes_whole_file_chunks(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        pass\n", encoding="utf-8"
    )
    (tmp_path / "README.md").write_text(
        "# Service\nThe Service class handles the run loop.\n", encoding="utf-8"
    )
    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(snapshot, chunks, InMemoryVectorStore(LocalHashEmbeddingProvider()))

    results = retriever.retrieve("Service run", limit=10, symbols_only=True)

    assert results
    assert all(result.chunk.metadata.symbol is not None for result in results)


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
