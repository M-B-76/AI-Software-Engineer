from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app

client = TestClient(app)


def test_repository_index_queues_unreachable_source() -> None:
    created = client.post(
        "/repositories",
        json={"name": "example", "source_url": "https://github.com/example/repo"},
    )

    assert created.status_code == 201
    repository = created.json()
    assert repository["name"] == "example"
    assert repository["status"] == "registered"

    indexed = client.post(
        f"/repositories/{repository['id']}/index",
        json={"ref": "main"},
    )

    assert indexed.status_code == 202
    assert indexed.json()["status"] == "queued"
    assert indexed.json()["ref"] == "main"
    assert indexed.json()["job_id"]


def test_repository_index_rejects_a_concurrent_second_request() -> None:
    created = client.post(
        "/repositories",
        json={"name": "concurrent-example", "source_url": "https://github.com/example/repo"},
    )
    repository_id = created.json()["id"]

    first = client.post(f"/repositories/{repository_id}/index", json={"ref": "main"})
    assert first.status_code == 202

    second = client.post(f"/repositories/{repository_id}/index", json={"ref": "main"})

    assert second.status_code == 409


def test_cancel_indexing_marks_the_job_failed_and_frees_the_repository() -> None:
    created = client.post(
        "/repositories",
        json={"name": "cancel-example", "source_url": "https://github.com/example/repo"},
    )
    repository_id = created.json()["id"]
    client.post(f"/repositories/{repository_id}/index", json={"ref": "main"})

    cancelled = client.delete(f"/repositories/{repository_id}/index")

    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "failed"
    assert cancelled.json()["error"] == "Cancelled by user"
    assert client.get(f"/repositories/{repository_id}/index").json()["status"] == "failed"

    # The repository is no longer "in progress", so a new index request
    # must be accepted immediately rather than hitting the 409 guard.
    retried = client.post(f"/repositories/{repository_id}/index", json={"ref": "main"})
    assert retried.status_code == 202


def test_cancel_indexing_rejects_a_repository_with_no_active_job() -> None:
    created = client.post(
        "/repositories",
        json={"name": "cancel-idle-example", "source_url": "https://github.com/example/repo"},
    )
    repository_id = created.json()["id"]

    response = client.delete(f"/repositories/{repository_id}/index")

    assert response.status_code == 409


def test_unknown_repository_returns_not_found() -> None:
    response = client.get("/repositories/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json() == {"detail": "Repository not found"}
