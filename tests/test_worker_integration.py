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

from ai_software_engineer.repositories.worker import RepositoryIndexer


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
