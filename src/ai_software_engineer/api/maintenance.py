from fastapi import APIRouter, Request
from pydantic import BaseModel

from ai_software_engineer.repositories.service import RepositoryService

from .audit import audit_log


class CleanupResponse(BaseModel):
    removed: tuple[str, ...]


def create_maintenance_router(repository_service: RepositoryService) -> APIRouter:
    router = APIRouter(prefix="/maintenance", tags=["operations"])

    @router.post("/cleanup-orphaned-clones", response_model=CleanupResponse)
    def cleanup_orphaned_clones(request: Request) -> CleanupResponse:
        removed = repository_service.cleanup_orphaned_clones()
        audit_log("maintenance.cleanup_orphaned_clones", None, request, removed=list(removed))
        return CleanupResponse(removed=removed)

    return router
