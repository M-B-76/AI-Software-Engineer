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


def test_chunker_splits_markdown_into_one_chunk_per_heading(tmp_path: Path) -> None:
    (tmp_path / "GUIDE.md").write_text(
        "Intro text before any heading.\n"
        "## Installation\n"
        "Run pip install.\n"
        "## Usage\n"
        "Call the client.\n",
        encoding="utf-8",
    )

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    assert len(chunks) == 3
    assert chunks[0].content == "Intro text before any heading."
    assert chunks[1].content == "## Installation\nRun pip install."
    assert chunks[2].content == "## Usage\nCall the client."
    assert all(chunk.metadata.symbol is None for chunk in chunks)
    assert len({chunk.id for chunk in chunks}) == 3


def test_chunker_keeps_a_small_markdown_file_as_one_chunk_with_no_headings(
    tmp_path: Path,
) -> None:
    (tmp_path / "NOTES.md").write_text(
        "Just a few lines of plain text with no headings at all.\n",
        encoding="utf-8",
    )

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    assert len(chunks) == 1
    assert chunks[0].metadata.symbol is None


def test_chunker_splits_a_large_configuration_file_into_line_windows(
    tmp_path: Path,
) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(f"key_{i}: value_{i}" for i in range(140)) + "\n",
        encoding="utf-8",
    )

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    assert len(chunks) == 3
    assert chunks[0].metadata.start_line == 1
    assert chunks[0].metadata.end_line == 60
    assert chunks[1].metadata.start_line == 61
    assert chunks[1].metadata.end_line == 120
    assert chunks[2].metadata.start_line == 121
    assert chunks[2].metadata.end_line == 140
    assert "key_0: value_0" in chunks[0].content
    assert "key_139: value_139" in chunks[2].content


def test_chunker_keeps_a_small_configuration_file_as_one_chunk(tmp_path: Path) -> None:
    (tmp_path / "config.json").write_text('{"key": "value"}\n', encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    assert len(chunks) == 1
    assert chunks[0].content == '{"key": "value"}'


def test_chunker_skips_an_undecodable_documentation_file_without_raising(
    tmp_path: Path,
) -> None:
    # Documentation/configuration files are never read during ingestion
    # (only source files with a detected language are), so an undecodable
    # one would otherwise only surface as a crash on the first query.
    (tmp_path / "ok.md").write_text("# Docs", encoding="utf-8")
    (tmp_path / "binary.md").write_bytes(b"\xff\xfe\x00\x01not valid utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    assert [chunk.metadata.path for chunk in chunks] == [Path("ok.md")]


def test_chunker_skips_a_configuration_file_too_large_to_chunk(tmp_path: Path) -> None:
    (tmp_path / "huge.json").write_text('{"a": 1}\n' * 1_000_000, encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)
    chunks = SourceChunker().chunk(snapshot)

    assert chunks == ()
