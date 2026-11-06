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

    def subgraph(
        self,
        focus_id: str,
        depth: int,
        entity_kinds: frozenset[EntityKind] | None = None,
        relationship_kinds: frozenset[RelationshipKind] | None = None,
        limit: int | None = None,
    ) -> tuple[tuple[Entity, ...], tuple[Relationship, ...], bool]:
        """Expands outward from focus_id up to depth hops (in either direction).

        Full repositories can have tens of thousands of entities, far too many
        to usefully render at once, so callers always query a bounded
        neighborhood around a point of interest rather than "the whole graph".
        That bound isn't automatic from depth alone, though: depth 1 from a
        repository root already returns every file it directly contains,
        which for a large repository (thousands of files) is still far too
        many nodes to render responsively - hence the separate `limit`,
        applied closest-to-focus first since BFS visits nodes in that order.
        Returns (nodes, edges, truncated) - truncated is True when more
        entities were reachable within depth than limit allowed.
        """
        if self.entity(focus_id) is None:
            return (), (), False

        visited_order = [focus_id]
        visited = {focus_id}
        frontier = {focus_id}
        edges: list[Relationship] = []
        seen_edges: set[tuple[str, RelationshipKind, str]] = set()

        for _ in range(max(depth, 0)):
            next_frontier: set[str] = set()
            for entity_id in frontier:
                for relationship in (*self.outgoing(entity_id), *self.incoming(entity_id)):
                    if relationship_kinds is not None and relationship.kind not in relationship_kinds:
                        continue
                    key = (relationship.source_id, relationship.kind, relationship.target_id)
                    if key not in seen_edges:
                        seen_edges.add(key)
                        edges.append(relationship)
                    other_id = (
                        relationship.target_id
                        if relationship.source_id == entity_id
                        else relationship.source_id
                    )
                    if other_id not in visited:
                        next_frontier.add(other_id)
            for entity_id in next_frontier:
                visited.add(entity_id)
                visited_order.append(entity_id)
            frontier = next_frontier

        truncated = limit is not None and len(visited_order) > limit
        if truncated:
            visited_order = visited_order[:limit]

        nodes = tuple(self._entities[entity_id] for entity_id in visited_order)
        if entity_kinds is not None:
            nodes = tuple(node for node in nodes if node.kind in entity_kinds)
        allowed_ids = {node.id for node in nodes}
        edges = [
            edge
            for edge in edges
            if edge.source_id in allowed_ids and edge.target_id in allowed_ids
        ]
        return nodes, tuple(edges), truncated
