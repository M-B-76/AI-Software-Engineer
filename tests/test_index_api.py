import time

from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app


client = TestClient(app)


def test_index_endpoint_reports_clone_failure() -> None:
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

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert response.json()["job_id"]
    for _ in range(30):
        status = client.get(f"/repositories/{created.json()['id']}/index").json()
        if status["status"] == "failed":
            break
        time.sleep(0.1)
    assert status["ref"] == "develop"
    assert status["error"]
