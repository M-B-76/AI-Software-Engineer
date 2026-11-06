import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path

from ai_software_engineer.knowledge_graph.builder import KnowledgeGraphBuilder
from ai_software_engineer.knowledge_graph.model import KnowledgeGraph

from .index import RepositoryIndex
from .ingestion import RepositoryScanner, ScanResult
from .parser import ParsedFile, ParseError, ParserEngine

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParseFailure:
    path: Path
    reason: str


# Files larger than this are skipped rather than parsed - a generated bundle,
# data dump, or vendored asset that happens to carry a recognized source
# extension would otherwise be read fully into memory and fed to a parser
# never designed for it.
_MAX_PARSEABLE_FILE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class RepositorySnapshot:
    repository_id: str
    root: Path
    scan: ScanResult
    parsed_files: tuple[ParsedFile, ...]
    parse_failures: tuple[ParseFailure, ...]
    index: RepositoryIndex
    graph: KnowledgeGraph
    # SHA-256 of each parsed file's raw bytes, keyed by its repository-
    # relative path - lets a later ingest() reuse a file's already-parsed
    # symbols instead of re-parsing it when its content hasn't changed.
    file_hashes: dict[Path, str] = field(default_factory=dict)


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
        previous_snapshot: RepositorySnapshot | None = None,
    ) -> RepositorySnapshot:
        scan = self._scanner.scan(root, include_patterns, exclude_patterns)
        parsed_files: list[ParsedFile] = []
        failures: list[ParseFailure] = []
        file_hashes: dict[Path, str] = {}
        previous_parsed_by_path = (
            {parsed.path: parsed for parsed in previous_snapshot.parsed_files}
            if previous_snapshot is not None
            else {}
        )
        previous_hashes = previous_snapshot.file_hashes if previous_snapshot is not None else {}
        reused_count = 0

        for scanned_file in scan.files:
            if scanned_file.language is None:
                continue
            path = root / scanned_file.path
            try:
                if path.stat().st_size > _MAX_PARSEABLE_FILE_BYTES:
                    failures.append(
                        ParseFailure(path=scanned_file.path, reason="File too large to parse")
                    )
                    continue
                raw_bytes = path.read_bytes()
                content_hash = hashlib.sha256(raw_bytes).hexdigest()
                file_hashes[scanned_file.path] = content_hash
                previous_parsed = previous_parsed_by_path.get(scanned_file.path)
                if previous_parsed is not None and previous_hashes.get(scanned_file.path) == content_hash:
                    # Unchanged since the last ingest - the parse (and for
                    # large files, AST traversal) is pure work spent on a
                    # byte-identical file, so reuse the prior result as-is.
                    parsed_files.append(previous_parsed)
                    reused_count += 1
                    continue
                parsed_files.append(
                    self._parser.parse(
                        scanned_file.path,
                        scanned_file.language,
                        raw_bytes.decode("utf-8"),
                    )
                )
            except (OSError, UnicodeDecodeError, ParseError) as error:
                failures.append(
                    ParseFailure(path=scanned_file.path, reason=str(error))
                )

        parsed = tuple(parsed_files)
        index = RepositoryIndex()
        index.add_all(parsed)
        if reused_count:
            logger.info(
                "incremental indexing reused unchanged files",
                extra={
                    "repository_id": repository_id,
                    "reused": reused_count,
                    "reparsed": len(parsed) - reused_count,
                },
            )
        return RepositorySnapshot(
            repository_id=repository_id,
            root=root,
            scan=scan,
            parsed_files=parsed,
            parse_failures=tuple(failures),
            index=index,
            graph=self._graph_builder.build(repository_id, parsed),
            file_hashes=file_hashes,
        )
