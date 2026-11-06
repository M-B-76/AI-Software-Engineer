import ast
import re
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


_JS_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_JS_LINE_COMMENT = re.compile(r"//[^\n]*")
_JS_STRING = re.compile(r"`(?:\\.|[^`\\])*`|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", re.DOTALL)

_JS_FUNCTION_DECL = re.compile(
    r"^[ \t]*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+([A-Za-z_$][\w$]*)",
    re.MULTILINE,
)
_JS_ARROW_CONST = re.compile(
    r"^[ \t]*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*"
    r"(?:async\s*)?\([^)]*\)\s*(?::[^=>{]+)?=>",
    re.MULTILINE,
)
_JS_CLASS_DECL = re.compile(
    r"^[ \t]*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)",
    re.MULTILINE,
)
_JS_METHOD_DECL = re.compile(
    r"^[ \t]+(?:(?:public|private|protected|static|async|readonly|get|set)\s+)*"
    r"([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*(?::[^={]+)?\{",
    re.MULTILINE,
)
_JS_METHOD_EXCLUDED_NAMES = frozenset(
    {"if", "for", "while", "switch", "catch", "function", "return", "do", "else", "with"}
)
_JS_IMPORT_STATEMENT = re.compile(
    r"^[ \t]*import\s+(?:type\s+)?(?:[\w${},*\s]+from\s+)?['\"]([^'\"]+)['\"]",
    re.MULTILINE,
)
_JS_REQUIRE_CALL = re.compile(r"require\(\s*['\"]([^'\"]+)['\"]\s*\)")


def _mask(match: re.Match[str]) -> str:
    return "".join(char if char == "\n" else "x" for char in match.group(0))


def _mask_comments(source: str) -> str:
    """Blanks out comments only, keeping string contents intact.

    Used for import/require scanning, where the string content (the module
    path) is exactly what needs to be read.
    """
    masked = _JS_BLOCK_COMMENT.sub(_mask, source)
    return _JS_LINE_COMMENT.sub(_mask, masked)


def _mask_noise(source: str) -> str:
    """Blanks out comments and string contents while preserving length and
    newlines, so character offsets (and therefore line numbers) stay valid
    against the original source, but structural scanning (brace matching,
    declaration patterns) isn't confused by braces or keywords inside them."""
    masked = _mask_comments(source)
    return _JS_STRING.sub(_mask, masked)


