from dataclasses import dataclass
from enum import StrEnum


class EntityKind(StrEnum):
    REPOSITORY = "repository"
    FILE = "file"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    DEPENDENCY = "dependency"


class RelationshipKind(StrEnum):
    CONTAINS = "contains"
    IMPORTS = "imports"


@dataclass(frozen=True)
class Entity:
    id: str
    kind: EntityKind
    name: str


@dataclass(frozen=True)
class Relationship:
    source_id: str
    kind: RelationshipKind
    target_id: str


class KnowledgeGraph:
    def __init__(self) -> None:
        self._entities: dict[str, Entity] = {}
        self._relationships: list[Relationship] = []

    def add_entity(self, entity: Entity) -> None:
        self._entities[entity.id] = entity

    def add_relationship(self, relationship: Relationship) -> None:
        if relationship.source_id not in self._entities:
            raise KeyError(f"Unknown source entity: {relationship.source_id}")
        if relationship.target_id not in self._entities:
            raise KeyError(f"Unknown target entity: {relationship.target_id}")
        self._relationships.append(relationship)

    def entity(self, entity_id: str) -> Entity | None:
        return self._entities.get(entity_id)

    def entities(self, kind: EntityKind | None = None) -> tuple[Entity, ...]:
        entities = self._entities.values()
        if kind is not None:
            entities = (entity for entity in entities if entity.kind == kind)
        return tuple(entities)

    def outgoing(
        self, entity_id: str, kind: RelationshipKind | None = None
    ) -> tuple[Relationship, ...]:
        relationships = (
            relationship
            for relationship in self._relationships
            if relationship.source_id == entity_id
        )
        if kind is not None:
            relationships = (
                relationship for relationship in relationships if relationship.kind == kind
            )
        return tuple(relationships)

    def incoming(
        self, entity_id: str, kind: RelationshipKind | None = None
    ) -> tuple[Relationship, ...]:
        relationships = (
            relationship
            for relationship in self._relationships
            if relationship.target_id == entity_id
        )
        if kind is not None:
            relationships = (
                relationship for relationship in relationships if relationship.kind == kind
            )
        return tuple(relationships)
