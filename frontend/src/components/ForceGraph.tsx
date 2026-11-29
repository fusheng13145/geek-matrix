import { useEffect, useMemo, useRef } from "react";

export interface GraphNode {
  id: string;
  label: string;
  type: string;
  size?: number;
  status?: string;
}
export interface GraphEdge {
  source: string;
  target: string;
}

/**
 * 零依赖 SVG 力导向图：离线迭代物理布局（斥力 + 弹簧 + 向心力），适合 <200 节点。
 */
export function ForceGraph({
  nodes,
  edges,
  width = 680,
  height = 480,
  onNodeClick,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
  width?: number;
  height?: number;
  onNodeClick?: (node: GraphNode) => void;
}) {
  const svgRef = useRef<SVGSVGElement>(null);

  const layout = useMemo(() => {
    const n = nodes.length;
    if (n === 0) return { positions: new Map<string, { x: number; y: number }>() };
    const positions = new Map<string, { x: number; y: number }>();
    const R = Math.min(width, height) * 0.36;
    nodes.forEach((node, i) => {
      const angle = (2 * Math.PI * i) / n;
      positions.set(node.id, {
        x: width / 2 + R * Math.cos(angle),
        y: height / 2 + R * Math.sin(angle),
      });
    });

    const adjacency = new Map<string, string[]>();
    edges.forEach((e) => {
      adjacency.set(e.source, [...(adjacency.get(e.source) ?? []), e.target]);
      adjacency.set(e.target, [...(adjacency.get(e.target) ?? []), e.source]);
    });

    const ITER = 300;
    const repulse = 2600;
    const spring = 0.02;
    const gravity = 0.015;
    for (let iter = 0; iter < ITER; iter++) {
      // 斥力
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const a = positions.get(nodes[i].id)!;
          const b = positions.get(nodes[j].id)!;
          let dx = a.x - b.x;
          let dy = a.y - b.y;
          const dist2 = Math.max(dx * dx + dy * dy, 100);
          const dist = Math.sqrt(dist2);
          const f = repulse / dist2;
          dx = (dx / dist) * f;
          dy = (dy / dist) * f;
          a.x += dx;
          a.y += dy;
          b.x -= dx;
          b.y -= dy;
        }
      }
      // 弹簧
      for (const e of edges) {
        const a = positions.get(e.source);
        const b = positions.get(e.target);
        if (!a || !b) continue;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
        const target = 110;
        const f = (dist - target) * spring;
        a.x += (dx / dist) * f;
        a.y += (dy / dist) * f;
        b.x -= (dx / dist) * f;
        b.y -= (dy / dist) * f;
      }
      // 向心 + 边界
      for (const node of nodes) {
        const p = positions.get(node.id)!;
        p.x += (width / 2 - p.x) * gravity;
        p.y += (height / 2 - p.y) * gravity;
        p.x = Math.max(50, Math.min(width - 50, p.x));
        p.y = Math.max(28, Math.min(height - 28, p.y));
      }
    }
    return { positions };
  }, [nodes, edges, width, height]);

  // 无交互也要保持引用可用
  useEffect(() => {
    svgRef.current?.setAttribute("viewBox", `0 0 ${width} ${height}`);
  }, [width, height]);

  if (nodes.length === 0) return null;
  const isTag = (t: string) => t === "tag";

  return (
    <svg ref={svgRef} width={width} height={height} style={{ background: "#fafafa", borderRadius: 8 }}>
      {edges.map((e, i) => {
        const a = layout.positions.get(e.source);
        const b = layout.positions.get(e.target);
        if (!a || !b) return null;
        return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#c9d2f0" strokeWidth={1} />;
      })}
      {nodes.map((node) => {
        const p = layout.positions.get(node.id);
        if (!p) return null;
        const tag = isTag(node.type);
        const r = tag ? Math.min(9, 4 + (node.size ?? 0)) : 6 + (node.size ?? 0) * 0.3;
        return (
          <g
            key={node.id}
            onClick={() => onNodeClick?.(node)}
            style={{ cursor: onNodeClick ? "pointer" : "default" }}
          >
            <circle
              cx={p.x}
              cy={p.y}
              r={r}
              fill={tag ? "#7c5cff" : node.status === "draft" ? "#faad14" : "#4f6ef2"}
              opacity={0.9}
            />
            <text x={p.x + r + 3} y={p.y + 4} fontSize={11} fill={tag ? "#7c5cff" : "#333"}>
              {node.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
