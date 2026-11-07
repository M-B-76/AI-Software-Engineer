"""Dedicated security-relevant test coverage, consolidating and extending
protections tested individually elsewhere:
- path traversal in file reads (see also test_explorer_api.py)
- source_url scheme validation (no file://, ftp://, javascript:, etc.)
- rate limiting (see tests/test_rate_limit.py)
- repository size limits (see tests/test_worker_integration.py)
- oversized/undecodable file handling (see tests/test_snapshot.py, test_chunks.py)
- concurrent-indexing and delete-mid-index guards (see tests/test_repositories.py,
  test_indexing_cancellation.py)

This file focuses on what wasn't covered anywhere else: additional path
traversal payload shapes, and source_url scheme rejection.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app
from ai_software_engineer.api.repositories import repository_service
from ai_software_engineer.repositories.models import RepositoryCreate
from ai_software_engineer.repositories.snapshot import RepositoryIngestion

client = TestClient(app)


@pytest.fixture
def repository_with_a_file(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Example\n", encoding="utf-8")
    repository = repository_service.create(
        RepositoryCreate(name="security-example", source_url="https://github.com/example/security-example")
    )
    repository_service.attach_snapshot(
        repository.id, RepositoryIngestion().ingest(str(repository.id), tmp_path)
    )
    return repository


@pytest.mark.parametrize(
    "requested_path",
    [
        "..%2Fsecret.txt",  # URL-encoded parent traversal
        "%2e%2e%2fsecret.txt",  # fully URL-encoded parent traversal
        "a%2f..%2f..%2fsecret.txt",  # nested traversal that only escapes after joining
    ],
)
def test_rejects_various_path_traversal_payloads(repository_with_a_file, requested_path: str) -> None:
    response = client.get(f"/repositories/{repository_with_a_file.id}/files/{requested_path}")

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid file path"}


def test_a_backslash_traversal_payload_cannot_escape_the_repository(repository_with_a_file) -> None:
    # "\" is a path separator to Windows' Path but an ordinary filename
    # character to PurePosixPath (used for the initial traversal check)
    # and to POSIX's own Path - so this one payload legitimately produces
    # a different, platform-dependent status code: on Windows, joining
    # re-splits it into a real ".." component, which the resolve()+
    # relative_to() check then catches (400); on Linux/macOS it's just an
    # oddly-named, nonexistent file, so it 404s instead. Both are safe -
    # neither platform ever reads anything outside the repository.
    response = client.get(f"/repositories/{repository_with_a_file.id}/files/..%5Csecret.txt")

    assert response.status_code in {400, 404}


def test_rejects_an_absolute_path_request(repository_with_a_file) -> None:
    response = client.get(f"/repositories/{repository_with_a_file.id}/files//etc/passwd")

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid file path"}


@pytest.mark.parametrize(
    "source_url",
    [
        "file:///etc/passwd",
        "ftp://example.com/repo",
        "javascript:alert(1)",
        "not-a-url",
    ],
)
def test_rejects_non_http_source_urls(source_url: str) -> None:
    response = client.post(
        "/repositories",
        json={"name": "scheme-test", "source_url": source_url},
    )

    assert response.status_code == 422


def test_accepts_a_well_formed_http_source_url() -> None:
    response = client.post(
        "/repositories",
        json={"name": "scheme-ok-test", "source_url": "https://github.com/example/ok"},
    )

    assert response.status_code == 201
