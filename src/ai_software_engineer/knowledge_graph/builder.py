from pathlib import Path

from ai_software_engineer.repositories.parser import ParsedFile, SymbolKind

from .model import Entity, EntityKind, KnowledgeGraph, Relationship, RelationshipKind


class KnowledgeGraphBuilder:
    def build(
        self,
        repository_id: str,
        parsed_files: tuple[ParsedFile, ...],
    ) -> KnowledgeGraph:
        graph = KnowledgeGraph()
        repository_entity = Entity(
            id=f"repository:{repository_id}",
            kind=EntityKind.REPOSITORY,
            name=repository_id,
        )
        graph.add_entity(repository_entity)

        for parsed_file in parsed_files:
            self._add_file(graph, repository_entity, parsed_file)
        return graph

    def _add_file(
        self,
        graph: KnowledgeGraph,
        repository: Entity,
        parsed_file: ParsedFile,
    ) -> None:
        file_id = _file_id(parsed_file.path)
        file_entity = Entity(
            id=file_id,
            kind=EntityKind.FILE,
            name=parsed_file.path.as_posix(),
        )
        graph.add_entity(file_entity)
        graph.add_relationship(
            Relationship(repository.id, RelationshipKind.CONTAINS, file_entity.id)
        )

        for symbol in parsed_file.symbols:
            kind = EntityKind(symbol.kind.value)
            symbol_entity = Entity(
                id=f"{file_id}:{symbol.qualified_name}",
                kind=kind,
                name=symbol.qualified_name,
            )
            graph.add_entity(symbol_entity)
            graph.add_relationship(
                Relationship(file_id, RelationshipKind.CONTAINS, symbol_entity.id)
            )

        for imported in parsed_file.imports:
            dependency_id = f"dependency:{imported.name}"
            if graph.entity(dependency_id) is None:
                graph.add_entity(
                    Entity(
                        id=dependency_id,
                        kind=EntityKind.DEPENDENCY,
                        name=imported.name,
                    )
                )
            graph.add_relationship(
                Relationship(file_id, RelationshipKind.IMPORTS, dependency_id)
            )


def _file_id(path: Path) -> str:
    return f"file:{path.as_posix()}"
