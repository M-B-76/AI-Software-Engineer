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
