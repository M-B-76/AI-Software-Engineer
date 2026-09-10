from dataclasses import dataclass
from pathlib import Path

from ai_software_engineer.repositories.ingestion import FileKind, ScanResult
from ai_software_engineer.repositories.parser import ParsedFile, Symbol
from ai_software_engineer.repositories.snapshot import RepositorySnapshot


@dataclass(frozen=True)
class ChunkMetadata:
    repository_id: str
    path: Path
    language: str | None
    kind: FileKind
    symbol: str | None
    start_line: int
    end_line: int


@dataclass(frozen=True)
class SourceChunk:
    id: str
    content: str
    metadata: ChunkMetadata


class SourceChunker:
    def chunk(self, snapshot: RepositorySnapshot) -> tuple[SourceChunk, ...]:
        scanned = {item.path: item for item in snapshot.scan.files}
        parsed_by_path = {item.path: item for item in snapshot.parsed_files}
        chunks: list[SourceChunk] = []

        for path, scanned_file in scanned.items():
            parsed = parsed_by_path.get(path)
            if parsed is not None:
                chunks.extend(
                    self._symbol_chunks(snapshot, scanned_file, parsed)
                )
            elif scanned_file.kind in {
                FileKind.DOCUMENTATION,
                FileKind.CONFIGURATION,
            }:
                chunks.append(
                    self._file_chunk(snapshot, scanned_file.path, scanned_file.kind)
                )
        return tuple(chunks)

    def _symbol_chunks(
        self,
        snapshot: RepositorySnapshot,
        scanned_file: object,
        parsed: ParsedFile,
    ) -> list[SourceChunk]:
        source = (snapshot.root / parsed.path).read_text(encoding="utf-8")
        lines = source.splitlines()
        chunks: list[SourceChunk] = []
        for symbol in parsed.symbols:
            content = "\n".join(lines[symbol.line - 1 : symbol.end_line])
            chunks.append(
                SourceChunk(
                    id=f"{snapshot.repository_id}:{parsed.path}:{symbol.qualified_name}",
                    content=content,
                    metadata=ChunkMetadata(
                        repository_id=snapshot.repository_id,
                        path=parsed.path,
                        language=parsed.language,
                        kind=scanned_file.kind,
                        symbol=symbol.qualified_name,
                        start_line=symbol.line,
                        end_line=symbol.end_line,
                    ),
                )
            )
        return chunks

    def _file_chunk(
        self,
        snapshot: RepositorySnapshot,
        path: Path,
        kind: FileKind,
    ) -> SourceChunk:
        content = (snapshot.root / path).read_text(encoding="utf-8")
        return SourceChunk(
            id=f"{snapshot.repository_id}:{path}",
            content=content,
            metadata=ChunkMetadata(
                repository_id=snapshot.repository_id,
                path=path,
                language=None,
                kind=kind,
                symbol=None,
                start_line=1,
                end_line=max(1, len(content.splitlines())),
            ),
        )
