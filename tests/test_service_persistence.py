from pathlib import Path

from ai_software_engineer.repositories.models import RepositoryCreate, RepositoryStatus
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
