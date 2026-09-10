from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ai_software_engineer.repositories.service import (
    RepositoryNotFoundError,
    RepositoryService,
)
from ai_software_engineer.retrieval.chunks import SourceChunker
from ai_software_engineer.retrieval.embeddings import LocalHashEmbeddingProvider
from ai_software_engineer.retrieval.hybrid import HybridRetriever
from ai_software_engineer.retrieval.vector_store import InMemoryVectorStore


class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=100)


class EvidenceResponse(BaseModel):
    path: str
    symbol: str | None
    language: str | None
    start_line: int
    end_line: int
    content: str
    score: float
    sources: tuple[str, ...]


class RetrievalResponse(BaseModel):
    repository_id: UUID
    query: str
    evidence: tuple[EvidenceResponse, ...]


router = APIRouter(prefix="/repositories", tags=["retrieval"])


def create_retrieval_router(repository_service: RepositoryService) -> APIRouter:
    route = APIRouter(prefix="/repositories")

    @route.post("/{repository_id}/query", response_model=RetrievalResponse)
    def retrieve(repository_id: UUID, request: RetrievalRequest) -> RetrievalResponse:
        try:
            snapshot = repository_service.snapshot(repository_id)
        except RepositoryNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Repository snapshot not found"
            ) from error

        retriever = HybridRetriever(
            snapshot,
            SourceChunker().chunk(snapshot),
            InMemoryVectorStore(LocalHashEmbeddingProvider()),
        )
        evidence = retriever.retrieve(request.query, request.limit)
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
                )
                for item in evidence
            ),
        )

    return route
