from pathlib import Path

from ai_software_engineer.orchestration.planner import ToolKind
from ai_software_engineer.orchestration.tools import RetrievalToolExecutor
from ai_software_engineer.repositories.snapshot import RepositoryIngestion


def _snapshot(tmp_path: Path):
    (tmp_path / "service.py").write_text(
        "from pathlib import Path\n\n\nclass Service:\n    def run(self):\n        return Path('.')\n",
        encoding="utf-8",
    )
    return RepositoryIngestion().ingest("repo-1", tmp_path)


def test_symbol_lookup_returns_the_matching_symbol_chunk(tmp_path: Path) -> None:
    executor = RetrievalToolExecutor(_snapshot(tmp_path))

    result = executor.execute(ToolKind.SYMBOL_LOOKUP, "What does the Service class do?")

    assert result.tool is ToolKind.SYMBOL_LOOKUP
    assert result.evidence
    assert any(item.chunk.metadata.symbol == "Service" for item in result.evidence)
    assert all(item.sources == ("symbol_lookup",) for item in result.evidence)


def test_symbol_lookup_returns_nothing_for_unknown_symbol(tmp_path: Path) -> None:
    executor = RetrievalToolExecutor(_snapshot(tmp_path))

    result = executor.execute(ToolKind.SYMBOL_LOOKUP, "nonexistent_symbol_xyz")

    assert result.evidence == ()


def test_knowledge_graph_query_returns_the_importing_file_chunk(tmp_path: Path) -> None:
    executor = RetrievalToolExecutor(_snapshot(tmp_path))

    result = executor.execute(ToolKind.KNOWLEDGE_GRAPH_QUERY, "What depends on pathlib?")

    assert result.tool is ToolKind.KNOWLEDGE_GRAPH_QUERY
    assert result.evidence
    assert all(item.chunk.metadata.path == Path("service.py") for item in result.evidence)
    assert all(item.sources == ("dependency_graph",) for item in result.evidence)


def test_file_inspection_returns_the_named_files_chunks(tmp_path: Path) -> None:
    executor = RetrievalToolExecutor(_snapshot(tmp_path))

    result = executor.execute(ToolKind.FILE_INSPECTION, "What does service.py do?")

    assert result.tool is ToolKind.FILE_INSPECTION
    assert result.evidence
    assert all(item.chunk.metadata.path == Path("service.py") for item in result.evidence)
    assert all(item.sources == ("file_inspection",) for item in result.evidence)


def test_file_inspection_returns_nothing_for_unknown_file(tmp_path: Path) -> None:
    executor = RetrievalToolExecutor(_snapshot(tmp_path))

    result = executor.execute(ToolKind.FILE_INSPECTION, "What does missing.py do?")

    assert result.evidence == ()


def test_repository_search_still_works(tmp_path: Path) -> None:
    executor = RetrievalToolExecutor(_snapshot(tmp_path))

    result = executor.execute(ToolKind.REPOSITORY_SEARCH, "Service run")

    assert result.tool is ToolKind.REPOSITORY_SEARCH
    assert result.evidence
