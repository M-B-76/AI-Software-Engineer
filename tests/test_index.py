from pathlib import Path

from ai_software_engineer.repositories.index import RepositoryIndex
from ai_software_engineer.repositories.parser import ParserEngine


def test_index_supports_qualified_and_short_symbol_lookup() -> None:
    parser = ParserEngine()
    parsed = parser.parse(
        Path("service.py"),
        "python",
        "class Service:\n    def run(self):\n        pass\n",
    )
    index = RepositoryIndex()
    index.add(parsed)

    qualified = index.symbols.find("Service.run")
    short = index.symbols.find("run")

    assert len(qualified) == 1
    assert qualified[0].path == Path("service.py")
    assert qualified[0].symbol.qualified_name == "Service.run"
    assert short == qualified


def test_index_tracks_import_dependency_edges() -> None:
    parsed = ParserEngine().parse(
        Path("service.py"),
        "python",
        "from repositories.models import Repository\nimport pathlib\n",
    )
    index = RepositoryIndex()
    index.add(parsed)

    dependencies = index.dependencies.dependencies_of(Path("service.py"))

    assert [(item.target, item.kind) for item in dependencies] == [
        ("repositories.models:Repository", "imports"),
        ("pathlib", "imports"),
    ]
