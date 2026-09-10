from pathlib import Path

import pytest

from ai_software_engineer.repositories.parser import (
    ParseError,
    ParserEngine,
    SymbolKind,
)


def test_python_parser_extracts_symbols_imports_and_comments() -> None:
    source = """\
# module comment
from collections import Counter as Count
import pathlib

class Repository:
    def get(self):
        return None

def scan(root):
    return root
"""

    parsed = ParserEngine().parse(Path("repository.py"), "python", source)

    assert [(symbol.name, symbol.kind, symbol.qualified_name) for symbol in parsed.symbols] == [
        ("Repository", SymbolKind.CLASS, "Repository"),
        ("get", SymbolKind.METHOD, "Repository.get"),
        ("scan", SymbolKind.FUNCTION, "scan"),
    ]
    assert [(item.name, item.alias) for item in parsed.imports] == [
        ("collections:Counter", "Count"),
        ("pathlib", None),
    ]
    assert parsed.comments == ("module comment",)


def test_parser_rejects_invalid_python() -> None:
    with pytest.raises(ParseError, match="Could not parse"):
        ParserEngine().parse(Path("broken.py"), "python", "def broken(:")


def test_parser_rejects_unsupported_language() -> None:
    with pytest.raises(ParseError, match="Unsupported language"):
        ParserEngine().parse(Path("main.java"), "java", "class Main {}")
