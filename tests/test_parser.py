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


_JS_SOURCE = """\
// top comment
import { useState } from 'react';
import DefaultExport from './Default';
const fs = require('fs');

export class Repository {
    constructor() {
        this.items = [];
    }

    get(id) {
        return this.items.find(item => item.id === id);
    }
}

export function scan(root) {
    if (root) {
        return root;
    }
    return null;
}

const double = (x) => x * 2;
"""


def test_javascript_parser_extracts_classes_methods_functions_and_arrows() -> None:
    parsed = ParserEngine().parse(Path("repository.js"), "javascript", _JS_SOURCE)

    assert [
        (symbol.name, symbol.kind, symbol.qualified_name, symbol.line, symbol.end_line)
        for symbol in parsed.symbols
    ] == [
        ("Repository", SymbolKind.CLASS, "Repository", 6, 14),
        ("constructor", SymbolKind.METHOD, "Repository.constructor", 7, 9),
        ("get", SymbolKind.METHOD, "Repository.get", 11, 13),
        ("scan", SymbolKind.FUNCTION, "scan", 16, 21),
        ("double", SymbolKind.FUNCTION, "double", 23, 23),
    ]


def test_javascript_parser_extracts_imports_and_requires() -> None:
    parsed = ParserEngine().parse(Path("repository.js"), "javascript", _JS_SOURCE)

    assert [item.name for item in parsed.imports] == ["react", "./Default", "fs"]


def test_javascript_parser_extracts_line_comments() -> None:
    parsed = ParserEngine().parse(Path("repository.js"), "javascript", _JS_SOURCE)

    assert parsed.comments == ("top comment",)


def test_javascript_parser_does_not_mistake_control_flow_for_methods() -> None:
    parsed = ParserEngine().parse(Path("repository.js"), "javascript", _JS_SOURCE)

    assert all(symbol.name not in {"if", "for", "while", "catch"} for symbol in parsed.symbols)


def test_typescript_parser_ignores_type_annotations() -> None:
    source = """\
export class Greeter {
    greet(name: string): string {
        return `Hello, ${name}`;
    }
}

const add = (a: number, b: number): number => a + b;
"""
    parsed = ParserEngine().parse(Path("greeter.ts"), "typescript", source)

    assert [(symbol.name, symbol.kind, symbol.qualified_name) for symbol in parsed.symbols] == [
        ("Greeter", SymbolKind.CLASS, "Greeter"),
        ("greet", SymbolKind.METHOD, "Greeter.greet"),
        ("add", SymbolKind.FUNCTION, "add"),
    ]


def test_javascript_parser_does_not_raise_on_malformed_input() -> None:
    parsed = ParserEngine().parse(Path("broken.js"), "javascript", "function broken( {{{")

    assert isinstance(parsed.symbols, tuple)


_GO_SOURCE = """\
package service

import (
\t"fmt"
\taliased "net/http"
)

import "errors"

// Service handles requests.
type Service struct {
\tName string
}

func (s *Service) Run(req *http.Request) error {
\tif req == nil {
\t\treturn errors.New("nil request")
\t}
\treturn nil
}

func NewService(name string) *Service {
\treturn &Service{Name: name}
}
"""


def test_go_parser_extracts_structs_methods_and_functions() -> None:
    parsed = ParserEngine().parse(Path("service.go"), "go", _GO_SOURCE)

    assert [
        (symbol.name, symbol.kind, symbol.qualified_name) for symbol in parsed.symbols
    ] == [
        ("Service", SymbolKind.CLASS, "Service"),
        ("Run", SymbolKind.METHOD, "Service.Run"),
        ("NewService", SymbolKind.FUNCTION, "NewService"),
    ]


def test_go_parser_extracts_single_and_grouped_imports() -> None:
    parsed = ParserEngine().parse(Path("service.go"), "go", _GO_SOURCE)

    assert [(item.name, item.alias) for item in parsed.imports] == [
        ("errors", None),
        ("fmt", None),
        ("net/http", "aliased"),
    ]


def test_go_parser_extracts_line_comments() -> None:
    parsed = ParserEngine().parse(Path("service.go"), "go", _GO_SOURCE)

    assert parsed.comments == ("Service handles requests.",)


def test_go_parser_does_not_raise_on_malformed_input() -> None:
    parsed = ParserEngine().parse(Path("broken.go"), "go", "func broken( {{{")

    assert isinstance(parsed.symbols, tuple)
