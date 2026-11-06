from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.service import RepositoryService

client = TestClient(app)


def test_cleanup_removes_a_clone_directory_with_no_matching_repository(tmp_path: Path) -> None:
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"
    service = RepositoryService(storage_root, database_path)

    repository = service.create(
        RepositoryCreate(name="example", source_url="https://github.com/example/repository")
    )
    known_clone = storage_root / str(repository.id)
    known_clone.mkdir(parents=True)
    orphaned_id = uuid4()
    orphaned_clone = storage_root / str(orphaned_id)
    orphaned_clone.mkdir(parents=True)

    removed = service.cleanup_orphaned_clones()

    assert removed == (str(orphaned_id),)
    assert not orphaned_clone.exists()
    assert known_clone.exists()


def test_cleanup_is_a_no_op_when_there_are_no_orphans(tmp_path: Path) -> None:
    storage_root = tmp_path / "repositories"
    database_path = tmp_path / "repositories.sqlite3"
    service = RepositoryService(storage_root, database_path)

    assert service.cleanup_orphaned_clones() == ()


def test_cleanup_endpoint_removes_orphaned_clones_via_the_api() -> None:
    from ai_software_engineer.api.repositories import repository_service

    orphaned_id = uuid4()
    orphaned_clone = repository_service._storage_root / str(orphaned_id)
    orphaned_clone.mkdir(parents=True, exist_ok=True)

    response = client.post("/maintenance/cleanup-orphaned-clones")

    assert response.status_code == 200
    assert str(orphaned_id) in response.json()["removed"]
    assert not orphaned_clone.exists()
