from pathlib import Path

from ai_software_engineer.repositories.snapshot import RepositoryIngestion


def test_ingestion_builds_one_repository_snapshot(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "import pathlib\nclass Service:\n    pass\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# Service", encoding="utf-8")
    (tmp_path / "broken.py").write_text("def broken(:", encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    assert snapshot.repository_id == "repo-1"
    assert len(snapshot.scan.files) == 3
    assert [file.path for file in snapshot.parsed_files] == [Path("service.py")]
    assert snapshot.parse_failures[0].path == Path("broken.py")
    assert snapshot.index.symbols.find("Service")[0].path == Path("service.py")
    assert snapshot.graph.entity("file:service.py") is not None


def test_ingestion_skips_non_source_files(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Docs", encoding="utf-8")
    (tmp_path / "settings.yaml").write_text("enabled: true", encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    assert snapshot.parsed_files == ()
    assert snapshot.parse_failures == ()
    assert len(snapshot.graph.entities()) == 1


def test_ingestion_records_a_parse_failure_for_undecodable_source_files(
    tmp_path: Path,
) -> None:
    # A source-looking file that is actually binary, or encoded as something
    # other than UTF-8, must not crash the whole indexing run.
    (tmp_path / "ok.py").write_text("class Service:\n    pass\n", encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"\xff\xfe\x00\x01not valid utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    assert [file.path for file in snapshot.parsed_files] == [Path("ok.py")]
    assert snapshot.parse_failures[0].path == Path("binary.py")


def test_ingestion_skips_source_files_that_are_too_large_to_parse(
    tmp_path: Path,
) -> None:
    (tmp_path / "huge.py").write_text("x = 1\n" * 1_000_000, encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    assert snapshot.parsed_files == ()
    assert snapshot.parse_failures[0].path == Path("huge.py")
    assert snapshot.parse_failures[0].reason == "File too large to parse"
