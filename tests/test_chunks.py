from pathlib import Path

from ai_software_engineer.repositories.snapshot import RepositoryIngestion
from ai_software_engineer.retrieval.chunks import SourceChunker


def test_chunker_preserves_symbol_and_line_provenance(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# Service", encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    symbol_chunk = next(chunk for chunk in chunks if chunk.metadata.symbol == "Service.run")
    assert symbol_chunk.id == "repo-1:service.py:Service.run"
    assert symbol_chunk.content == "    def run(self):\n        return True"
    assert symbol_chunk.metadata.path == Path("service.py")
    assert symbol_chunk.metadata.start_line == 2
    assert symbol_chunk.metadata.end_line == 3


def test_chunker_includes_documentation_without_symbols(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Service\n\nUsage", encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    assert len(chunks) == 1
    assert chunks[0].content == "# Service\n\nUsage"
    assert chunks[0].metadata.symbol is None
