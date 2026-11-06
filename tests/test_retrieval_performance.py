"""Regression guard for a real scaling bug found by benchmarking the real
django/django repository (7097 files, ~44k symbols): the retriever
re-tokenized every chunk's content from scratch on every single query,
despite the retriever itself being cached across queries. A cached query
went from 10.4s to 1.64s after precomputing per-chunk terms once per
snapshot instead of once per query.

A wall-clock timing assertion can't reliably reproduce that gap at a
CI-safe scale (the gap only becomes significant at tens of thousands of
chunks, which is too slow to set up in a unit test) and would be flaky
across different hardware regardless. Instead, this asserts the actual
invariant the fix relies on: retrieve() must not call re.findall against
chunk content - only against the query string - once the retriever has
been constructed.
"""

import re
from pathlib import Path
from unittest.mock import patch

from ai_software_engineer.repositories.snapshot import RepositoryIngestion
from ai_software_engineer.retrieval.chunks import SourceChunker
from ai_software_engineer.retrieval.embeddings import LocalHashEmbeddingProvider
from ai_software_engineer.retrieval.hybrid import HybridRetriever
from ai_software_engineer.retrieval.vector_store import InMemoryVectorStore


def test_retrieve_does_not_retokenize_chunk_content_per_query(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "from database import Repository\n\n"
        "class Service:\n"
        "    def run(self):\n"
        "        return Repository()\n",
        encoding="utf-8",
    )
    snapshot = RepositoryIngestion().ingest("perf-repo", tmp_path)
    chunks = SourceChunker().chunk(snapshot)
    retriever = HybridRetriever(snapshot, chunks, InMemoryVectorStore(LocalHashEmbeddingProvider()))

    chunk_contents = {chunk.content.lower() for chunk in chunks}
    original_findall = re.findall

    def tracking_findall(pattern: str, text: str, *args: object, **kwargs: object):
        assert text not in chunk_contents, (
            "retrieve() re-tokenized a chunk's content directly - it should "
            "use the per-chunk term set precomputed once in __init__ instead"
        )
        return original_findall(pattern, text, *args, **kwargs)

    with patch("ai_software_engineer.retrieval.hybrid.re.findall", side_effect=tracking_findall):
        results = retriever.retrieve("how does the service run", limit=10)

    assert results
