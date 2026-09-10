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
