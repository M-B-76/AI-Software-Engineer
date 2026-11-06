from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from ai_software_engineer.knowledge_graph.model import EntityKind, RelationshipKind
from ai_software_engineer.repositories.service import (
    RepositoryNotFoundError,
    RepositoryService,
)

_MAX_DEPTH = 4
# Rendering more than this as an SVG (one circle + label per node, one line
# per edge) visibly slowed the browser - a real fastapi/fastapi repository
# returned 1224 nodes at the default depth and produced ~5000 DOM nodes.
_MAX_NODES = 200


class GraphNodeResponse(BaseModel):
    id: str
    kind: str
    name: str


class GraphEdgeResponse(BaseModel):
    source: str
    kind: str
    target: str


class GraphResponse(BaseModel):
    focus: str
    nodes: tuple[GraphNodeResponse, ...]
    edges: tuple[GraphEdgeResponse, ...]
    truncated: bool


def create_graph_router(repository_service: RepositoryService) -> APIRouter:
    router = APIRouter(prefix="/repositories", tags=["graph"])

    @router.get("/{repository_id}/graph", response_model=GraphResponse)
    def get_graph(
        repository_id: UUID,
        focus: str | None = Query(
            default=None,
            description="Entity id to center the view on; defaults to the repository root",
        ),
        depth: int = Query(default=1, ge=1, le=_MAX_DEPTH),
        entity_kind: list[EntityKind] | None = Query(default=None),
        relationship_kind: list[RelationshipKind] | None = Query(default=None),
    ) -> GraphResponse:
        try:
            snapshot = repository_service.snapshot(repository_id)
        except RepositoryNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Repository snapshot not found"
            ) from error

        focus_id = focus or f"repository:{repository_id}"
        nodes, edges, truncated = snapshot.graph.subgraph(
            focus_id,
            depth,
            entity_kinds=frozenset(entity_kind) if entity_kind else None,
            relationship_kinds=frozenset(relationship_kind) if relationship_kind else None,
            limit=_MAX_NODES,
        )
        if not nodes:
            raise HTTPException(status_code=404, detail="Entity not found in the knowledge graph")

        return GraphResponse(
            focus=focus_id,
            nodes=tuple(
                GraphNodeResponse(id=node.id, kind=node.kind.value, name=node.name) for node in nodes
            ),
            edges=tuple(
                GraphEdgeResponse(source=edge.source_id, kind=edge.kind.value, target=edge.target_id)
                for edge in edges
            ),
            truncated=truncated,
        )

    return router
