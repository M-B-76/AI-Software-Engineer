from pathlib import Path
from uuid import uuid4

from ai_software_engineer.repositories.models import Repository
from ai_software_engineer.repositories.store import RepositoryStore


def test_repository_store_persists_metadata_and_status(tmp_path: Path) -> None:
    store = RepositoryStore(tmp_path / "repositories.sqlite3")
    repository = Repository(
        id=uuid4(),
        name="example",
        source_url="https://github.com/example/repository",
    )

    store.save(repository, ref="main")
    loaded = store.get(repository.id)

    assert loaded is not None
    assert loaded[0] == repository
    assert loaded[1:] == ("main", None, None)
