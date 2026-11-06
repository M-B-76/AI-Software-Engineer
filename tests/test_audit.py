import logging
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.audit import audit_log
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.snapshot import RepositoryIngestion

client = TestClient(app)


def test_audit_log_includes_action_repository_and_client_ip(caplog: pytest.LogCaptureFixture) -> None:
    repository_id = uuid4()

    with caplog.at_level(logging.INFO, logger="audit"):
        audit_log("repository.delete", repository_id, request=None, extra_detail="x")

    record = next(r for r in caplog.records if r.name == "audit")
    assert record.action == "repository.delete"
    assert record.repository_id == str(repository_id)
    assert record.audit is True
    assert record.client_ip is None
    assert record.extra_detail == "x"


def test_deleting_a_repository_emits_an_audit_log_entry(caplog: pytest.LogCaptureFixture) -> None:
    repository = repository_service.create(
        RepositoryCreate(name="audit-example", source_url="https://github.com/example/audit-example")
    )

    with caplog.at_level(logging.INFO, logger="audit"):
        response = client.delete(f"/repositories/{repository.id}")

    assert response.status_code == 204
    record = next(r for r in caplog.records if r.name == "audit")
    assert record.action == "repository.delete"
    assert record.repository_id == str(repository.id)
    assert record.client_ip == "testclient"


def test_reading_a_file_emits_an_audit_log_entry_with_the_path(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "service.py").write_text("class Service:\n    pass\n", encoding="utf-8")
    repository = repository_service.create(
        RepositoryCreate(name="audit-read-example", source_url="https://github.com/example/audit-read-example")
    )
    repository_service.attach_snapshot(
        repository.id, RepositoryIngestion().ingest(str(repository.id), tmp_path)
    )

    with caplog.at_level(logging.INFO, logger="audit"):
        response = client.get(f"/repositories/{repository.id}/files/service.py")

    assert response.status_code == 200
    record = next(r for r in caplog.records if r.name == "audit")
    assert record.action == "repository.file.read"
    assert record.path == "service.py"
