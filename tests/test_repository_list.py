from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app


client = TestClient(app)


def test_repository_list_returns_registered_repositories() -> None:
    created = client.post(
        "/repositories",
        json={
            "name": "list-example",
            "source_url": "https://github.com/example/list-example",
        },
    )

    response = client.get("/repositories")

    assert response.status_code == 200
    assert any(item["id"] == created.json()["id"] for item in response.json())
