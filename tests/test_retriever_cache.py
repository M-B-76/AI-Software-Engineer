from pathlib import Path

from ai_software_engineer.repositories.snapshot import RepositoryIngestion
from ai_software_engineer.retrieval.retriever_cache import clear, evict, get_or_build_retrieval


def _snapshot(tmp_path: Path, repository_id: str = "repo-1"):
    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        return True\n", encoding="utf-8"
    )
    return RepositoryIngestion().ingest(repository_id, tmp_path)


def test_reuses_the_same_retriever_for_the_same_snapshot(tmp_path: Path) -> None:
    clear()
    snapshot = _snapshot(tmp_path)

    _, first = get_or_build_retrieval(snapshot)
    _, second = get_or_build_retrieval(snapshot)

    assert first is second


def test_rebuilds_when_the_repository_is_re_indexed(tmp_path: Path) -> None:
    clear()
    first_snapshot = _snapshot(tmp_path, repository_id="repo-2")
    _, first = get_or_build_retrieval(first_snapshot)

    second_snapshot = _snapshot(tmp_path, repository_id="repo-2")
    _, second = get_or_build_retrieval(second_snapshot)

    assert first is not second


def test_evict_forces_a_rebuild(tmp_path: Path) -> None:
    clear()
    snapshot = _snapshot(tmp_path, repository_id="repo-3")
    _, first = get_or_build_retrieval(snapshot)

    evict("repo-3")
    _, second = get_or_build_retrieval(snapshot)

    assert first is not second


def test_caches_different_repositories_independently(tmp_path: Path) -> None:
    clear()
    repo_a = _snapshot(tmp_path, repository_id="repo-a")
    repo_b = _snapshot(tmp_path, repository_id="repo-b")

    chunks_a, retriever_a = get_or_build_retrieval(repo_a)
    chunks_b, retriever_b = get_or_build_retrieval(repo_b)

    assert retriever_a is not retriever_b
    assert chunks_a and chunks_b
