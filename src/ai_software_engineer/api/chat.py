import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ai_software_engineer.api.audit import audit_log
from ai_software_engineer.orchestration.inference import (
    InferenceProviderError,
    OllamaInferenceProvider,
)
from ai_software_engineer.orchestration.orchestrator import (
    ConversationTurn,
    InferenceRequiredError,
    PreInferenceOrchestrator,
)
from ai_software_engineer.orchestration.planner import UserRequest
from ai_software_engineer.repositories.service import (
    RepositoryNotFoundError,
    RepositoryService,
)

logger = logging.getLogger(__name__)


class ChatTurnRequest(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    history: tuple[ChatTurnRequest, ...] = ()


class CitationResponse(BaseModel):
    path: str
    symbol: str | None
    start_line: int
    end_line: int


class ChatResponse(BaseModel):
    repository_id: UUID
    message: str
    answer: str
    citations: tuple[CitationResponse, ...]
    citations_valid: bool


def create_chat_router(repository_service: RepositoryService) -> APIRouter:
    router = APIRouter(prefix="/repositories", tags=["chat"])
    orchestrator = PreInferenceOrchestrator(inference_provider=OllamaInferenceProvider())

    @router.post("/{repository_id}/ask", response_model=ChatResponse)
    def ask(repository_id: UUID, request: ChatRequest, http_request: Request) -> ChatResponse:
        try:
            snapshot = repository_service.snapshot(repository_id)
        except RepositoryNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Repository snapshot not found"
            ) from error

        audit_log("repository.ask", repository_id, http_request, message=request.message)
        prepared = orchestrator.prepare(UserRequest(request.message), snapshot)
        history = tuple(ConversationTurn(role=turn.role, content=turn.content) for turn in request.history)
        try:
            answer = orchestrator.infer(prepared, history=history)
        except InferenceRequiredError as error:
            logger.warning(
                "inference provider not configured", extra={"repository_id": str(repository_id)}
            )
            raise HTTPException(status_code=503, detail=str(error)) from error
        except InferenceProviderError as error:
            logger.error(
                "inference provider failed",
                extra={"repository_id": str(repository_id), "error": str(error)},
            )
            raise HTTPException(status_code=502, detail=str(error)) from error

        return ChatResponse(
            repository_id=repository_id,
            message=request.message,
            answer=answer.text,
            citations=tuple(
                CitationResponse(
                    path=item.chunk.metadata.path.as_posix(),
                    symbol=item.chunk.metadata.symbol,
                    start_line=item.chunk.metadata.start_line,
                    end_line=item.chunk.metadata.end_line,
                )
                for item in answer.citations
            ),
            citations_valid=answer.citations_valid,
        )

    return router
