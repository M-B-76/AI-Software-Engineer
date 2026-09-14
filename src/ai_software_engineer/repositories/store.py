import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import UUID

from .models import Repository, RepositoryStatus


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
        return cursor.rowcount > 0

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database_path)
        connection.execute("PRAGMA journal_mode = WAL")
        return connection
