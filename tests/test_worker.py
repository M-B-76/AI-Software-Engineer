from pathlib import Path
from uuid import uuid4

import pytest

from ai_software_engineer.repositories.worker import IndexingError, RepositoryIndexer


def test_indexer_surfaces_clone_failures(tmp_path: Path) -> None:
    indexer = RepositoryIndexer(tmp_path / "repositories")

    with pytest.raises(IndexingError, match="Could not clone repository"):
        indexer.index(uuid4(), "https://example.invalid/not-a-repository", "main")
