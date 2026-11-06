from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_software_engineer.repositories.models import (
    IndexJobRecord,
    RepositoryCreate,
    RepositoryStatus,
)
from ai_software_engineer.repositories.service import RepositoryService
from ai_software_engineer.repositories.snapshot import RepositoryIngestion


def test_service_rehydrates_ready_snapshot_from_clone_directory(tmp_path: Path) -> None:
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"
    repository_root = storage_root / "repository-id"
    repository_root.mkdir(parents=True)
    (repository_root / "service.py").write_text(
        "class Service:\n    pass\n",
        encoding="utf-8",
    )

    first = RepositoryService(storage_root, database_path)
    repository = first.create(
        RepositoryCreate(
            name="example",
            source_url="https://github.com/example/repository",
        )
    )
    renamed_root = storage_root / str(repository.id)
    repository_root.rename(renamed_root)
    snapshot = RepositoryIngestion().ingest(str(repository.id), renamed_root)
    first.attach_snapshot(repository.id, snapshot)
    ready = repository.model_copy(update={"status": RepositoryStatus.READY})
    first._repositories[repository.id] = ready
    first._store.save(ready, "main")

    second = RepositoryService(storage_root, database_path)

    assert second.snapshot(repository.id).index.symbols.find("Service")


def test_service_marks_interrupted_jobs_as_failed_on_restart(tmp_path: Path) -> None:
    # A repository left in "indexing" means the process running that job is
    # gone - nothing will ever resume it, so startup must not leave it
    # showing a permanently stale "indexing" status.
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"

    first = RepositoryService(storage_root, database_path)
    repository = first.create(
        RepositoryCreate(
            name="example",
            source_url="https://github.com/example/repository",
        )
    )
    indexing = repository.model_copy(update={"status": RepositoryStatus.INDEXING})
    first._repositories[repository.id] = indexing
    first._store.save(indexing, "main")

    second = RepositoryService(storage_root, database_path)

    recovered = second.get(repository.id)
    assert recovered.status == RepositoryStatus.FAILED
    assert second.index_status(repository.id).error == "Indexing was interrupted by a service restart"


def test_job_history_survives_a_service_restart(tmp_path: Path) -> None:
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"

    first = RepositoryService(storage_root, database_path)
    repository = first.create(
        RepositoryCreate(name="example", source_url="https://github.com/example/repository")
    )
    first.start_indexing(repository.id, "main")
    first._executor.shutdown(wait=True)

    first_history = first.job_history(repository.id)
    assert len(first_history) == 1
    assert first_history[0].status == RepositoryStatus.FAILED

    second = RepositoryService(storage_root, database_path)

    second_history = second.job_history(repository.id)
    assert second_history == first_history


def test_interrupted_jobs_history_record_is_marked_failed_on_restart(tmp_path: Path) -> None:
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"

    first = RepositoryService(storage_root, database_path)
    repository = first.create(
        RepositoryCreate(name="example", source_url="https://github.com/example/repository")
    )
    job_id = uuid4()
    indexing = repository.model_copy(update={"status": RepositoryStatus.INDEXING})
    first._repositories[repository.id] = indexing
    first._store.save(indexing, "main", job_id=job_id)
    # Simulates a crash mid-job: the history row was written when the job
    # started, but the process died before it could ever be marked finished.
    first._store.save_job(
        repository.id,
        IndexJobRecord(
            job_id=job_id,
            ref="main",
            status=RepositoryStatus.INDEXING,
            started_at=datetime.now(timezone.utc),
        ),
    )

    second = RepositoryService(storage_root, database_path)

    history = second.job_history(repository.id)
    assert len(history) == 1
    assert history[0].status == RepositoryStatus.FAILED
    assert history[0].error == "Indexing was interrupted by a service restart"
    assert history[0].finished_at is not None
