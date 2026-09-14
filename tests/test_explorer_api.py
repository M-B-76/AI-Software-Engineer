from pathlib import Path

from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.snapshot import RepositoryIngestion


client = TestClient(app)


def test_explorer_lists_files_symbols_and_dependencies(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "from pathlib import Path\n\nclass Service:\n    def run(self):\n        return Path('.')\n",
        encoding="utf-8",
    )
    repository = repository_service.create(
        RepositoryCreate(
            name="explorer-example",
            source_url="https://github.com/example/explorer-example",
        )
    )
    repository_service.attach_snapshot(
        repository.id,
        RepositoryIngestion().ingest(str(repository.id), tmp_path),
    )

    files = client.get(f"/repositories/{repository.id}/files")
    symbols = client.get(f"/repositories/{repository.id}/symbols")
    dependencies = client.get(f"/repositories/{repository.id}/dependencies")

    assert files.status_code == 200
    assert files.json()[0]["path"] == "service.py"
    assert symbols.json()[0]["qualified_name"] == "Service"
    assert any(item["qualified_name"] == "Service.run" for item in symbols.json())
    assert dependencies.json()[0]["target"] == "pathlib:Path"


def test_explorer_reads_files_and_rejects_traversal(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Example\n", encoding="utf-8")
    repository = repository_service.create(
        RepositoryCreate(
            name="explorer-files",
            source_url="https://github.com/example/explorer-files",
        )
    )
    repository_service.attach_snapshot(
        repository.id,
        RepositoryIngestion().ingest(str(repository.id), tmp_path),
    )

    response = client.get(f"/repositories/{repository.id}/files/README.md")
    traversal = client.get(f"/repositories/{repository.id}/files/../secret.txt")

    assert response.status_code == 200
    assert response.json()["content"] == "# Example\n"
    assert traversal.status_code in {400, 404}
