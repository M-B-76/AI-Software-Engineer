from dataclasses import dataclass
from pathlib import Path

from ai_software_engineer.knowledge_graph.builder import KnowledgeGraphBuilder
from ai_software_engineer.knowledge_graph.model import KnowledgeGraph

from .index import RepositoryIndex
from .ingestion import RepositoryScanner, ScanResult
from .parser import ParsedFile, ParseError, ParserEngine


@dataclass(frozen=True)
class ParseFailure:
    path: Path
    reason: str


@dataclass(frozen=True)
class RepositorySnapshot:
    repository_id: str
    root: Path
    scan: ScanResult
    parsed_files: tuple[ParsedFile, ...]
    parse_failures: tuple[ParseFailure, ...]
    index: RepositoryIndex
    graph: KnowledgeGraph


class RepositoryIngestion:
    def __init__(
        self,
        scanner: RepositoryScanner | None = None,
        parser: ParserEngine | None = None,
        graph_builder: KnowledgeGraphBuilder | None = None,
    ) -> None:
        self._scanner = scanner or RepositoryScanner()
        self._parser = parser or ParserEngine()
        self._graph_builder = graph_builder or KnowledgeGraphBuilder()

    def ingest(
        self,
        repository_id: str,
        root: Path,
        include_patterns: tuple[str, ...] = (),
        exclude_patterns: tuple[str, ...] = (),
    ) -> RepositorySnapshot:
        scan = self._scanner.scan(root, include_patterns, exclude_patterns)
        parsed_files: list[ParsedFile] = []
        failures: list[ParseFailure] = []

        for scanned_file in scan.files:
            if scanned_file.language is None:
                continue
            path = root / scanned_file.path
            try:
                parsed_files.append(
                    self._parser.parse(
                        scanned_file.path,
                        scanned_file.language,
                        path.read_text(encoding="utf-8"),
                    )
                )
            except (OSError, ParseError) as error:
                failures.append(
                    ParseFailure(path=scanned_file.path, reason=str(error))
                )

        parsed = tuple(parsed_files)
        index = RepositoryIndex()
        index.add_all(parsed)
        return RepositorySnapshot(
            repository_id=repository_id,
            root=root,
            scan=scan,
            parsed_files=parsed,
            parse_failures=tuple(failures),
            index=index,
            graph=self._graph_builder.build(repository_id, parsed),
        )
