import fnmatch
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class FileKind(StrEnum):
    SOURCE = "source"
    TEST = "test"
    DOCUMENTATION = "documentation"
    CONFIGURATION = "configuration"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ScannedFile:
    path: Path
    language: str | None
    kind: FileKind


@dataclass(frozen=True)
class ScanResult:
    files: tuple[ScannedFile, ...]
    languages: dict[str, int]


class LanguageDetector:
    _extensions = {
        ".py": "python",
        ".java": "java",
        ".cs": "csharp",
        ".js": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".go": "go",
        ".rs": "rust",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".h": "cpp",
        ".hpp": "cpp",
        ".kt": "kotlin",
    }

    def detect(self, path: Path) -> str | None:
        return self._extensions.get(path.suffix.lower())


class FileClassifier:
    _documentation_names = {"readme", "changelog", "contributing", "license"}
    _configuration_names = {
        ".env",
        "dockerfile",
        "makefile",
        "pyproject.toml",
        "package.json",
        "go.mod",
        "cargo.toml",
    }

    def classify(self, path: Path, language: str | None) -> FileKind:
        name = path.name.lower()
        stem = path.stem.lower()
        if "test" in stem or "spec" in stem:
            return FileKind.TEST
        if stem in self._documentation_names or path.suffix.lower() in {".md", ".rst"}:
            return FileKind.DOCUMENTATION
        if name in self._configuration_names or path.suffix.lower() in {".yaml", ".yml", ".json"}:
            return FileKind.CONFIGURATION
        if language is not None:
            return FileKind.SOURCE
        return FileKind.UNKNOWN


class RepositoryScanner:
    _ignored_directories = {
        ".git",
        ".venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
    }

    def __init__(
        self,
        detector: LanguageDetector | None = None,
        classifier: FileClassifier | None = None,
    ) -> None:
        self._detector = detector or LanguageDetector()
        self._classifier = classifier or FileClassifier()

    def scan(
        self,
        root: Path,
        include_patterns: tuple[str, ...] = (),
        exclude_patterns: tuple[str, ...] = (),
    ) -> ScanResult:
        if not root.is_dir():
            raise NotADirectoryError(root)

        files: list[ScannedFile] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file() or any(
                part in self._ignored_directories for part in path.parts
            ):
                continue
            relative = path.relative_to(root)
            relative_posix = relative.as_posix()
            if include_patterns and not any(
                fnmatch.fnmatch(relative_posix, pattern) for pattern in include_patterns
            ):
                continue
            if any(fnmatch.fnmatch(relative_posix, pattern) for pattern in exclude_patterns):
                continue
            language = self._detector.detect(path)
            files.append(
                ScannedFile(
                    path=relative,
                    language=language,
                    kind=self._classifier.classify(path, language),
                )
            )

        languages = dict(Counter(file.language for file in files if file.language))
        return ScanResult(files=tuple(files), languages=languages)
