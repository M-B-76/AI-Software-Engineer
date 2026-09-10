from dataclasses import dataclass
from pathlib import Path

from .parser import ParsedFile, Symbol


@dataclass(frozen=True)
class SymbolLocation:
    path: Path
    symbol: Symbol


@dataclass(frozen=True)
class Dependency:
    source: Path
    target: str
    kind: str = "imports"


class SymbolIndex:
    def __init__(self) -> None:
        self._by_qualified_name: dict[str, list[SymbolLocation]] = {}
        self._by_name: dict[str, list[SymbolLocation]] = {}

    def add(self, parsed_file: ParsedFile) -> None:
        for symbol in parsed_file.symbols:
            location = SymbolLocation(parsed_file.path, symbol)
            self._by_qualified_name.setdefault(
                symbol.qualified_name, []
            ).append(location)
            self._by_name.setdefault(symbol.name, []).append(location)

    def find(self, name: str) -> tuple[SymbolLocation, ...]:
        locations = self._by_qualified_name.get(name)
        if locations is None:
            locations = self._by_name.get(name, [])
        return tuple(locations)


class DependencyGraph:
    def __init__(self) -> None:
        self._dependencies: list[Dependency] = []

    def add(self, parsed_file: ParsedFile) -> None:
        self._dependencies.extend(
            Dependency(source=parsed_file.path, target=imported.name)
            for imported in parsed_file.imports
        )

    def dependencies_of(self, path: Path) -> tuple[Dependency, ...]:
        return tuple(
            dependency
            for dependency in self._dependencies
            if dependency.source == path
        )

    def all(self) -> tuple[Dependency, ...]:
        return tuple(self._dependencies)


class RepositoryIndex:
    """Combined symbol and dependency indexes for one repository snapshot."""

    def __init__(self) -> None:
        self.symbols = SymbolIndex()
        self.dependencies = DependencyGraph()

    def add(self, parsed_file: ParsedFile) -> None:
        self.symbols.add(parsed_file)
        self.dependencies.add(parsed_file)

    def add_all(self, parsed_files: tuple[ParsedFile, ...]) -> None:
        for parsed_file in parsed_files:
            self.add(parsed_file)
