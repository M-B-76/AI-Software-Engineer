from pathlib import Path

from ai_software_engineer.knowledge_graph.builder import KnowledgeGraphBuilder
from ai_software_engineer.knowledge_graph.model import EntityKind, RelationshipKind
from ai_software_engineer.repositories.parser import ParserEngine


def test_builder_creates_typed_entities_and_relationships() -> None:
    parsed = ParserEngine().parse(
        Path("service.py"),
        "python",
        "import pathlib\nclass Service:\n    def run(self):\n        pass\n",
    )

    graph = KnowledgeGraphBuilder().build("repo-1", (parsed,))

    assert [entity.kind for entity in graph.entities()] == [
        EntityKind.REPOSITORY,
        EntityKind.FILE,
        EntityKind.CLASS,
        EntityKind.METHOD,
        EntityKind.DEPENDENCY,
    ]
    file_relationships = graph.outgoing("file:service.py")
    assert [(item.kind, item.target_id) for item in file_relationships] == [
        (RelationshipKind.CONTAINS, "file:service.py:Service"),
        (RelationshipKind.CONTAINS, "file:service.py:Service.run"),
        (RelationshipKind.IMPORTS, "dependency:pathlib"),
    ]


def _repo_graph():
    parsed = ParserEngine().parse(
        Path("service.py"),
        "python",
        "import pathlib\nclass Service:\n    def run(self):\n        pass\n",
    )
    return KnowledgeGraphBuilder().build("repo-1", (parsed,))


def test_subgraph_limits_to_the_requested_depth() -> None:
    # The builder attaches every symbol directly to its file (not nested
    # under a class entity), so class/method/dependency are all exactly
    # 2 hops from the repository root.
    graph = _repo_graph()

    nodes, _, _ = graph.subgraph("repository:repo-1", depth=1)
    assert {node.kind for node in nodes} == {EntityKind.REPOSITORY, EntityKind.FILE}

    nodes, _, _ = graph.subgraph("repository:repo-1", depth=2)
    assert {node.kind for node in nodes} == {
        EntityKind.REPOSITORY,
        EntityKind.FILE,
        EntityKind.CLASS,
        EntityKind.METHOD,
        EntityKind.DEPENDENCY,
    }

    # Nothing further is reachable, so a larger depth doesn't change the result.
    nodes, _, _ = graph.subgraph("repository:repo-1", depth=5)
    assert {node.kind for node in nodes} == {
        EntityKind.REPOSITORY,
        EntityKind.FILE,
        EntityKind.CLASS,
        EntityKind.METHOD,
        EntityKind.DEPENDENCY,
    }


def test_subgraph_filters_by_entity_kind() -> None:
    graph = _repo_graph()

    nodes, edges, _ = graph.subgraph(
        "repository:repo-1", depth=2, entity_kinds=frozenset({EntityKind.REPOSITORY, EntityKind.FILE})
    )

    assert {node.kind for node in nodes} == {EntityKind.REPOSITORY, EntityKind.FILE}
    assert all(
        edge.source_id in {node.id for node in nodes} and edge.target_id in {node.id for node in nodes}
        for edge in edges
    )


def test_subgraph_filters_by_relationship_kind() -> None:
    graph = _repo_graph()

    nodes, edges, _ = graph.subgraph(
        "file:service.py", depth=1, relationship_kinds=frozenset({RelationshipKind.IMPORTS})
    )

    assert {node.kind for node in nodes} == {EntityKind.FILE, EntityKind.DEPENDENCY}
    assert all(edge.kind == RelationshipKind.IMPORTS for edge in edges)


def test_subgraph_applies_a_node_limit_closest_to_focus_first() -> None:
    # Ten files directly connected to the repository root at depth 1 - more
    # than the limit below, so truncation must kick in.
    parsed_files = tuple(
        ParserEngine().parse(Path(f"module_{index}.py"), "python", f"class Service_{index}:\n    pass\n")
        for index in range(10)
    )
    graph = KnowledgeGraphBuilder().build("repo-1", parsed_files)

    nodes, edges, truncated = graph.subgraph("repository:repo-1", depth=1, limit=5)

    assert len(nodes) == 5
    assert truncated is True
    allowed_ids = {node.id for node in nodes}
    assert all(edge.source_id in allowed_ids and edge.target_id in allowed_ids for edge in edges)


def test_subgraph_reports_not_truncated_when_everything_fits() -> None:
    graph = _repo_graph()

    nodes, _, truncated = graph.subgraph("repository:repo-1", depth=2, limit=100)

    assert truncated is False
    assert len(nodes) < 100


def test_subgraph_returns_empty_for_an_unknown_focus() -> None:
    graph = _repo_graph()

    nodes, edges, truncated = graph.subgraph("nonexistent", depth=2)

    assert nodes == ()
    assert edges == ()
    assert truncated is False


def test_graph_rejects_relationships_to_unknown_entities() -> None:
    from ai_software_engineer.knowledge_graph.model import (
        Entity,
        KnowledgeGraph,
        Relationship,
    )

    graph = KnowledgeGraph()
    graph.add_entity(Entity("file:main.py", EntityKind.FILE, "main.py"))

    try:
        graph.add_relationship(
            Relationship("file:main.py", RelationshipKind.CONTAINS, "missing")
        )
    except KeyError as error:
        assert "Unknown target entity" in str(error)
    else:
        raise AssertionError("Expected unknown relationship target to fail")
