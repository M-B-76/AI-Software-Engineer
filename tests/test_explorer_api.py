from pathlib import Path

from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.snapshot import RepositoryIngestion

client = TestClient(app)


def test_explorer_lists_files_symbols_and_dependencies(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "from pathlib import Path\nfrom .helpers import helper\n\n"
        "class Service:\n    def run(self):\n        return Path('.')\n",
        encoding="utf-8",
    )
    (tmp_path / "helpers.py").write_text("def helper():\n    return 1\n", encoding="utf-8")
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
    assert {item["path"] for item in files.json()} == {"service.py", "helpers.py"}
    assert any(item["qualified_name"] == "Service" for item in symbols.json())
    assert any(item["qualified_name"] == "Service.run" for item in symbols.json())

    dependency_list = dependencies.json()
    assert any(item["target"] == "pathlib:Path" and item["resolved_path"] is None for item in dependency_list)
    assert any(
        item["target"] == ".helpers:helper" and item["resolved_path"] == "helpers.py"
        for item in dependency_list
    )


def test_explorer_reports_repository_stats_and_parse_failures(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return 1\n", encoding="utf-8"
    )
    (tmp_path / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    repository = repository_service.create(
        RepositoryCreate(
            name="stats-example",
            source_url="https://github.com/example/stats-example",
        )
    )
    repository_service.attach_snapshot(
        repository.id,
        RepositoryIngestion().ingest(str(repository.id), tmp_path),
    )

    response = client.get(f"/repositories/{repository.id}/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["file_count"] == 2
    assert body["symbol_count"] == 2
    assert body["languages"] == {"python": 2}
    assert len(body["parse_failures"]) == 1
    assert body["parse_failures"][0]["path"] == "broken.py"
    assert body["parse_failures"][0]["reason"]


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
    # A literal "../" in the URL gets collapsed by the HTTP client before
    # the request is even sent, so it never reaches safe_path() and would
    # pass this test regardless of whether the real check works. URL-encode
    # it so it survives transport and actually exercises the rejection path -
    # see tests/test_security.py for more traversal payloads.
    traversal = client.get(f"/repositories/{repository.id}/files/..%2Fsecret.txt")

    assert response.status_code == 200
    assert response.json()["content"] == "# Example\n"
    assert traversal.status_code == 400
    assert traversal.json() == {"detail": "Invalid file path"}
