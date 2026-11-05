from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.snapshot import RepositoryIngestion

client = TestClient(app)


def _create_ready_repository(tmp_path: Path):
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    repository = repository_service.create(
        RepositoryCreate(
            name="chat-example",
            source_url="https://github.com/example/chat-example",
        )
    )
    repository_service.attach_snapshot(
        repository.id,
        RepositoryIngestion().ingest(str(repository.id), tmp_path),
    )
    return repository


def test_ask_endpoint_returns_grounded_answer_with_citations(tmp_path: Path, monkeypatch) -> None:
    repository = _create_ready_repository(tmp_path)

    def fake_post(url, json, timeout):
        return httpx.Response(
            200,
            json={"message": {"content": "Service.run returns True [1]."}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    response = client.post(
        f"/repositories/{repository.id}/ask",
        json={"message": "Find the Service run method"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Service.run returns True [1]."
    assert body["citations"]
    assert body["citations"][0]["path"] == "service.py"


def test_ask_endpoint_forwards_conversation_history_to_the_model(
    tmp_path: Path, monkeypatch
) -> None:
    repository = _create_ready_repository(tmp_path)
    captured = {}

    def fake_post(url, json, timeout):
        captured["prompt"] = json["messages"][1]["content"]
        return httpx.Response(
            200,
            json={"message": {"content": "It returns True."}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    response = client.post(
        f"/repositories/{repository.id}/ask",
        json={
            "message": "What does it return?",
            "history": [
                {"role": "user", "content": "What does the Service class do?"},
                {"role": "assistant", "content": "It runs a method."},
            ],
        },
    )

    assert response.status_code == 200
    assert "What does the Service class do?" in captured["prompt"]
    assert "It runs a method." in captured["prompt"]


def test_ask_endpoint_returns_not_found_without_snapshot() -> None:
    response = client.post(
        "/repositories/00000000-0000-0000-0000-000000000000/ask",
        json={"message": "Find the Service run method"},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Repository snapshot not found"}


def test_ask_endpoint_reports_unreachable_provider_as_bad_gateway(
    tmp_path: Path, monkeypatch
) -> None:
    repository = _create_ready_repository(tmp_path)

    def fake_post(url, json, timeout):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "post", fake_post)

    response = client.post(
        f"/repositories/{repository.id}/ask",
        json={"message": "Find the Service run method"},
    )

    assert response.status_code == 502
