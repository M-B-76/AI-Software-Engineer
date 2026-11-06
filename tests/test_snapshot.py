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


def test_ingestion_records_a_content_hash_per_parsed_file(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text("class Service:\n    pass\n", encoding="utf-8")

    snapshot = RepositoryIngestion().ingest("repo-1", tmp_path)

    assert Path("service.py") in snapshot.file_hashes
    assert len(snapshot.file_hashes[Path("service.py")]) == 64  # sha256 hex digest


def test_ingestion_reuses_an_unchanged_files_parsed_result(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text("class Service:\n    pass\n", encoding="utf-8")
    (tmp_path / "other.py").write_text("class Other:\n    pass\n", encoding="utf-8")
    ingestion = RepositoryIngestion()
    first = ingestion.ingest("repo-1", tmp_path)

    second = ingestion.ingest("repo-1", tmp_path, previous_snapshot=first)

    first_by_path = {parsed.path: parsed for parsed in first.parsed_files}
    second_by_path = {parsed.path: parsed for parsed in second.parsed_files}
    # Identity, not just equality - proves the exact prior object was
    # reused rather than the file being parsed again and happening to
    # produce an equal result.
    assert second_by_path[Path("service.py")] is first_by_path[Path("service.py")]
    assert second_by_path[Path("other.py")] is first_by_path[Path("other.py")]


def test_ingestion_reparses_a_file_that_changed_since_the_previous_snapshot(
    tmp_path: Path,
) -> None:
    (tmp_path / "service.py").write_text("class Service:\n    pass\n", encoding="utf-8")
    ingestion = RepositoryIngestion()
    first = ingestion.ingest("repo-1", tmp_path)

    (tmp_path / "service.py").write_text(
        "class Service:\n    def run(self):\n        pass\n", encoding="utf-8"
    )
    second = ingestion.ingest("repo-1", tmp_path, previous_snapshot=first)

    assert second.index.symbols.find("Service.run")
    first_symbol_names = {symbol.name for symbol in first.parsed_files[0].symbols}
    second_symbol_names = {symbol.name for symbol in second.parsed_files[0].symbols}
    assert second_symbol_names != first_symbol_names
