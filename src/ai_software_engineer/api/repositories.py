from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status

from ai_software_engineer.api.audit import audit_log
from ai_software_engineer.repositories.models import (
    IndexJobRecord,
    IndexRequest,
    IndexStatus,
    Repository,
    RepositoryCreate,
)
from ai_software_engineer.repositories.service import (
    IndexingInProgressError,
    NoActiveIndexingJobError,
    RepositoryNotFoundError,
    RepositoryService,
)
from ai_software_engineer.retrieval.retriever_cache import evict as evict_retriever_cache

router = APIRouter(prefix="/repositories", tags=["repositories"])
repository_service = RepositoryService()


@router.post("", response_model=Repository, status_code=status.HTTP_201_CREATED)
def create_repository(request: RepositoryCreate) -> Repository:
    return repository_service.create(request)


@router.get("", response_model=tuple[Repository, ...])
def list_repositories() -> tuple[Repository, ...]:
    return repository_service.list()


@router.get("/{repository_id}", response_model=Repository)
def get_repository(repository_id: UUID) -> Repository:
    try:
        return repository_service.get(repository_id)
    except RepositoryNotFoundError as error:
        raise HTTPException(status_code=404, detail="Repository not found") from error


@router.delete("/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_repository(repository_id: UUID, request: Request) -> None:
    try:
        repository_service.delete(repository_id)
    except RepositoryNotFoundError as error:
        raise HTTPException(status_code=404, detail="Repository not found") from error
    evict_retriever_cache(str(repository_id))
    audit_log("repository.delete", repository_id, request)


@router.post(
    "/{repository_id}/index",
    response_model=IndexStatus,
    status_code=status.HTTP_202_ACCEPTED,
)
def index_repository(repository_id: UUID, request: IndexRequest, http_request: Request) -> IndexStatus:
    try:
        status_response = repository_service.start_indexing(
            repository_id, request.ref, request.include_patterns, request.exclude_patterns
        )
    except RepositoryNotFoundError as error:
        raise HTTPException(status_code=404, detail="Repository not found") from error
    except IndexingInProgressError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    audit_log("repository.index", repository_id, http_request, ref=request.ref)
    return status_response


@router.get("/{repository_id}/index", response_model=IndexStatus)
def get_index_status(repository_id: UUID) -> IndexStatus:
    try:
        return repository_service.index_status(repository_id)
    except RepositoryNotFoundError as error:
        raise HTTPException(status_code=404, detail="Repository not found") from error


@router.delete("/{repository_id}/index", response_model=IndexStatus)
def cancel_indexing(repository_id: UUID, request: Request) -> IndexStatus:
    try:
        status_response = repository_service.cancel_indexing(repository_id)
    except RepositoryNotFoundError as error:
        raise HTTPException(status_code=404, detail="Repository not found") from error
    except NoActiveIndexingJobError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    audit_log("repository.index.cancel", repository_id, request)
    return status_response


@router.get("/{repository_id}/jobs", response_model=tuple[IndexJobRecord, ...])
def get_job_history(repository_id: UUID) -> tuple[IndexJobRecord, ...]:
    try:
        return repository_service.job_history(repository_id)
    except RepositoryNotFoundError as error:
        raise HTTPException(status_code=404, detail="Repository not found") from error
