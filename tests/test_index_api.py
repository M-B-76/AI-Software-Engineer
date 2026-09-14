from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app


client = TestClient(app)


def test_index_endpoint_queues_selected_ref() -> None:
    created = client.post(
        "/repositories",
        json={
            "name": "index-example",
            "source_url": "https://github.com/example/index-example",
        },
    )

    response = client.post(
        f"/repositories/{created.json()['id']}/index",
        json={"ref": "develop"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    assert response.json()["ref"] == "develop"
