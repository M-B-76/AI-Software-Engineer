from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app


client = TestClient(app)


def test_repository_can_be_registered_and_index_queued() -> None:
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

    assert indexed.status_code == 200
    assert indexed.json()["status"] == "queued"
    assert indexed.json()["ref"] == "main"


def test_unknown_repository_returns_not_found() -> None:
    response = client.get("/repositories/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json() == {"detail": "Repository not found"}
