import { useMemo } from "react";
import {
  forceCenter,
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  SimulationNodeDatum,
} from "d3-force";

import { GraphEdge, GraphNode } from "./api";

type SimNode = GraphNode & SimulationNodeDatum;
type SimLink = { source: string; target: string };

const WIDTH = 760;
const HEIGHT = 420;
const SIMULATION_TICKS = 300;

export const KIND_COLORS: Record<string, string> = {
  repository: "#8ed6bd",
  file: "#7fb3e0",
  class: "#e3c178",
  function: "#d6a4e8",
  method: "#d6a4e8",
  dependency: "#63748b",
};

function layout(nodes: GraphNode[], edges: GraphEdge[]): SimNode[] {
  const simNodes: SimNode[] = nodes.map((node) => ({ ...node }));
  const simLinks: SimLink[] = edges
    .filter((edge) => nodes.some((n) => n.id === edge.source) && nodes.some((n) => n.id === edge.target))
    .map((edge) => ({ source: edge.source, target: edge.target }));

  const simulation = forceSimulation<SimNode>(simNodes)
    .force("charge", forceManyBody().strength(-220))
    .force(
      "link",
      forceLink<SimNode, SimLink>(simLinks)
        .id((node) => node.id)
        .distance(70),
    )
    .force("center", forceCenter(WIDTH / 2, HEIGHT / 2))
    .force("collide", forceCollide(28))
    .stop();

  for (let i = 0; i < SIMULATION_TICKS; i += 1) simulation.tick();
  return simNodes;
}

function shortLabel(name: string): string {
  const base = name.split("/").pop() ?? name;
  return base.length > 24 ? `${base.slice(0, 21)}...` : base;
}

type GraphProps = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  focusId: string;
  highlightQuery: string;
  onSelectNode: (node: GraphNode) => void;
};

export function Graph({ nodes, edges, focusId, highlightQuery, onSelectNode }: GraphProps) {
  const laidOut = useMemo(() => layout(nodes, edges), [nodes, edges]);
  const positioned = useMemo(() => new Map(laidOut.map((node) => [node.id, node])), [laidOut]);
  const query = highlightQuery.trim().toLowerCase();

  return (
    <svg className="graph-canvas" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Knowledge graph">
      {edges.map((edge, index) => {
        const source = positioned.get(edge.source);
        const target = positioned.get(edge.target);
        if (!source || !target) return null;
        return (
          <line
            key={`${edge.source}:${edge.target}:${index}`}
            x1={source.x ?? 0}
            y1={source.y ?? 0}
            x2={target.x ?? 0}
            y2={target.y ?? 0}
            className={`graph-edge graph-edge-${edge.kind}`}
          />
        );
      })}
      {laidOut.map((node) => {
        const dimmed = query.length > 0 && !node.name.toLowerCase().includes(query);
        return (
          <g
            key={node.id}
            transform={`translate(${node.x ?? 0}, ${node.y ?? 0})`}
            className={[
              "graph-node",
              node.id === focusId ? "graph-node-focus" : "",
              dimmed ? "graph-node-dimmed" : "",
            ]
              .filter(Boolean)
              .join(" ")}
            onClick={() => onSelectNode(node)}
          >
            <circle r={node.kind === "repository" ? 15 : 10} fill={KIND_COLORS[node.kind] ?? "#8191aa"} />
            <text x={14} y={4}>
              {shortLabel(node.name)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
