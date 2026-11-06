from pathlib import Path

import pytest

from ai_software_engineer.repositories.ingestion import (
    FileKind,
    RepositoryScanner,
)


def test_scanner_detects_languages_and_classifies_files(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hello')", encoding="utf-8")
    (tmp_path / "tests" / "test_main.py").write_text("", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Example", encoding="utf-8")
    (tmp_path / "settings.yaml").write_text("enabled: true", encoding="utf-8")

    result = RepositoryScanner().scan(tmp_path)

    assert result.languages == {"python": 2}
    assert [(file.path.as_posix(), file.kind) for file in result.files] == [
        ("README.md", FileKind.DOCUMENTATION),
        ("settings.yaml", FileKind.CONFIGURATION),
        ("src/main.py", FileKind.SOURCE),
        ("tests/test_main.py", FileKind.TEST),
    ]


def test_scanner_ignores_generated_and_dependency_directories(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / "node_modules").mkdir()
    (tmp_path / ".git" / "ignored.py").write_text("", encoding="utf-8")
    (tmp_path / "node_modules" / "ignored.js").write_text("", encoding="utf-8")
    (tmp_path / "main.go").write_text("", encoding="utf-8")

    result = RepositoryScanner().scan(tmp_path)

    assert [file.path.as_posix() for file in result.files] == ["main.go"]


def test_scanner_applies_exclude_patterns(tmp_path: Path) -> None:
    (tmp_path / "vendor").mkdir()
    (tmp_path / "vendor" / "lib.py").write_text("", encoding="utf-8")
    (tmp_path / "main.py").write_text("", encoding="utf-8")
    (tmp_path / "bundle.min.js").write_text("", encoding="utf-8")

    result = RepositoryScanner().scan(tmp_path, exclude_patterns=("vendor/*", "*.min.js"))

    assert [file.path.as_posix() for file in result.files] == ["main.py"]


def test_scanner_applies_include_patterns(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("", encoding="utf-8")
    (tmp_path / "README.md").write_text("", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("", encoding="utf-8")

    result = RepositoryScanner().scan(tmp_path, include_patterns=("*.py", "*.md"))

    assert {file.path.as_posix() for file in result.files} == {"main.py", "README.md"}


def test_scanner_requires_a_directory(tmp_path: Path) -> None:
    file_path = tmp_path / "file.py"
    file_path.write_text("", encoding="utf-8")

    with pytest.raises(NotADirectoryError):
        RepositoryScanner().scan(file_path)
