import shutil
import subprocess
from pathlib import Path
from uuid import UUID

from .fs_utils import clear_readonly_and_retry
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
        include_patterns: tuple[str, ...] = (),
        exclude_patterns: tuple[str, ...] = (),
    ) -> RepositorySnapshot:
        destination = self._storage_root / str(repository_id)
        self._storage_root.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            shutil.rmtree(destination, onerror=clear_readonly_and_retry)
        branch = self._resolve_ref(source_url, ref)
        try:
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    "--branch",
                    branch,
                    source_url,
                    str(destination),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=300,
            )
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            if isinstance(error, subprocess.CalledProcessError):
                detail = error.stderr.strip() or error.stdout.strip()
            else:
                detail = str(error)
            raise IndexingError(f"Could not clone repository: {detail}") from error
        return self._ingestion.ingest(str(repository_id), destination, include_patterns, exclude_patterns)

    def _resolve_ref(self, source_url: str, ref: str) -> str:
        if ref != "default":
            return ref
        try:
            result = subprocess.run(
                ["git", "ls-remote", "--symref", source_url, "HEAD"],
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise IndexingError(f"Could not determine default branch: {error}") from error
        for line in result.stdout.splitlines():
            if line.startswith("ref: refs/heads/") and line.endswith("\tHEAD"):
                return line.removeprefix("ref: refs/heads/").split("\t", 1)[0]
        raise IndexingError("Could not determine default branch from remote HEAD")
