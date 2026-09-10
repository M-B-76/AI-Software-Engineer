import ast
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class ParseError(ValueError):
    """Raised when a supported source file cannot be parsed."""


class SymbolKind(StrEnum):
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    IMPORT = "import"


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: SymbolKind
    line: int
    end_line: int
    qualified_name: str


@dataclass(frozen=True)
class Import:
    name: str
    alias: str | None
    line: int


@dataclass(frozen=True)
class ParsedFile:
    path: Path
    language: str
    symbols: tuple[Symbol, ...]
    imports: tuple[Import, ...]
    comments: tuple[str, ...]


class SourceParser:
    language: str

    def parse(self, path: Path, source: str) -> ParsedFile:
        raise NotImplementedError


class PythonParser(SourceParser):
    language = "python"

    def parse(self, path: Path, source: str) -> ParsedFile:
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as error:
            raise ParseError(f"Could not parse {path}: {error.msg}") from error

        symbols: list[Symbol] = []
        imports: list[Import] = []

        class Visitor(ast.NodeVisitor):
            scope: list[str] = []

            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                qualified_name = ".".join([*self.scope, node.name])
                symbols.append(
                    _symbol_from_node(
                        node, SymbolKind.CLASS, node.name, qualified_name
                    )
                )
                self.scope.append(node.name)
                self.generic_visit(node)
                self.scope.pop()

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                kind = SymbolKind.METHOD if self.scope else SymbolKind.FUNCTION
                qualified_name = ".".join([*self.scope, node.name])
                symbols.append(
                    _symbol_from_node(node, kind, node.name, qualified_name)
                )
                self.scope.append(node.name)
                self.generic_visit(node)
                self.scope.pop()

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Import(self, node: ast.Import) -> None:
                for imported in node.names:
                    imports.append(
                        Import(
                            name=imported.name,
                            alias=imported.asname,
                            line=node.lineno,
                        )
                    )

            def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
                module = "." * node.level + (node.module or "")
                for imported in node.names:
                    imports.append(
                        Import(
                            name=f"{module}:{imported.name}",
                            alias=imported.asname,
                            line=node.lineno,
                        )
                    )

        Visitor().visit(tree)
        comments = tuple(
            line.strip()[1:].strip()
            for line in source.splitlines()
            if line.strip().startswith("#")
        )
        return ParsedFile(
            path=path,
            language=self.language,
            symbols=tuple(symbols),
            imports=tuple(imports),
            comments=comments,
        )


def _symbol_from_node(
    node: ast.AST,
    kind: SymbolKind,
    name: str,
    qualified_name: str,
) -> Symbol:
    return Symbol(
        name=name,
        kind=kind,
        line=node.lineno,
        end_line=getattr(node, "end_lineno", node.lineno),
        qualified_name=qualified_name,
    )


class ParserEngine:
    _parsers: dict[str, SourceParser] = {"python": PythonParser()}

    def parse(self, path: Path, language: str, source: str) -> ParsedFile:
        try:
            parser = self._parsers[language]
        except KeyError as error:
            raise ParseError(f"Unsupported language: {language}") from error
        return parser.parse(path, source)
