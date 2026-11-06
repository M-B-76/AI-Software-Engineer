import stat
from pathlib import Path
from uuid import uuid4

import pytest

from ai_software_engineer.repositories.worker import IndexingError, RepositoryIndexer


def test_indexer_surfaces_clone_failures(tmp_path: Path) -> None:
    indexer = RepositoryIndexer(tmp_path / "repositories")

    with pytest.raises(IndexingError, match="Could not clone repository"):
        indexer.index(uuid4(), "https://example.invalid/not-a-repository", "main")


def test_indexer_removes_a_read_only_existing_clone_before_reindexing(
    tmp_path: Path,
) -> None:
    # git marks packed object files read-only, which makes plain shutil.rmtree
    # raise PermissionError on Windows when re-indexing an already-cloned
    # repository. That must not surface as an unhandled exception that leaves
    # the job stuck - it should proceed to (and fail at) the actual clone.
    storage_root = tmp_path / "repositories"
    repository_id = uuid4()
    existing_clone = storage_root / str(repository_id)
    existing_clone.mkdir(parents=True)
    readonly_file = existing_clone / "packed.idx"
    readonly_file.write_text("packed", encoding="utf-8")
    readonly_file.chmod(stat.S_IREAD)

    indexer = RepositoryIndexer(storage_root)

    with pytest.raises(IndexingError, match="Could not clone repository"):
        indexer.index(repository_id, "https://example.invalid/not-a-repository", "main")

    assert not existing_clone.exists()
