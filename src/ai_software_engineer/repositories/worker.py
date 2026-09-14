import shutil
import subprocess
from pathlib import Path
from uuid import UUID

from .snapshot import RepositoryIngestion, RepositorySnapshot


class IndexingError(RuntimeError):
    """Raised when a repository cannot be cloned or ingested."""


class RepositoryIndexer:
    def __init__(
        self,
        storage_root: Path,
        ingestion: RepositoryIngestion | None = None,
    ) -> None:
        self._storage_root = storage_root
        self._ingestion = ingestion or RepositoryIngestion()

    def index(
        self,
        repository_id: UUID,
        source_url: str,
        ref: str,
    ) -> RepositorySnapshot:
        destination = self._storage_root / str(repository_id)
        self._storage_root.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            shutil.rmtree(destination)
        try:
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    "--branch",
                    ref,
                    source_url,
                    str(destination),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=300,
            )
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise IndexingError(f"Could not clone repository: {error}") from error
        return self._ingestion.ingest(str(repository_id), destination)
