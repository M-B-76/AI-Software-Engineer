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


def test_job_history_records_each_indexing_attempt() -> None:
    created = client.post(
        "/repositories",
        json={
            "name": "job-history-example",
            "source_url": "https://github.com/example/job-history-example",
        },
    )
    repository_id = created.json()["id"]

    first = client.post(f"/repositories/{repository_id}/index", json={"ref": "develop"})
    first_job_id = first.json()["job_id"]
    for _ in range(30):
        if client.get(f"/repositories/{repository_id}/index").json()["status"] == "failed":
            break
        time.sleep(0.1)

    second = client.post(f"/repositories/{repository_id}/index", json={"ref": "main"})
    second_job_id = second.json()["job_id"]
    for _ in range(30):
        if client.get(f"/repositories/{repository_id}/index").json()["status"] == "failed":
            break
        time.sleep(0.1)

    jobs = client.get(f"/repositories/{repository_id}/jobs").json()

    assert len(jobs) == 2
    # Most recent job first.
    assert jobs[0]["job_id"] == second_job_id
    assert jobs[1]["job_id"] == first_job_id
    assert jobs[0]["ref"] == "main"
    assert jobs[1]["ref"] == "develop"
    for job in jobs:
        assert job["status"] == "failed"
        assert job["error"]
        assert job["started_at"]
        assert job["finished_at"]


def test_job_history_returns_not_found_for_unknown_repository() -> None:
    response = client.get("/repositories/00000000-0000-0000-0000-000000000000/jobs")

    assert response.status_code == 404
