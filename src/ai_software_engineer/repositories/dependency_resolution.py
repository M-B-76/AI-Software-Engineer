from pathlib import Path

from .index import Dependency


def resolve_dependency_path(
    dependency: Dependency, known_paths: frozenset[Path]
) -> Path | None:
    """Best-effort resolution of an import target to a file within the repository.

    Import targets are raw module names (e.g. "pkg.module" or ".sibling:Symbol"
    for relative imports), not paths, so this matches candidate module paths
    against known repository files rather than resolving true Python import
    semantics (namespace packages, sys.path entries, etc.).
    """
    raw_target = dependency.target.split(":", 1)[0]
    if not raw_target:
        return None

    if raw_target.startswith("."):
        level = len(raw_target) - len(raw_target.lstrip("."))
        remainder = raw_target[level:]
        base = dependency.source.parent
        for _ in range(level - 1):
            base = base.parent
    else:
        remainder = raw_target
        base = Path()

    parts = remainder.split(".") if remainder else []
    candidate_base = base.joinpath(*parts) if parts else base

    candidates = (candidate_base.with_suffix(".py"), candidate_base / "__init__.py")
    for known in known_paths:
        known_posix = known.as_posix()
        for candidate in candidates:
            if known_posix.endswith(candidate.as_posix()):
                return known
    return None
