from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, HttpUrl


class RepositoryStatus(StrEnum):
    REGISTERED = "registered"
    QUEUED = "queued"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class RepositoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    source_url: HttpUrl


class Repository(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    source_url: HttpUrl
    status: RepositoryStatus = RepositoryStatus.REGISTERED
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class IndexRequest(BaseModel):
    ref: str = Field(default="default", min_length=1, max_length=255)
    include_patterns: tuple[str, ...] = Field(default=(), max_length=50)
    exclude_patterns: tuple[str, ...] = Field(default=(), max_length=50)


class IndexStatus(BaseModel):
    repository_id: UUID
    job_id: UUID | None = None
    status: RepositoryStatus
    ref: str | None = None
    error: str | None = None


class IndexJobRecord(BaseModel):
    job_id: UUID
    ref: str
    status: RepositoryStatus
    started_at: datetime
    finished_at: datetime | None = None
    error: str | None = None
