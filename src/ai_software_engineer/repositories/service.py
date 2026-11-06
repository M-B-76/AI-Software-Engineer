import logging
import os
import shutil
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from ai_software_engineer.repositories.snapshot import (
    RepositoryIngestion,
    RepositorySnapshot,
)

from .models import IndexStatus, Repository, RepositoryCreate, RepositoryStatus
from .store import RepositoryStore
from .worker import IndexingError, RepositoryIndexer

logger = logging.getLogger(__name__)

_DATA_ROOT = Path(os.environ.get("AI_SOFTWARE_ENGINEER_DATA_DIR", ".data"))


def _clear_readonly_and_retry(func, path, exc_info) -> None:
    """shutil.rmtree error handler: git marks packed object files read-only,
    which raises PermissionError on Windows when rmtree tries to unlink them."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


class RepositoryNotFoundError(LookupError):
    """Raised when a repository identifier is not registered."""


class RepositoryService:
    def __init__(
        self,
        storage_root: Path = _DATA_ROOT / "repositories",
        database_path: Path = _DATA_ROOT / "repositories.sqlite3",
    ) -> None:
        self._repositories: dict[UUID, Repository] = {}
        self._index_refs: dict[UUID, str] = {}
        self._snapshots: dict[UUID, RepositorySnapshot] = {}
        self._index_errors: dict[UUID, str] = {}
        self._index_jobs: dict[UUID, UUID] = {}
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._indexer = RepositoryIndexer(storage_root)
        self._storage_root = storage_root
        self._store = RepositoryStore(database_path)
        for repository, ref, error, job_id in self._store.list():
            self._repositories[repository.id] = repository
            if ref is not None:
                self._index_refs[repository.id] = ref
            if error is not None:
                self._index_errors[repository.id] = error
            if job_id is not None:
                self._index_jobs[repository.id] = job_id
            if repository.status is RepositoryStatus.READY:
                clone_root = storage_root / str(repository.id)
                if clone_root.is_dir():
                    self._snapshots[repository.id] = RepositoryIngestion().ingest(
                        str(repository.id),
                        clone_root,
                    )

    def create(self, request: RepositoryCreate) -> Repository:
        repository = Repository(
            name=request.name,
            source_url=request.source_url,
        )
        self._repositories[repository.id] = repository
        self._store.save(repository)
        logger.info(
            "repository registered",
            extra={"repository_id": str(repository.id), "source_url": str(repository.source_url)},
        )
        return repository

    def get(self, repository_id: UUID) -> Repository:
        repository = self._repositories.get(repository_id)
        if repository is None:
            persisted = self._store.get(repository_id)
            if persisted is None:
                raise RepositoryNotFoundError(repository_id)
            repository = persisted[0]
            self._repositories[repository_id] = repository
        return repository

    def list(self) -> tuple[Repository, ...]:
        return tuple(
            sorted(self._repositories.values(), key=lambda repository: repository.created_at, reverse=True)
        )

    def delete(self, repository_id: UUID) -> None:
        self.get(repository_id)
        self._store.delete(repository_id)
        self._repositories.pop(repository_id, None)
        self._index_refs.pop(repository_id, None)
        self._index_errors.pop(repository_id, None)
        self._index_jobs.pop(repository_id, None)
        self._snapshots.pop(repository_id, None)
        clone_root = self._storage_root / str(repository_id)
        if clone_root.exists():
            shutil.rmtree(clone_root, onerror=_clear_readonly_and_retry)
        logger.info("repository deleted", extra={"repository_id": str(repository_id)})

    def start_indexing(
        self,
        repository_id: UUID,
        ref: str,
        include_patterns: tuple[str, ...] = (),
        exclude_patterns: tuple[str, ...] = (),
    ) -> IndexStatus:
        repository = self.get(repository_id)
        job_id = uuid4()
        indexing_repository = repository.model_copy(update={"status": RepositoryStatus.QUEUED})
        self._repositories[repository_id] = indexing_repository
        self._index_refs[repository_id] = ref
        self._index_jobs[repository_id] = job_id
        self._index_errors.pop(repository_id, None)
        self._store.save(indexing_repository, ref, job_id=job_id)
        logger.info(
            "indexing queued",
            extra={"repository_id": str(repository_id), "ref": ref, "job_id": str(job_id)},
        )
        self._executor.submit(
            self._run_indexing, repository, ref, job_id, include_patterns, exclude_patterns
        )
        return IndexStatus(
            repository_id=repository_id,
            job_id=job_id,
            status=indexing_repository.status,
            ref=ref,
        )

    def _run_indexing(
        self,
        repository: Repository,
        ref: str,
        job_id: UUID,
        include_patterns: tuple[str, ...] = (),
        exclude_patterns: tuple[str, ...] = (),
    ) -> None:
        with self._lock:
            self._repositories[repository.id] = repository.model_copy(
                update={"status": RepositoryStatus.INDEXING}
            )
            self._store.save(self._repositories[repository.id], ref, job_id=job_id)
        try:
            snapshot = self._indexer.index(
                repository.id, str(repository.source_url), ref, include_patterns, exclude_patterns
            )
        except IndexingError as error:
            with self._lock:
                self._index_errors[repository.id] = str(error)
                failed = repository.model_copy(update={"status": RepositoryStatus.FAILED})
                self._repositories[repository.id] = failed
                self._store.save(failed, ref, str(error), job_id)
            logger.warning(
                "indexing failed",
                extra={"repository_id": str(repository.id), "job_id": str(job_id), "error": str(error)},
            )
            return
        with self._lock:
            self._snapshots[repository.id] = snapshot
            ready = repository.model_copy(update={"status": RepositoryStatus.READY})
            self._repositories[repository.id] = ready
            self._store.save(ready, ref, job_id=job_id)
        logger.info(
            "indexing completed",
            extra={"repository_id": str(repository.id), "job_id": str(job_id)},
        )

    def index_status(self, repository_id: UUID) -> IndexStatus:
        repository = self.get(repository_id)
        return IndexStatus(
            repository_id=repository_id,
            status=repository.status,
            job_id=self._index_jobs.get(repository_id),
            ref=self._index_refs.get(repository_id),
            error=self._index_errors.get(repository_id),
        )

    def attach_snapshot(
        self, repository_id: UUID, snapshot: RepositorySnapshot
    ) -> None:
        self.get(repository_id)
        self._snapshots[repository_id] = snapshot

    def snapshot(self, repository_id: UUID) -> RepositorySnapshot:
        self.get(repository_id)
        try:
            return self._snapshots[repository_id]
        except KeyError as error:
            raise RepositoryNotFoundError(repository_id) from error
