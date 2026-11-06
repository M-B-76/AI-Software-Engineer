from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_software_engineer.repositories.models import IndexJobRecord, Repository, RepositoryStatus
from ai_software_engineer.repositories.store import RepositoryStore


def test_repository_store_persists_metadata_and_status(tmp_path: Path) -> None:
    store = RepositoryStore(tmp_path / "repositories.sqlite3")
    repository = Repository(
        id=uuid4(),
        name="example",
        source_url="https://github.com/example/repository",
    )

    store.save(repository, ref="main")
    loaded = store.get(repository.id)

    assert loaded is not None
    assert loaded[0] == repository
    assert loaded[1:] == ("main", None, None)


def test_repository_store_persists_and_updates_job_records(tmp_path: Path) -> None:
    store = RepositoryStore(tmp_path / "repositories.sqlite3")
    repository_id = uuid4()
    record = IndexJobRecord(
        job_id=uuid4(),
        ref="main",
        status=RepositoryStatus.QUEUED,
        started_at=datetime.now(timezone.utc),
    )

    store.save_job(repository_id, record)
    assert store.list_jobs(repository_id) == (record,)

    finished = record.model_copy(
        update={"status": RepositoryStatus.READY, "finished_at": datetime.now(timezone.utc)}
    )
    store.save_job(repository_id, finished)

    assert store.list_jobs(repository_id) == (finished,)


def test_repository_store_caps_job_history_per_repository(tmp_path: Path) -> None:
    store = RepositoryStore(tmp_path / "repositories.sqlite3")
    repository_id = uuid4()

    for _ in range(25):
        store.save_job(
            repository_id,
            IndexJobRecord(
                job_id=uuid4(),
                ref="main",
                status=RepositoryStatus.READY,
                started_at=datetime.now(timezone.utc),
            ),
        )

    assert len(store.list_jobs(repository_id)) == 20


def test_repository_store_deletes_jobs_when_the_repository_is_deleted(tmp_path: Path) -> None:
    store = RepositoryStore(tmp_path / "repositories.sqlite3")
    repository = Repository(
        id=uuid4(), name="example", source_url="https://github.com/example/repository"
    )
    store.save(repository)
    store.save_job(
        repository.id,
        IndexJobRecord(
            job_id=uuid4(), ref="main", status=RepositoryStatus.READY, started_at=datetime.now(timezone.utc)
        ),
    )

    store.delete(repository.id)

    assert store.list_jobs(repository.id) == ()
