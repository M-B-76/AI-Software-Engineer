import re
from dataclasses import dataclass
from pathlib import Path

from ai_software_engineer.repositories.ingestion import FileKind
from ai_software_engineer.repositories.parser import ParsedFile
from ai_software_engineer.repositories.snapshot import RepositorySnapshot

_MARKDOWN_HEADER = re.compile(r"^#{1,6}\s+(.+)$")
# Lines per chunk for non-markdown documentation/configuration files once a
# file is big enough that keeping it as a single chunk would both hurt
# retrieval precision (one giant chunk diluting relevance scoring, the same
# class of problem long code symbols caused) and bloat prompts built from it.
_WINDOW_CHUNK_LINES = 60
# Matches the parser-side limit in snapshot.py - a file this large is not
# worth chunking either, and documentation/configuration files are never
# read during ingestion, so without this check a huge or binary doc/config
# file would surface as a crash on the first query rather than at indexing.
_MAX_CHUNKABLE_FILE_BYTES = 2 * 1024 * 1024


def _read_text_safely(path: Path) -> str | None:
    """Returns the file's text content, or None if it's too large, missing,
    or not decodable as UTF-8 - a generated bundle, binary asset, or a file
    with a non-UTF-8 encoding should be skipped rather than crash chunking."""
    try:
        if path.stat().st_size > _MAX_CHUNKABLE_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _markdown_sections(lines: list[str]) -> list[tuple[str | None, int, int]]:
    """Split markdown content into one section per top-level heading.

    Falls back to a single whole-file section when no heading is found, so
    plain-text or unconventional markdown files are still handled safely.
    """
    headings = [
        (index, match.group(1).strip())
        for index, line in enumerate(lines)
        if (match := _MARKDOWN_HEADER.match(line)) is not None
    ]
    if not headings:
        return [(None, 1, max(1, len(lines)))]

    sections: list[tuple[str | None, int, int]] = []
    if headings[0][0] > 0:
        sections.append((None, 1, headings[0][0]))
    for position, (line_index, title) in enumerate(headings):
        end_line = (
            headings[position + 1][0]
            if position + 1 < len(headings)
            else len(lines)
        )
        sections.append((title, line_index + 1, end_line))
    return sections


def _line_window_sections(lines: list[str]) -> list[tuple[str | None, int, int]]:
    """Split content into fixed-size line windows once it grows too large
    for a single chunk to stay precise and prompt-friendly."""
    if len(lines) <= _WINDOW_CHUNK_LINES:
        return [(None, 1, max(1, len(lines)))]
    return [
        (None, start + 1, min(start + _WINDOW_CHUNK_LINES, len(lines)))
        for start in range(0, len(lines), _WINDOW_CHUNK_LINES)
    ]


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
                chunks.extend(
                    self._file_chunks(snapshot, scanned_file.path, scanned_file.kind)
                )
        return tuple(chunks)

    def _symbol_chunks(
        self,
        snapshot: RepositorySnapshot,
        scanned_file: object,
        parsed: ParsedFile,
    ) -> list[SourceChunk]:
        source = _read_text_safely(snapshot.root / parsed.path)
        if source is None:
            return []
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

    def _file_chunks(
        self,
        snapshot: RepositorySnapshot,
        path: Path,
        kind: FileKind,
    ) -> list[SourceChunk]:
        content = _read_text_safely(snapshot.root / path)
        if content is None:
            return []
        lines = content.splitlines()
        if kind == FileKind.DOCUMENTATION and path.suffix.lower() == ".md":
            sections = _markdown_sections(lines)
        else:
            sections = _line_window_sections(lines)

        chunks: list[SourceChunk] = []
        for title, start_line, end_line in sections:
            section_content = "\n".join(lines[start_line - 1 : end_line])
            suffix = f":{title}" if title else ""
            if len(sections) > 1:
                suffix = suffix or f":L{start_line}-{end_line}"
            chunks.append(
                SourceChunk(
                    id=f"{snapshot.repository_id}:{path}{suffix}",
                    content=section_content,
                    metadata=ChunkMetadata(
                        repository_id=snapshot.repository_id,
                        path=path,
                        language=None,
                        kind=kind,
                        symbol=None,
                        start_line=start_line,
                        end_line=end_line,
                    ),
                )
            )
        return chunks