def _line_at(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _find_block_end_line(masked_source: str, from_index: int) -> int:
    """Finds the line of the `{...}` block starting at or after from_index.

    Falls back to the current line when there is no block body at all, e.g.
    an arrow function expression like `const f = () => value;`.
    """
    length = len(masked_source)
    index = from_index
    while index < length and masked_source[index] not in "{;\n":
        index += 1
    if index >= length or masked_source[index] != "{":
        return _line_at(masked_source, index)

    depth = 0
    while index < length:
        char = masked_source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return _line_at(masked_source, index)
        index += 1
    return _line_at(masked_source, length - 1)


class JavaScriptParser(SourceParser):
    """Heuristic, regex-based symbol/import extraction for JS and TS.

    This is not a real parser: it has no grammar and cannot reject invalid
    syntax, so it tolerates malformed input rather than raising ParseError.
    It also does not model TypeScript-only constructs (interfaces, types,
    generics, decorators) - those are simply not matched by any pattern.
    """

    language = "javascript"

    def parse(self, path: Path, source: str) -> ParsedFile:
        masked = _mask_noise(source)
        comments_masked = _mask_comments(source)
        symbols: list[Symbol] = []

        class_ranges: list[tuple[int, int, str]] = []
        for match in _JS_CLASS_DECL.finditer(masked):
            start_line = _line_at(masked, match.start())
            end_line = _find_block_end_line(masked, match.end())
            name = match.group(1)
            class_ranges.append((start_line, end_line, name))
            symbols.append(
                Symbol(name=name, kind=SymbolKind.CLASS, line=start_line, end_line=end_line, qualified_name=name)
            )

        for match in _JS_FUNCTION_DECL.finditer(masked):
            start_line = _line_at(masked, match.start())
            end_line = _find_block_end_line(masked, match.end())
            name = match.group(1)
            symbols.append(
                Symbol(
                    name=name, kind=SymbolKind.FUNCTION, line=start_line, end_line=end_line, qualified_name=name
                )
            )

        for match in _JS_ARROW_CONST.finditer(masked):
            start_line = _line_at(masked, match.start())
            end_line = _find_block_end_line(masked, match.end())
            name = match.group(1)
            symbols.append(
                Symbol(
                    name=name, kind=SymbolKind.FUNCTION, line=start_line, end_line=end_line, qualified_name=name
                )
            )

        for match in _JS_METHOD_DECL.finditer(masked):
            name = match.group(1)
            if name in _JS_METHOD_EXCLUDED_NAMES:
                continue
            start_line = _line_at(masked, match.start())
            enclosing = next(
                (cls for cls in class_ranges if cls[0] <= start_line <= cls[1]), None
            )
            if enclosing is None:
                continue
            end_line = _find_block_end_line(masked, match.end() - 1)
            symbols.append(
                Symbol(
                    name=name,
                    kind=SymbolKind.METHOD,
                    line=start_line,
                    end_line=end_line,
                    qualified_name=f"{enclosing[2]}.{name}",
                )
            )

        symbols.sort(key=lambda symbol: symbol.line)

        imports: list[Import] = []
        for match in _JS_IMPORT_STATEMENT.finditer(comments_masked):
            imports.append(Import(name=match.group(1), alias=None, line=_line_at(comments_masked, match.start())))
        for match in _JS_REQUIRE_CALL.finditer(comments_masked):
            imports.append(Import(name=match.group(1), alias=None, line=_line_at(comments_masked, match.start())))

        comments = tuple(
            line.strip()[2:].strip()
            for line in source.splitlines()
            if line.strip().startswith("//")
        )
        return ParsedFile(
            path=path,
            language=self.language,
            symbols=tuple(symbols),
            imports=tuple(imports),
            comments=comments,
        )


class TypeScriptParser(JavaScriptParser):
    language = "typescript"


_GO_FUNC_DECL = re.compile(r"^func\s+([A-Za-z_]\w*)\s*\(", re.MULTILINE)
_GO_METHOD_DECL = re.compile(
    r"^func\s*\(\s*\w+\s+\*?([A-Za-z_]\w*)\s*\)\s*([A-Za-z_]\w*)\s*\(",
    re.MULTILINE,
)
_GO_STRUCT_DECL = re.compile(r"^type\s+([A-Za-z_]\w*)\s+struct\s*\{", re.MULTILINE)
_GO_IMPORT_SINGLE = re.compile(r'^import\s+(?:\w+\s+)?"([^"]+)"', re.MULTILINE)
_GO_IMPORT_BLOCK = re.compile(r"import\s*\(((?:.|\n)*?)\)", re.MULTILINE)
_GO_IMPORT_BLOCK_LINE = re.compile(r'(?:(\w+)\s+)?"([^"]+)"')


class GoParser(SourceParser):
    """Heuristic, regex-based symbol/import extraction for Go.

    Go has no classes: structs and their methods are declared separately (a
    method is just a top-level function with a receiver), so this tracks
    receiver types by name rather than by brace-range containment the way
    the JS/TS parser tracks class membership.
    """

    language = "go"

    def parse(self, path: Path, source: str) -> ParsedFile:
        masked = _mask_noise(source)
        comments_masked = _mask_comments(source)
        symbols: list[Symbol] = []

        for match in _GO_STRUCT_DECL.finditer(masked):
            name = match.group(1)
            start_line = _line_at(masked, match.start())
            end_line = _find_block_end_line(masked, match.end() - 1)
            symbols.append(
                Symbol(name=name, kind=SymbolKind.CLASS, line=start_line, end_line=end_line, qualified_name=name)
            )

        method_spans: list[tuple[int, int]] = []
        for match in _GO_METHOD_DECL.finditer(masked):
            receiver_type, name = match.group(1), match.group(2)
            start_line = _line_at(masked, match.start())
            end_line = _find_block_end_line(masked, match.end())
            method_spans.append((match.start(), match.end()))
            symbols.append(
                Symbol(
                    name=name,
                    kind=SymbolKind.METHOD,
                    line=start_line,
                    end_line=end_line,
                    qualified_name=f"{receiver_type}.{name}",
                )
            )

        for match in _GO_FUNC_DECL.finditer(masked):
            if any(start <= match.start() < end for start, end in method_spans):
                continue
            name = match.group(1)
            start_line = _line_at(masked, match.start())
            end_line = _find_block_end_line(masked, match.end())
            symbols.append(
                Symbol(
                    name=name, kind=SymbolKind.FUNCTION, line=start_line, end_line=end_line, qualified_name=name
                )
            )

        symbols.sort(key=lambda symbol: symbol.line)

        imports: list[Import] = []
        for match in _GO_IMPORT_SINGLE.finditer(comments_masked):
            imports.append(Import(name=match.group(1), alias=None, line=_line_at(comments_masked, match.start())))
        for block in _GO_IMPORT_BLOCK.finditer(comments_masked):
            block_start = block.start(1)
            for line_match in _GO_IMPORT_BLOCK_LINE.finditer(block.group(1)):
                alias, target = line_match.group(1), line_match.group(2)
                line_number = _line_at(comments_masked, block_start + line_match.start())
                imports.append(Import(name=target, alias=alias, line=line_number))

        comments = tuple(
            line.strip()[2:].strip()
            for line in source.splitlines()
            if line.strip().startswith("//")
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
    _parsers: dict[str, SourceParser] = {
        "python": PythonParser(),
        "javascript": JavaScriptParser(),
        "typescript": TypeScriptParser(),
        "go": GoParser(),
    }

    def parse(self, path: Path, language: str, source: str) -> ParsedFile:
        try:
            parser = self._parsers[language]
        except KeyError as error:
            raise ParseError(f"Unsupported language: {language}") from error
        return parser.parse(path, source)
