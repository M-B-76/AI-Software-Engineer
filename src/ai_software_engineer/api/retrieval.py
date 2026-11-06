from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ai_software_engineer.api.audit import audit_log
from ai_software_engineer.repositories.service import (
    RepositoryNotFoundError,
    RepositoryService,
)
from ai_software_engineer.retrieval.retriever_cache import get_or_build_retrieval


class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=100)
    path_prefix: str | None = Field(default=None, max_length=1024)
    language: str | None = Field(default=None, max_length=64)
    symbols_only: bool = False


class EvidenceResponse(BaseModel):
    path: str
    symbol: str | None
    language: str | None
    start_line: int
    end_line: int
    content: str
    score: float
    sources: tuple[str, ...]
    component_scores: dict[str, float]


class RetrievalResponse(BaseModel):
    repository_id: UUID
    query: str
    evidence: tuple[EvidenceResponse, ...]


router = APIRouter(prefix="/repositories", tags=["retrieval"])


def create_retrieval_router(repository_service: RepositoryService) -> APIRouter:
    route = APIRouter(prefix="/repositories")

    @route.post("/{repository_id}/query", response_model=RetrievalResponse)
    def retrieve(repository_id: UUID, request: RetrievalRequest, http_request: Request) -> RetrievalResponse:
        try:
            snapshot = repository_service.snapshot(repository_id)
        except RepositoryNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Repository snapshot not found"
            ) from error

        _, retriever = get_or_build_retrieval(snapshot)
        evidence = retriever.retrieve(
            request.query,
            request.limit,
            path_prefix=request.path_prefix,
            language=request.language,
            symbols_only=request.symbols_only,
        )
        audit_log("repository.query", repository_id, http_request, query=request.query)
        return RetrievalResponse(
            repository_id=repository_id,
            query=request.query,
            evidence=tuple(
                EvidenceResponse(
                    path=item.chunk.metadata.path.as_posix(),
                    symbol=item.chunk.metadata.symbol,
                    language=item.chunk.metadata.language,
                    start_line=item.chunk.metadata.start_line,
                    end_line=item.chunk.metadata.end_line,
                    content=item.chunk.content,
                    score=item.score,
                    sources=item.sources,
                    component_scores=item.component_scores,
                )
                for item in evidence
            ),
        )

    return route
