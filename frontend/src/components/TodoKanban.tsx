/** 待办看板视图：待办/进行中/已完成 三列，原生 HTML5 拖拽（零依赖）。 */

import { useState } from "react";
import { Empty, Tag } from "antd";
import type { Todo } from "../api/types";

const COLUMNS: { key: string; label: string; color: string }[] = [
  { key: "pending", label: "待办", color: "#8b93a7" },
  { key: "in_progress", label: "进行中", color: "#d46b08" },
  { key: "done", label: "已完成", color: "#52c41a" },
];

const PRIORITY_LABELS: Record<string, string> = { high: "高", medium: "中", low: "低" };

export function TodoKanban({
  todos,
  onStatusChange,
  projectName,
}: {
  todos: Todo[];
  onStatusChange: (id: string, status: string) => void;
  projectName?: (projectId: string | null) => string | undefined;
}) {
  const [dragId, setDragId] = useState<string | null>(null);
  const [overCol, setOverCol] = useState<string | null>(null);

  function drop(colKey: string) {
    if (dragId) onStatusChange(dragId, colKey);
    setDragId(null);
    setOverCol(null);
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12 }}>
      {COLUMNS.map((col) => {
        const items = todos.filter((t) => t.status === col.key);
        return (
          <div
            key={col.key}
            className={`kanban-col${overCol === col.key ? " drag-over" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setOverCol(col.key);
            }}
            onDragLeave={() => setOverCol((c) => (c === col.key ? null : c))}
            onDrop={() => drop(col.key)}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
              <span style={{ fontWeight: 700, fontSize: 13 }}>{col.label}</span>
              <Tag style={{ marginInlineEnd: 0 }}>{items.length}</Tag>
            </div>
            {items.length === 0 && (
              <div style={{ color: "var(--gm-text-sub)", fontSize: 12, textAlign: "center", padding: "16px 0" }}>
                拖拽任务到这里
              </div>
            )}
            {items.map((t) => (
              <div
                key={t.id}
                className={`kanban-card${dragId === t.id ? " dragging" : ""}`}
                draggable
                onDragStart={() => setDragId(t.id)}
                onDragEnd={() => setDragId(null)}
              >
                <div>{t.title}</div>
                <div style={{ marginTop: 4, display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                  <Tag color={t.priority === "high" ? "red" : t.priority === "low" ? "blue" : "orange"} style={{ fontSize: 11, marginInlineEnd: 0 }}>
                    {PRIORITY_LABELS[t.priority] ?? t.priority}
                  </Tag>
                  {t.due_at && (
                    <span style={{ fontSize: 11, color: "var(--gm-text-sub)" }}>
                      {new Date(t.due_at).toLocaleDateString("zh-CN")}
                    </span>
                  )}
                  {projectName?.(t.project_id) && (
                    <span style={{ fontSize: 11, color: "#4f6ef2" }}>
                      {projectName(t.project_id)}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        );
      })}
    </div>
  );
}
