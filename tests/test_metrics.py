from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate

client = TestClient(app)


def test_metrics_reports_repository_counts_by_status() -> None:
    before = client.get("/metrics").json()

    repository_service.create(
        RepositoryCreate(name="metrics-example", source_url="https://github.com/example/metrics-example")
    )

    after = client.get("/metrics").json()

    assert after["repositories_total"] == before["repositories_total"] + 1
    assert after["repositories_by_status"]["registered"] >= 1
    assert "retriever_cache_size" in after
    assert "active_indexing_jobs" in after


def test_metrics_counts_active_indexing_jobs() -> None:
    created = client.post(
        "/repositories",
        json={"name": "metrics-active-example", "source_url": "https://github.com/example/repo"},
    )
    repository_id = created.json()["id"]

    before = client.get("/metrics").json()["active_indexing_jobs"]
    client.post(f"/repositories/{repository_id}/index", json={"ref": "main"})
    after = client.get("/metrics").json()["active_indexing_jobs"]

    assert after == before + 1
