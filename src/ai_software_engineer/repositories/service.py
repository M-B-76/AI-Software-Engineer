import logging
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from ai_software_engineer.repositories.snapshot import (
    RepositoryIngestion,
    RepositorySnapshot,
)

from .fs_utils import clear_readonly_and_retry
from .models import (
    IndexJobRecord,
    IndexStatus,
    Repository,
    RepositoryCreate,
    RepositoryStatus,
)
from .store import RepositoryStore
from .worker import RepositoryIndexer

logger = logging.getLogger(__name__)

_DATA_ROOT = Path(os.environ.get("AI_SOFTWARE_ENGINEER_DATA_DIR", ".data"))
# Bounds in-memory job history per repository so repeatedly re-indexing the
# same repository doesn't grow this list without limit.
_MAX_JOB_HISTORY = 20


class RepositoryNotFoundError(LookupError):
    """Raised when a repository identifier is not registered."""


class IndexingInProgressError(RuntimeError):
    """Raised when indexing is requested for a repository that already has
    a queued or running job - letting two jobs run concurrently would have
    them race on the same clone directory."""


class NoActiveIndexingJobError(RuntimeError):
    """Raised when cancellation is requested for a repository that has no
    queued or running job."""


class RepositoryService:
    def __init__(
        self,
        storage_root: Path = _DATA_ROOT / "repositories",
        database_path: Path = _DATA_ROOT / "repositories.sqlite3",
        indexer: RepositoryIndexer | None = None,
    ) -> None:
        self._repositories: dict[UUID, Repository] = {}
        self._index_refs: dict[UUID, str] = {}
        self._snapshots: dict[UUID, RepositorySnapshot] = {}
        self._index_errors: dict[UUID, str] = {}
        self._index_jobs: dict[UUID, UUID] = {}
        self._job_history: dict[UUID, list[IndexJobRecord]] = {}
        # Job ids cancelled while their background thread was already past
        # the point of no return (mid-clone) - checked before that thread
        # writes any final status, so a cancelled job can never clobber a
        # newer one. subprocess.run can't be preempted from here, so the
        # underlying git process may keep running until it finishes on its
        # own; only its result is discarded.
        self._cancelled_jobs: set[UUID] = set()
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._indexer = indexer or RepositoryIndexer(storage_root)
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
            self._job_history[repository.id] = list(self._store.list_jobs(repository.id))[:_MAX_JOB_HISTORY]
            if repository.status in (RepositoryStatus.QUEUED, RepositoryStatus.INDEXING):
                # A job whose status is still queued/indexing when the
                # service restarts means the process running it is gone -
                # nothing will ever resume it, so leaving the status as-is
                # would show a permanently stale "indexing" state.
                interrupted_error = "Indexing was interrupted by a service restart"
                self._index_errors[repository.id] = interrupted_error
                repository = repository.model_copy(update={"status": RepositoryStatus.FAILED})
                self._repositories[repository.id] = repository
                self._store.save(repository, ref, interrupted_error, job_id)
                if job_id is not None:
                    self._set_job_status(
                        repository.id, job_id, RepositoryStatus.FAILED,
                        error=interrupted_error, finished=True,
                    )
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
        repository = self.get(repository_id)
        if repository.status in (RepositoryStatus.QUEUED, RepositoryStatus.INDEXING):
            # Deleting out from under an active job would otherwise race its
            # background thread: that thread would re-insert the repository
            # into self._repositories (and rmtree could collide with its own
            # clone/rmtree) the next time it writes a status update. Marking
            # the job cancelled makes _run_indexing's own guard discard that
            # write instead, the same way an explicit cancel does.
            with self._lock:
                job_id = self._index_jobs.get(repository_id)
                if job_id is not None:
                    self._cancelled_jobs.add(job_id)
        self._store.delete(repository_id)
        self._repositories.pop(repository_id, None)
        self._index_refs.pop(repository_id, None)
        self._index_errors.pop(repository_id, None)
        self._index_jobs.pop(repository_id, None)
        self._job_history.pop(repository_id, None)
        self._snapshots.pop(repository_id, None)
        clone_root = self._storage_root / str(repository_id)
        if clone_root.exists():
            shutil.rmtree(clone_root, onerror=clear_readonly_and_retry)
        logger.info("repository deleted", extra={"repository_id": str(repository_id)})

    def cleanup_orphaned_clones(self) -> tuple[str, ...]:
        """Removes clone directories under storage_root that don't belong
        to any known repository - e.g. left behind by a crash between a
        successful clone and the database write that would have recorded
        it. Returns the names of the directories removed.

        Retention policy: a repository's clone and database record are
        deleted together, immediately, via delete() - there is no
        separate expiry for a repository a user hasn't explicitly
        deleted, including one left in "failed" status, since this is an
        interactive local tool where a failed job is often something the
        user wants to inspect or retry rather than have silently cleaned
        up. This method only clears genuinely orphaned directories that
        no repository record points to at all.
        """
        if not self._storage_root.is_dir():
            return ()
        known_ids = {str(repository_id) for repository_id in self._repositories}
        removed: list[str] = []
        for entry in self._storage_root.iterdir():
            if not entry.is_dir() or entry.name in known_ids:
                continue
            shutil.rmtree(entry, onerror=clear_readonly_and_retry)
            removed.append(entry.name)
            logger.info("removed orphaned clone directory", extra={"directory": entry.name})
        return tuple(removed)

    def start_indexing(
        self,
        repository_id: UUID,
        ref: str,
        include_patterns: tuple[str, ...] = (),
        exclude_patterns: tuple[str, ...] = (),
    ) -> IndexStatus:
        repository = self.get(repository_id)
        if repository.status in (RepositoryStatus.QUEUED, RepositoryStatus.INDEXING):
            raise IndexingInProgressError(
                f"Repository {repository_id} is already {repository.status.value}"
            )
        job_id = uuid4()
        indexing_repository = repository.model_copy(update={"status": RepositoryStatus.QUEUED})
        self._repositories[repository_id] = indexing_repository
        self._index_refs[repository_id] = ref
        self._index_jobs[repository_id] = job_id
        self._index_errors.pop(repository_id, None)
        self._store.save(indexing_repository, ref, job_id=job_id)
        history = self._job_history.setdefault(repository_id, [])
        new_record = IndexJobRecord(
            job_id=job_id,
            ref=ref,
            status=RepositoryStatus.QUEUED,
            started_at=datetime.now(timezone.utc),
        )
        history.append(new_record)
        del history[:-_MAX_JOB_HISTORY]
        self._store.save_job(repository_id, new_record)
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

    def cancel_indexing(self, repository_id: UUID) -> IndexStatus:
        repository = self.get(repository_id)
        if repository.status not in (RepositoryStatus.QUEUED, RepositoryStatus.INDEXING):
            raise NoActiveIndexingJobError(
                f"Repository {repository_id} has no active indexing job to cancel"
            )
        with self._lock:
            job_id = self._index_jobs.get(repository_id)
            if job_id is not None:
                self._cancelled_jobs.add(job_id)
            error = "Cancelled by user"
            self._index_errors[repository_id] = error
            cancelled = repository.model_copy(update={"status": RepositoryStatus.FAILED})
            self._repositories[repository_id] = cancelled
            ref = self._index_refs.get(repository_id)
            self._store.save(cancelled, ref, error, job_id)
            if job_id is not None:
                self._set_job_status(
                    repository_id, job_id, RepositoryStatus.FAILED, error=error, finished=True
                )
        logger.info(
            "indexing cancelled",
            extra={"repository_id": str(repository_id), "job_id": str(job_id)},
        )
        return IndexStatus(
            repository_id=repository_id,
            job_id=job_id,
            status=RepositoryStatus.FAILED,
            ref=ref,
            error=error,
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
            if self._was_cancelled(job_id):
                return
            self._repositories[repository.id] = repository.model_copy(
                update={"status": RepositoryStatus.INDEXING}
            )
            self._store.save(self._repositories[repository.id], ref, job_id=job_id)
            self._set_job_status(repository.id, job_id, RepositoryStatus.INDEXING)
        try:
            snapshot = self._indexer.index(
                repository.id,
                str(repository.source_url),
                ref,
                include_patterns,
                exclude_patterns,
                previous_snapshot=self._snapshots.get(repository.id),
            )
        except Exception as error:  # noqa: BLE001 - any failure here must still mark the job
            # failed rather than leave it stuck in "indexing" forever: this
            # runs on a background thread whose return value nobody awaits,
            # so an uncaught exception would otherwise vanish silently.
            with self._lock:
                if self._was_cancelled(job_id):
                    return
                self._index_errors[repository.id] = str(error)
                failed = repository.model_copy(update={"status": RepositoryStatus.FAILED})
                self._repositories[repository.id] = failed
                self._store.save(failed, ref, str(error), job_id)
                self._set_job_status(
                    repository.id, job_id, RepositoryStatus.FAILED, error=str(error), finished=True
                )
            logger.warning(
                "indexing failed",
                extra={"repository_id": str(repository.id), "job_id": str(job_id), "error": str(error)},
                exc_info=error,
            )
            return
        with self._lock:
            if self._was_cancelled(job_id):
                return
            self._snapshots[repository.id] = snapshot
            ready = repository.model_copy(update={"status": RepositoryStatus.READY})
            self._repositories[repository.id] = ready
            self._store.save(ready, ref, job_id=job_id)
            self._set_job_status(repository.id, job_id, RepositoryStatus.READY, finished=True)
        logger.info(
            "indexing completed",
            extra={"repository_id": str(repository.id), "job_id": str(job_id)},
        )

    def _was_cancelled(self, job_id: UUID) -> bool:
        """Checks and clears a job's cancellation flag in one step. Must be
        called while holding self._lock. set.discard() is silent either way,
        so membership has to be checked before removing it."""
        if job_id in self._cancelled_jobs:
            self._cancelled_jobs.discard(job_id)
            return True
        return False

    def _set_job_status(
        self,
        repository_id: UUID,
        job_id: UUID,
        status: RepositoryStatus,
        error: str | None = None,
        finished: bool = False,
    ) -> None:
        """Updates the job-history record in place. Must be called while
        holding self._lock."""
        for index, record in enumerate(self._job_history.get(repository_id, [])):
            if record.job_id == job_id:
                updated = record.model_copy(
                    update={
                        "status": status,
                        "error": error,
                        "finished_at": datetime.now(timezone.utc) if finished else None,
                    }
                )
                self._job_history[repository_id][index] = updated
                self._store.save_job(repository_id, updated)
                break

    def index_status(self, repository_id: UUID) -> IndexStatus:
        repository = self.get(repository_id)
        return IndexStatus(
            repository_id=repository_id,
            status=repository.status,
            job_id=self._index_jobs.get(repository_id),
            ref=self._index_refs.get(repository_id),
            error=self._index_errors.get(repository_id),
        )

    def job_history(self, repository_id: UUID) -> tuple[IndexJobRecord, ...]:
        self.get(repository_id)
        records = self._job_history.get(repository_id, [])
        return tuple(sorted(records, key=lambda record: record.started_at, reverse=True))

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
