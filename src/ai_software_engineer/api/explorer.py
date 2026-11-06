import logging
from pathlib import Path, PurePosixPath
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ai_software_engineer.api.audit import audit_log
from ai_software_engineer.repositories.dependency_resolution import resolve_dependency_path
from ai_software_engineer.repositories.service import (
    RepositoryNotFoundError,
    RepositoryService,
)

logger = logging.getLogger(__name__)


class FileEntry(BaseModel):
    path: str
    kind: str
    language: str | None
    size: int


class FileContent(BaseModel):
    path: str
    content: str
    language: str | None


class SymbolResponse(BaseModel):
    path: str
    name: str
    qualified_name: str
    kind: str
    line: int
    end_line: int


class DependencyResponse(BaseModel):
    source: str
    target: str
    kind: str
    line: int | None
    resolved_path: str | None


class ParseFailureResponse(BaseModel):
    path: str
    reason: str


class RepositoryStatsResponse(BaseModel):
    file_count: int
    symbol_count: int
    dependency_count: int
    languages: dict[str, int]
    parse_failures: tuple[ParseFailureResponse, ...]


def create_explorer_router(repository_service: RepositoryService) -> APIRouter:
    router = APIRouter(prefix="/repositories", tags=["explorer"])

    def snapshot_for(repository_id: UUID):
        try:
            return repository_service.snapshot(repository_id)
        except RepositoryNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Repository snapshot not found"
            ) from error

    def safe_path(snapshot_root: Path, requested_path: str) -> Path:
        relative = PurePosixPath(requested_path)
        if relative.is_absolute() or ".." in relative.parts:
            logger.warning(
                "rejected path traversal attempt", extra={"requested_path": requested_path}
            )
            raise HTTPException(status_code=400, detail="Invalid file path")
        candidate = (snapshot_root / Path(*relative.parts)).resolve()
        try:
            candidate.relative_to(snapshot_root.resolve())
        except ValueError as error:
            logger.warning(
                "rejected path traversal attempt", extra={"requested_path": requested_path}
            )
            raise HTTPException(status_code=400, detail="Invalid file path") from error
        return candidate

    @router.get("/{repository_id}/files", response_model=tuple[FileEntry, ...])
    def list_files(repository_id: UUID) -> tuple[FileEntry, ...]:
        snapshot = snapshot_for(repository_id)
        return tuple(
            FileEntry(
                path=file.path.as_posix(),
                kind=file.kind.value,
                language=file.language,
                size=(snapshot.root / file.path).stat().st_size,
            )
            for file in snapshot.scan.files
        )

    @router.get("/{repository_id}/files/{file_path:path}", response_model=FileContent)
    def read_file(repository_id: UUID, file_path: str, request: Request) -> FileContent:
        snapshot = snapshot_for(repository_id)
        path = safe_path(snapshot.root, file_path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as error:
            raise HTTPException(status_code=415, detail="File is not UTF-8 text") from error
        relative = path.relative_to(snapshot.root.resolve()).as_posix()
        scanned = next((file for file in snapshot.scan.files if file.path.as_posix() == relative), None)
        audit_log("repository.file.read", repository_id, request, path=relative)
        return FileContent(
            path=relative,
            content=content,
            language=scanned.language if scanned else None,
        )

    @router.get("/{repository_id}/symbols", response_model=tuple[SymbolResponse, ...])
    def list_symbols(repository_id: UUID) -> tuple[SymbolResponse, ...]:
        snapshot = snapshot_for(repository_id)
        return tuple(
            SymbolResponse(
                path=parsed.path.as_posix(),
                name=symbol.name,
                qualified_name=symbol.qualified_name,
                kind=symbol.kind.value,
                line=symbol.line,
                end_line=symbol.end_line,
            )
            for parsed in snapshot.parsed_files
            for symbol in parsed.symbols
        )

    @router.get("/{repository_id}/dependencies", response_model=tuple[DependencyResponse, ...])
    def list_dependencies(repository_id: UUID) -> tuple[DependencyResponse, ...]:
        snapshot = snapshot_for(repository_id)
        imports_by_path = {
            parsed.path: {item.name: item.line for item in parsed.imports}
            for parsed in snapshot.parsed_files
        }
        known_paths = frozenset(file.path for file in snapshot.scan.files)
        return tuple(
            DependencyResponse(
                source=item.source.as_posix(),
                target=item.target,
                kind=item.kind,
                line=imports_by_path.get(item.source, {}).get(item.target),
                resolved_path=(
                    resolved.as_posix()
                    if (resolved := resolve_dependency_path(item, known_paths)) is not None
                    else None
                ),
            )
            for item in snapshot.index.dependencies.all()
        )

    @router.get("/{repository_id}/stats", response_model=RepositoryStatsResponse)
    def repository_stats(repository_id: UUID) -> RepositoryStatsResponse:
        snapshot = snapshot_for(repository_id)
        return RepositoryStatsResponse(
            file_count=len(snapshot.scan.files),
            symbol_count=sum(len(parsed.symbols) for parsed in snapshot.parsed_files),
            dependency_count=len(snapshot.index.dependencies.all()),
            languages=dict(snapshot.scan.languages),
            parse_failures=tuple(
                ParseFailureResponse(path=failure.path.as_posix(), reason=failure.reason)
                for failure in snapshot.parse_failures
            ),
        )

    return router
