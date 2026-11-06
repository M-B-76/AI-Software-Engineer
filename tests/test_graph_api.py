from pathlib import Path

from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.snapshot import RepositoryIngestion

client = TestClient(app)


def _create_ready_repository(tmp_path: Path):
    (tmp_path / "service.py").write_text(
        "import pathlib\nclass Service:\n    def run(self):\n        pass\n",
        encoding="utf-8",
    )
    repository = repository_service.create(
        RepositoryCreate(
            name="graph-example",
            source_url="https://github.com/example/graph-example",
        )
    )
    repository_service.attach_snapshot(
        repository.id,
        RepositoryIngestion().ingest(str(repository.id), tmp_path),
    )
    return repository


def test_graph_endpoint_defaults_to_the_repository_root(tmp_path: Path) -> None:
    repository = _create_ready_repository(tmp_path)

    response = client.get(f"/repositories/{repository.id}/graph")

    assert response.status_code == 200
    body = response.json()
    assert body["focus"] == f"repository:{repository.id}"
    kinds = {node["kind"] for node in body["nodes"]}
    assert kinds == {"repository", "file"}


def test_graph_endpoint_expands_with_depth(tmp_path: Path) -> None:
    repository = _create_ready_repository(tmp_path)

    response = client.get(f"/repositories/{repository.id}/graph", params={"depth": 2})

    assert response.status_code == 200
    kinds = {node["kind"] for node in response.json()["nodes"]}
    assert kinds == {"repository", "file", "class", "method", "dependency"}


def test_graph_endpoint_filters_by_entity_kind(tmp_path: Path) -> None:
    repository = _create_ready_repository(tmp_path)

    response = client.get(
        f"/repositories/{repository.id}/graph",
        params={"depth": 2, "entity_kind": ["file", "class"]},
    )

    assert response.status_code == 200
    kinds = {node["kind"] for node in response.json()["nodes"]}
    assert kinds == {"file", "class"}


def test_graph_endpoint_accepts_an_explicit_focus(tmp_path: Path) -> None:
    repository = _create_ready_repository(tmp_path)

    response = client.get(
        f"/repositories/{repository.id}/graph",
        params={"focus": "file:service.py", "depth": 1},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["focus"] == "file:service.py"
    names = {node["name"] for node in body["nodes"]}
    assert "service.py" in names


def test_graph_endpoint_rejects_an_unknown_focus(tmp_path: Path) -> None:
    repository = _create_ready_repository(tmp_path)

    response = client.get(
        f"/repositories/{repository.id}/graph",
        params={"focus": "nonexistent"},
    )

    assert response.status_code == 404


def test_graph_endpoint_truncates_and_flags_a_large_response(tmp_path: Path) -> None:
    # More files than the endpoint's node cap, all directly connected to
    # the repository root at depth 1 - large_repositories/fastapi showed
    # this is a real shape, not just a theoretical one: 3235 files
    # returned 1224 nodes at the default depth before this was added.
    for index in range(250):
        (tmp_path / f"module_{index}.py").write_text(f"class Service_{index}:\n    pass\n", encoding="utf-8")
    repository = repository_service.create(
        RepositoryCreate(name="graph-large-example", source_url="https://github.com/example/graph-large")
    )
    repository_service.attach_snapshot(
        repository.id, RepositoryIngestion().ingest(str(repository.id), tmp_path)
    )

    response = client.get(f"/repositories/{repository.id}/graph")

    assert response.status_code == 200
    body = response.json()
    assert body["truncated"] is True
    assert len(body["nodes"]) <= 200


def test_graph_endpoint_returns_not_found_without_snapshot() -> None:
    response = client.get("/repositories/00000000-0000-0000-0000-000000000000/graph")

    assert response.status_code == 404
    assert response.json() == {"detail": "Repository snapshot not found"}
