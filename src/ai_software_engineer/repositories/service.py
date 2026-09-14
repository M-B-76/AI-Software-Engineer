from uuid import UUID

from ai_software_engineer.repositories.snapshot import RepositorySnapshot

from .models import IndexStatus, Repository, RepositoryCreate, RepositoryStatus


class RepositoryNotFoundError(LookupError):
    """Raised when a repository identifier is not registered."""


class RepositoryService:
    def __init__(self) -> None:
        self._repositories: dict[UUID, Repository] = {}
        self._index_refs: dict[UUID, str] = {}
        self._snapshots: dict[UUID, RepositorySnapshot] = {}

    def create(self, request: RepositoryCreate) -> Repository:
        repository = Repository(
            name=request.name,
            source_url=request.source_url,
        )
        self._repositories[repository.id] = repository
        return repository

    def get(self, repository_id: UUID) -> Repository:
        try:
            return self._repositories[repository_id]
        except KeyError as error:
            raise RepositoryNotFoundError(repository_id) from error

    def list(self) -> tuple[Repository, ...]:
        return tuple(
            sorted(self._repositories.values(), key=lambda repository: repository.created_at, reverse=True)
        )

    def start_indexing(self, repository_id: UUID, ref: str) -> IndexStatus:
        repository = self.get(repository_id)
        queued_repository = repository.model_copy(
            update={"status": RepositoryStatus.QUEUED}
        )
        self._repositories[repository_id] = queued_repository
        self._index_refs[repository_id] = ref
        return IndexStatus(
            repository_id=repository_id,
            status=queued_repository.status,
            ref=ref,
        )

    def index_status(self, repository_id: UUID) -> IndexStatus:
        repository = self.get(repository_id)
        return IndexStatus(
            repository_id=repository_id,
            status=repository.status,
            ref=self._index_refs.get(repository_id),
        )

    def attach_snapshot(
        self, repository_id: UUID, snapshot: RepositorySnapshot
    ) -> None:
        self.get(repository_id)
        self._snapshots[repository_id] = snapshot

    def snapshot(self, repository_id: UUID) -> RepositorySnapshot:
        self.get(repository_id)
        try:
            return self._snapshots[repository_id]
        except KeyError as error:
            raise RepositoryNotFoundError(repository_id) from error
