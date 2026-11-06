"""Tests the race between cancelling an indexing job and that job's
background thread eventually finishing on its own - subprocess.run can't be
preempted from the service layer, so a cancelled job's git clone may keep
running until it completes; its result must be discarded rather than
clobbering the cancellation."""

import threading
from pathlib import Path
from uuid import UUID

import pytest

from ai_software_engineer.repositories.models import RepositoryCreate, RepositoryStatus
from ai_software_engineer.repositories.service import RepositoryNotFoundError, RepositoryService
from ai_software_engineer.repositories.snapshot import RepositoryIngestion


class _BlockingIndexer:
    """Stands in for RepositoryIndexer: blocks inside index() until the test
    releases it, so cancellation can be deterministically applied while a
    job is "mid-clone"."""

    def __init__(self, tmp_path: Path) -> None:
        self._tmp_path = tmp_path
        self.release = threading.Event()
        self.started = threading.Event()

    def index(
        self, repository_id: UUID, source_url: str, ref: str,
        include_patterns=(), exclude_patterns=(), previous_snapshot=None,
    ):
        self.started.set()
        self.release.wait(timeout=5)
        return RepositoryIngestion().ingest(str(repository_id), self._tmp_path)


def test_a_cancelled_jobs_late_completion_does_not_overwrite_the_cancellation(
    tmp_path: Path,
) -> None:
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"
    indexer = _BlockingIndexer(tmp_path)
    service = RepositoryService(storage_root, database_path, indexer=indexer)
    repository = service.create(
        RepositoryCreate(name="example", source_url="https://github.com/example/repository")
    )

    service.start_indexing(repository.id, "main")
    assert indexer.started.wait(timeout=5)
    assert service.index_status(repository.id).status == RepositoryStatus.INDEXING

    cancelled = service.cancel_indexing(repository.id)
    assert cancelled.status == RepositoryStatus.FAILED
    assert cancelled.error == "Cancelled by user"

    # Let the "clone" that was already in flight finish now that it's been
    # cancelled, and give its background thread time to try (and fail) to
    # write a final status.
    indexer.release.set()
    service._executor.shutdown(wait=True)

    final = service.index_status(repository.id)
    assert final.status == RepositoryStatus.FAILED
    assert final.error == "Cancelled by user"
    history = service.job_history(repository.id)
    assert history[0].status == RepositoryStatus.FAILED
    assert history[0].error == "Cancelled by user"


def test_deleting_a_repository_mid_index_does_not_let_it_reappear(
    tmp_path: Path,
) -> None:
    # Without a guard, the still-running background thread would re-insert
    # the repository into the service's in-memory state the next time it
    # writes a status update, even though delete() already removed it.
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"
    indexer = _BlockingIndexer(tmp_path)
    service = RepositoryService(storage_root, database_path, indexer=indexer)
    repository = service.create(
        RepositoryCreate(name="example", source_url="https://github.com/example/repository")
    )

    service.start_indexing(repository.id, "main")
    assert indexer.started.wait(timeout=5)

    service.delete(repository.id)

    indexer.release.set()
    service._executor.shutdown(wait=True)

    with pytest.raises(RepositoryNotFoundError):
        service.get(repository.id)
