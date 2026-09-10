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
