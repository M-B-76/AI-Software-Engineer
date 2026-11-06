import stat
from pathlib import Path

from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate

client = TestClient(app)


def test_delete_repository_removes_metadata_and_clone(tmp_path: Path) -> None:
    repository = repository_service.create(
        RepositoryCreate(
            name="delete-example",
            source_url="https://github.com/example/delete-example",
        )
    )
    clone_root = repository_service._storage_root / str(repository.id)
    clone_root.mkdir(parents=True, exist_ok=True)
    (clone_root / "marker.txt").write_text("clone", encoding="utf-8")

    response = client.delete(f"/repositories/{repository.id}")

    assert response.status_code == 204
    assert client.get(f"/repositories/{repository.id}").status_code == 404
    assert not clone_root.exists()


def test_delete_repository_removes_read_only_files(tmp_path: Path) -> None:
    # git marks packed object files read-only, which makes plain shutil.rmtree
    # raise PermissionError on Windows.
    repository = repository_service.create(
        RepositoryCreate(
            name="delete-readonly-example",
            source_url="https://github.com/example/delete-readonly-example",
        )
    )
    clone_root = repository_service._storage_root / str(repository.id)
    clone_root.mkdir(parents=True, exist_ok=True)
    readonly_file = clone_root / "packed.idx"
    readonly_file.write_text("packed", encoding="utf-8")
    readonly_file.chmod(stat.S_IREAD)

    response = client.delete(f"/repositories/{repository.id}")

    assert response.status_code == 204
    assert not clone_root.exists()
