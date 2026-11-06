import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import UUID

from .models import IndexJobRecord, Repository, RepositoryStatus

# Caps how many job rows are kept per repository, mirroring the in-memory
# history cap in service.py - without this, a repository re-indexed often
# over a long period would grow its job history without limit.
_MAX_JOB_HISTORY_ROWS = 20


class RepositoryStore:
    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS repositories (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    ref TEXT,
                    error TEXT
                )
                """
            )
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(repositories)")
            }
            if "job_id" not in columns:
                connection.execute("ALTER TABLE repositories ADD COLUMN job_id TEXT")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    repository_id TEXT NOT NULL,
                    ref TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    error TEXT
                )
                """
            )

    def save(
        self,
        repository: Repository,
        ref: str | None = None,
        error: str | None = None,
        job_id: UUID | None = None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO repositories
                    (id, name, source_url, status, created_at, ref, error, job_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    source_url = excluded.source_url,
                    status = excluded.status,
                    created_at = excluded.created_at,
                    ref = excluded.ref,
                    error = excluded.error
                    , job_id = excluded.job_id
                """,
                (
                    str(repository.id),
                    repository.name,
                    str(repository.source_url),
                    repository.status.value,
                    repository.created_at.isoformat(),
                    ref,
                    error,
                    str(job_id) if job_id else None,
                ),
            )

    def list(
        self,
    ) -> tuple[tuple[Repository, str | None, str | None, UUID | None], ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, name, source_url, status, created_at, ref, error, job_id
                FROM repositories
                ORDER BY created_at DESC
                """
            ).fetchall()
        return tuple(
            (
                Repository(
                    id=UUID(row[0]),
                    name=row[1],
                    source_url=row[2],
                    status=RepositoryStatus(row[3]),
                    created_at=datetime.fromisoformat(row[4]),
                ),
                row[5],
                row[6],
                UUID(row[7]) if row[7] else None,
            )
            for row in rows
        )

    def get(
        self, repository_id: UUID
    ) -> tuple[Repository, str | None, str | None, UUID | None] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, name, source_url, status, created_at, ref, error, job_id
                FROM repositories WHERE id = ?
                """,
                (str(repository_id),),
            ).fetchone()
        if row is None:
            return None
        return (
            Repository(
                id=UUID(row[0]),
                name=row[1],
                source_url=row[2],
                status=RepositoryStatus(row[3]),
                created_at=datetime.fromisoformat(row[4]),
            ),
            row[5],
            row[6],
            UUID(row[7]) if row[7] else None,
        )

    def delete(self, repository_id: UUID) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM repositories WHERE id = ?",
                (str(repository_id),),
            )
            connection.execute("DELETE FROM jobs WHERE repository_id = ?", (str(repository_id),))
        return cursor.rowcount > 0

    def save_job(self, repository_id: UUID, record: IndexJobRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO jobs
                    (job_id, repository_id, ref, status, started_at, finished_at, error)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    status = excluded.status,
                    finished_at = excluded.finished_at,
                    error = excluded.error
                """,
                (
                    str(record.job_id),
                    str(repository_id),
                    record.ref,
                    record.status.value,
                    record.started_at.isoformat(),
                    record.finished_at.isoformat() if record.finished_at else None,
                    record.error,
                ),
            )
            connection.execute(
                """
                DELETE FROM jobs
                WHERE repository_id = ? AND job_id NOT IN (
                    SELECT job_id FROM jobs
                    WHERE repository_id = ?
                    ORDER BY started_at DESC
                    LIMIT ?
                )
                """,
                (str(repository_id), str(repository_id), _MAX_JOB_HISTORY_ROWS),
            )

    def list_jobs(self, repository_id: UUID) -> tuple[IndexJobRecord, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT job_id, ref, status, started_at, finished_at, error
                FROM jobs WHERE repository_id = ?
                ORDER BY started_at DESC
                """,
                (str(repository_id),),
            ).fetchall()
        return tuple(
            IndexJobRecord(
                job_id=UUID(row[0]),
                ref=row[1],
                status=RepositoryStatus(row[2]),
                started_at=datetime.fromisoformat(row[3]),
                finished_at=datetime.fromisoformat(row[4]) if row[4] else None,
                error=row[5],
            )
            for row in rows
        )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database_path)
        connection.execute("PRAGMA journal_mode = WAL")
        return connection
