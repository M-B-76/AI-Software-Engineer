from collections import Counter

from fastapi import APIRouter
from pydantic import BaseModel

from ai_software_engineer.repositories.models import RepositoryStatus
from ai_software_engineer.repositories.service import RepositoryService
from ai_software_engineer.retrieval.retriever_cache import cache_size


class MetricsResponse(BaseModel):
    repositories_total: int
    repositories_by_status: dict[str, int]
    active_indexing_jobs: int
    retriever_cache_size: int


def create_metrics_router(repository_service: RepositoryService) -> APIRouter:
    router = APIRouter(tags=["operations"])

    @router.get("/metrics", response_model=MetricsResponse)
    def metrics() -> MetricsResponse:
        repositories = repository_service.list()
        by_status = Counter(repository.status.value for repository in repositories)
        active = sum(
            count
            for status, count in by_status.items()
            if status in (RepositoryStatus.QUEUED.value, RepositoryStatus.INDEXING.value)
        )
        return MetricsResponse(
            repositories_total=len(repositories),
            repositories_by_status=dict(by_status),
            active_indexing_jobs=active,
            retriever_cache_size=cache_size(),
        )

    return router
