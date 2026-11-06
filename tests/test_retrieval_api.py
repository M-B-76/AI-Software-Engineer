from pathlib import Path

from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.snapshot import RepositoryIngestion

client = TestClient(app)


def test_query_endpoint_returns_grounded_evidence(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    repository = repository_service.create(
        RepositoryCreate(
            name="query-example",
            source_url="https://github.com/example/query-example",
        )
    )
    repository_service.attach_snapshot(
        repository.id,
        RepositoryIngestion().ingest(str(repository.id), tmp_path),
    )

    response = client.post(
        f"/repositories/{repository.id}/query",
        json={"query": "Service run", "limit": 5},
    )

    assert response.status_code == 200
    evidence = response.json()["evidence"]
    assert evidence
    assert evidence[0]["path"] == "service.py"
    assert evidence[0]["symbol"] in {"Service", "Service.run"}
    assert evidence[0]["start_line"] >= 1


def test_query_endpoint_applies_path_prefix_filter(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n", encoding="utf-8"
    )
    (tmp_path / "b" / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n", encoding="utf-8"
    )
    repository = repository_service.create(
        RepositoryCreate(
            name="query-filter-example",
            source_url="https://github.com/example/query-filter-example",
        )
    )
    repository_service.attach_snapshot(
        repository.id,
        RepositoryIngestion().ingest(str(repository.id), tmp_path),
    )

    response = client.post(
        f"/repositories/{repository.id}/query",
        json={"query": "Service run", "limit": 10, "path_prefix": "a/"},
    )

    assert response.status_code == 200
    evidence = response.json()["evidence"]
    assert evidence
    assert all(item["path"].startswith("a/") for item in evidence)


def test_query_endpoint_returns_not_found_without_snapshot() -> None:
    response = client.post(
        "/repositories/00000000-0000-0000-0000-000000000000/query",
        json={"query": "Service"},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Repository snapshot not found"}
