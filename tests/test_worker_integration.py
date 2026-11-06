"""Integration tests for the real repository-indexing pipeline.

Unlike tests/test_worker.py, which only exercises clone *failures* against
unreachable URLs, these tests clone and index a real local git repository
through the actual `git` subprocess calls (clone, ls-remote) RepositoryIndexer
uses in production - without touching the network, so they're fast and safe
to run in CI.
"""

import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from ai_software_engineer.repositories.worker import IndexingError, RepositoryIndexer


def _init_local_repository(root: Path) -> Path:
    """Creates a local git repository with one committed Python file and
    returns its path, ready to be used as a clone source via a file:// URL."""
    origin = root / "origin"
    origin.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(origin)], check=True, capture_output=True)
    (origin / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(origin), "add", "service.py"], check=True, capture_output=True)
    subprocess.run(
        [
            "git", "-C", str(origin),
            "-c", "user.email=test@example.com",
            "-c", "user.name=Test",
            "commit", "-m", "initial commit",
        ],
        check=True,
        capture_output=True,
    )
    return origin


def test_indexer_clones_and_ingests_a_real_local_repository(tmp_path: Path) -> None:
    origin = _init_local_repository(tmp_path)
    indexer = RepositoryIndexer(tmp_path / "repositories")
    repository_id = uuid4()

    snapshot = indexer.index(repository_id, origin.as_uri(), "main")

    assert [file.path for file in snapshot.parsed_files] == [Path("service.py")]
    assert snapshot.index.symbols.find("Service.run")


def test_indexer_resolves_the_default_branch_via_ls_remote(tmp_path: Path) -> None:
    origin = _init_local_repository(tmp_path)
    indexer = RepositoryIndexer(tmp_path / "repositories")
    repository_id = uuid4()

    snapshot = indexer.index(repository_id, origin.as_uri(), "default")

    assert [file.path for file in snapshot.parsed_files] == [Path("service.py")]


def test_indexer_reuses_unchanged_files_on_reindex(tmp_path: Path) -> None:
    origin = _init_local_repository(tmp_path)
    indexer = RepositoryIndexer(tmp_path / "repositories")
    repository_id = uuid4()

    first = indexer.index(repository_id, origin.as_uri(), "main")
    second = indexer.index(repository_id, origin.as_uri(), "main", previous_snapshot=first)

    assert second.parsed_files[0] is first.parsed_files[0]


def test_indexer_rejects_a_clone_over_the_size_limit(tmp_path: Path) -> None:
    origin = _init_local_repository(tmp_path)
    destination_root = tmp_path / "repositories"
    # The committed file is well over 100 bytes, so a 100-byte limit is
    # guaranteed to trip without needing a multi-megabyte fixture.
    indexer = RepositoryIndexer(destination_root, max_clone_bytes=100)
    repository_id = uuid4()

    with pytest.raises(IndexingError, match="too large"):
        indexer.index(repository_id, origin.as_uri(), "main")

    assert not (destination_root / str(repository_id)).exists()
