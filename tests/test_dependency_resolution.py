from pathlib import Path

from ai_software_engineer.repositories.dependency_resolution import resolve_dependency_path
from ai_software_engineer.repositories.index import Dependency

KNOWN_PATHS = frozenset(
    {
        Path("pkg/orchestrator.py"),
        Path("pkg/planner.py"),
        Path("pkg/sub/index.py"),
        Path("pkg/sub/__init__.py"),
    }
)


def test_resolves_absolute_dotted_import() -> None:
    dependency = Dependency(source=Path("pkg/orchestrator.py"), target="pkg.sub.index:RepositoryIndex")

    resolved = resolve_dependency_path(dependency, KNOWN_PATHS)

    assert resolved == Path("pkg/sub/index.py")


def test_resolves_relative_sibling_import() -> None:
    dependency = Dependency(source=Path("pkg/orchestrator.py"), target=".planner:DeterministicPlanner")

    resolved = resolve_dependency_path(dependency, KNOWN_PATHS)

    assert resolved == Path("pkg/planner.py")


def test_resolves_relative_parent_package_import() -> None:
    dependency = Dependency(source=Path("pkg/sub/index.py"), target="..planner:DeterministicPlanner")

    resolved = resolve_dependency_path(dependency, KNOWN_PATHS)

    assert resolved == Path("pkg/planner.py")


def test_resolves_package_init_import() -> None:
    dependency = Dependency(source=Path("pkg/orchestrator.py"), target="pkg.sub:something")

    resolved = resolve_dependency_path(dependency, KNOWN_PATHS)

    assert resolved == Path("pkg/sub/__init__.py")


def test_returns_none_for_external_dependency() -> None:
    dependency = Dependency(source=Path("pkg/orchestrator.py"), target="pathlib:Path")

    assert resolve_dependency_path(dependency, KNOWN_PATHS) is None


def test_returns_none_for_bare_relative_import() -> None:
    dependency = Dependency(source=Path("pkg/orchestrator.py"), target=".")

    assert resolve_dependency_path(dependency, KNOWN_PATHS) is None
