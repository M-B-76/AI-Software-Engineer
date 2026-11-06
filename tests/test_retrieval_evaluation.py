"""Retrieval evaluation suite with expected evidence.

Unlike tests/test_hybrid_retrieval.py, which exercises individual scoring
signals in isolation, this suite builds one small but realistic multi-file
repository and runs a batch of natural-language questions against it,
asserting the expected path/symbol is retrieved within the top-k results.
It is the automated, CI-friendly counterpart to scripts/retrieval_benchmark.sh,
which measures the same kind of thing against real cloned repositories but
cannot run in CI.
"""

from pathlib import Path

import pytest

from ai_software_engineer.repositories.snapshot import RepositoryIngestion
from ai_software_engineer.retrieval.chunks import SourceChunker
from ai_software_engineer.retrieval.embeddings import LocalHashEmbeddingProvider
from ai_software_engineer.retrieval.hybrid import HybridRetriever
from ai_software_engineer.retrieval.vector_store import InMemoryVectorStore


@pytest.fixture
def evaluation_retriever(tmp_path: Path) -> HybridRetriever:
    (tmp_path / "auth.py").write_text(
        "from database import UserRepository\n\n"
        "class AuthService:\n"
        "    def __init__(self):\n"
        "        self.users = UserRepository()\n\n"
        "    def login(self, username, password):\n"
        "        user = self.users.find_by_username(username)\n"
        "        if user is None:\n"
        "            raise ValueError('Invalid credentials')\n"
        "        return self._issue_token(user)\n\n"
        "    def _issue_token(self, user):\n"
        "        return f'token-for-{user}'\n",
        encoding="utf-8",
    )
    (tmp_path / "database.py").write_text(
        "class UserRepository:\n"
        "    def find_by_username(self, username):\n"
        "        return username\n\n"
        "    def save(self, user):\n"
        "        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "utils.py").write_text(
        "def retry(func, attempts=3):\n"
        "    for _ in range(attempts):\n"
        "        try:\n"
        "            return func()\n"
        "        except Exception:\n"
        "            continue\n"
        "    raise RuntimeError('All retries failed')\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        "# Project\n"
        "An example service.\n"
        "## Installation\n"
        "Run pip install -r requirements.txt.\n"
        "## Authentication\n"
        "Calls go through AuthService.login, which issues a token on success.\n",
        encoding="utf-8",
    )

    snapshot = RepositoryIngestion().ingest("eval-repo", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    return HybridRetriever(snapshot, chunks, InMemoryVectorStore(LocalHashEmbeddingProvider()))


# query, expected symbol substring, expected path
_CASES = [
    ("How does user login work", "login", "auth.py"),
    ("find_by_username method", "find_by_username", "database.py"),
    ("retry a function on failure", "retry", "utils.py"),
    ("how do I install this project", None, "README.md"),
]


@pytest.mark.parametrize("query, expected_symbol, expected_path", _CASES)
def test_retrieval_surfaces_expected_evidence_within_top_3(
    evaluation_retriever: HybridRetriever,
    query: str,
    expected_symbol: str | None,
    expected_path: str,
) -> None:
    results = evaluation_retriever.retrieve(query, limit=3)

    assert results
    assert any(result.chunk.metadata.path.as_posix() == expected_path for result in results), (
        f"expected {expected_path} in top 3 for query {query!r}, "
        f"got {[r.chunk.metadata.path.as_posix() for r in results]}"
    )
    if expected_symbol is not None:
        assert any(
            result.chunk.metadata.symbol is not None and expected_symbol in result.chunk.metadata.symbol
            for result in results
        )
