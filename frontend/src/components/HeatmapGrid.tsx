/** 记录热力图：近 N 周笔记活跃可视化（借鉴 Memos/GitHub 贡献图，纯 CSS 实现）。 */

import { Tooltip } from "antd";
import { useMemo } from "react";

const LEVEL_COLORS = ["#eef0f6", "#c7d2fe", "#a5b4fc", "#818cf8", "#4f6ef2"];

function levelOf(count: number): number {
  if (count <= 0) return 0;
  if (count === 1) return 1;
  if (count <= 2) return 2;
  if (count <= 4) return 3;
  return 4;
}

export function HeatmapGrid({ days }: { days: { date: string; notes: number }[] }) {
  const columns = useMemo(() => {
    // days 为从 start 到今天连续的日期数组；按周（周一开头）分列，末尾补齐
    if (days.length === 0) return [];
    const cols: ({ date: string; notes: number } | null)[][] = [];
    let col: ({ date: string; notes: number } | null)[] = [];
    for (const d of days) {
      const date = new Date(d.date + "T00:00:00");
      const weekday = (date.getDay() + 6) % 7; // 周一=0
      if (weekday === 0 && col.length > 0) {
        cols.push(col);
        col = [];
      }
      while (col.length < weekday) col.push(null);
      col.push({ date: d.date, notes: d.notes });
    }
    if (col.length > 0) {
      while (col.length < 7) col.push(null);
      cols.push(col);
    }
    return cols;
  }, [days]);

  const total = days.reduce((acc, d) => acc + d.notes, 0);

  return (
    <div>
      <div style={{ display: "flex", gap: 3, overflowX: "auto", paddingBottom: 4 }}>
        {columns.map((col, ci) => (
          <div key={ci} style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            {col.map((cell, ri) =>
              cell ? (
                <Tooltip key={ri} title={`${cell.date}：${cell.notes} 篇`}>
                  <div
                    style={{
                      width: 11,
                      height: 11,
                      borderRadius: 2,
                      background: LEVEL_COLORS[levelOf(cell.notes)],
                      cursor: "default",
                    }}
                  />
                </Tooltip>
              ) : (
                <div key={ri} style={{ width: 11, height: 11 }} />
              ),
            )}
          </div>
        ))}
      </div>
      <div style={{ fontSize: 11, color: "#8b93a7", marginTop: 6, display: "flex", alignItems: "center", gap: 6 }}>
        <span>近 {columns.length} 周 · 共 {total} 篇</span>
        <span style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 3 }}>
          少
          {LEVEL_COLORS.map((c) => (
            <span key={c} style={{ width: 9, height: 9, borderRadius: 2, background: c, display: "inline-block" }} />
          ))}
          多
        </span>
      </div>
    </div>
  );
}
