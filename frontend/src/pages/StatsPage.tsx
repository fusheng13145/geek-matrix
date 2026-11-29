/** 数据统计页：汇总卡 + 按天柱状图 + 记录热力图 + 习惯完成率 + 项目进度。 */

import { useState } from "react";
import { Card, Col, Progress, Row, Segmented, Typography } from "antd";
import { useQuery } from "@tanstack/react-query";
import {
  listHabits,
  listProjects,
  weeklyStats,
} from "../api";
import { HeatmapGrid } from "../components/HeatmapGrid";
import { PomodoroCard } from "../components/PomodoroCard";

function loadFocusWeek(): { minutes: number; sessions: number } {
  try {
    const raw = JSON.parse(localStorage.getItem("gm_pomo") || "{}");
    const today = new Date().toISOString().slice(0, 10);
    if (raw.date === today) {
      return { minutes: raw.focusMinutes ?? 0, sessions: raw.sessions ?? 0 };
    }
  } catch {
    /* fallthrough */
  }
  return { minutes: 0, sessions: 0 };
}

export default function StatsPage() {
  const [days, setDays] = useState(7);
  const { data: stats } = useQuery({ queryKey: ["stats", days], queryFn: () => weeklyStats(days) });
  const { data: heatmap } = useQuery({ queryKey: ["heatmap"], queryFn: () => weeklyStats(182) });
  const { data: habits = [] } = useQuery({ queryKey: ["habits"], queryFn: listHabits });
  const { data: projects = [] } = useQuery({ queryKey: ["projects"], queryFn: () => listProjects({}) });
  const focus = loadFocusWeek();

  const maxVal = Math.max(1, ...(stats?.days ?? []).flatMap((d) => [d.notes, d.todos_done, d.jobs, d.events]));
  const totals = stats?.totals;
  const days7 = (stats?.days ?? []).slice(-7);

  return (
    <div>
      <div style={{ marginBottom: 16, display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div>
          <div className="page-title">数据统计</div>
          <div className="page-subtitle">你的努力都有记录：产出、习惯与项目进度全景</div>
        </div>
        <div style={{ flex: 1 }} />
        <Segmented
          value={days}
          onChange={(v) => setDays(v as number)}
          options={[
            { value: 7, label: "近 7 天" },
            { value: 30, label: "近 30 天" },
            { value: 90, label: "近 90 天" },
          ]}
        />
      </div>

      {/* 汇总卡 */}
      <Row gutter={[14, 14]}>
        <Col span={6}>
          <Card size="small" className="stat-card gm-card">
            <div className="stat-value">{totals?.notes ?? 0}</div>
            <div className="stat-label">新建笔记</div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" className="stat-card gm-card">
            <div className="stat-value">{totals?.todos_done ?? 0}</div>
            <div className="stat-label">完成待办</div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" className="stat-card gm-card">
            <div className="stat-value">{totals?.jobs ?? 0}</div>
            <div className="stat-label">解析任务</div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" className="stat-card gm-card">
            <div className="stat-value">{focus.sessions}</div>
            <div className="stat-label">今日番茄 · 专注 {focus.minutes} 分钟</div>
          </Card>
        </Col>
      </Row>

      {/* 按天柱状图 */}
      <Card title="产出趋势" size="small" className="gm-card" style={{ marginTop: 14 }}>
        <div style={{ display: "flex", gap: 6, alignItems: "flex-end", height: 140, overflowX: "auto" }}>
          {(stats?.days ?? []).map((d) => (
            <div key={d.date} style={{ flex: 1, minWidth: 28, textAlign: "center" }}>
              <div style={{ display: "flex", gap: 3, alignItems: "flex-end", height: 100, justifyContent: "center" }}>
                {[
                  { v: d.notes, c: "#0e9f74", t: "笔记" },
                  { v: d.todos_done, c: "#4f6ef2", t: "完成待办" },
                  { v: d.jobs, c: "#d46b08", t: "解析" },
                  { v: d.events, c: "#7c5cff", t: "日程" },
                ].map((bar, i) => (
                  <div
                    key={i}
                    title={`${bar.t}: ${bar.v}`}
                    style={{
                      width: 12,
                      height: Math.max(3, (bar.v / maxVal) * 90),
                      background: bar.c,
                      borderRadius: 3,
                      opacity: bar.v ? 1 : 0.22,
                    }}
                  />
                ))}
              </div>
              <div style={{ fontSize: 11, color: "var(--gm-text-sub)", marginTop: 4 }}>
                {days <= 7 ? d.date.slice(5) : d.date.slice(5, 7) + "月"}
              </div>
            </div>
          ))}
        </div>
        <div style={{ display: "flex", gap: 14, marginTop: 10, fontSize: 12, color: "var(--gm-text-sub)" }}>
          {[
            { c: "#0e9f74", t: "笔记" },
            { c: "#4f6ef2", t: "完成待办" },
            { c: "#d46b08", t: "解析" },
            { c: "#7c5cff", t: "日程" },
          ].map((l) => (
            <span key={l.t} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <span style={{ width: 10, height: 10, borderRadius: 2, background: l.c, display: "inline-block" }} />
              {l.t}
            </span>
          ))}
        </div>
      </Card>

      <Row gutter={[14, 14]} style={{ marginTop: 14 }}>
        <Col span={12}>
          <Card title="记录热力图（近半年）" size="small" className="gm-card">
            <HeatmapGrid days={(heatmap?.days ?? []).map((d) => ({ date: d.date, notes: d.notes }))} />
          </Card>
        </Col>
        <Col span={12}>
          <Card title="习惯完成率（近 7 天）" size="small" className="gm-card">
            {habits.length === 0 ? (
              <Typography.Text type="secondary">在「工作台 → 习惯打卡」中添加习惯后这里会展示完成率</Typography.Text>
            ) : (
              habits.map((h) => {
                const weekCount = h.recent_dates.filter((d) => d >= new Date(Date.now() - 6 * 86400000).toISOString().slice(0, 10)).length;
                const pct = Math.round((Math.min(weekCount, 7) / 7) * 100);
                return (
                  <div key={h.id} style={{ marginBottom: 8 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span>{h.icon}</span>
                      <span style={{ flex: 1 }}>{h.name}</span>
                      <span style={{ fontSize: 12, color: "var(--gm-text-sub)" }}>
                        {weekCount}/7 天 · 连击 {h.streak}
                      </span>
                    </div>
                    <div style={{ background: "var(--gm-border)", borderRadius: 4, height: 6, marginTop: 4 }}>
                      <div
                        style={{
                          width: `${pct}%`,
                          height: "100%",
                          borderRadius: 4,
                          background: h.color,
                          transition: "width .3s",
                        }}
                      />
                    </div>
                  </div>
                );
              })
            )}
          </Card>
        </Col>
      </Row>

      <Card title="项目进度汇总" size="small" className="gm-card" style={{ marginTop: 14 }}>
        {projects.filter((p) => p.status === "active").length === 0 ? (
          <Typography.Text type="secondary">暂无进行中的项目</Typography.Text>
        ) : (
          projects
            .filter((p) => p.status === "active")
            .map((p) => {
              const pct = p.todos_total > 0 ? Math.round((p.todos_done / p.todos_total) * 100) : 0;
              return (
                <div key={p.id} style={{ marginBottom: 12 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ fontWeight: 600, fontSize: 13 }}>{p.name}</span>
                    <span style={{ marginLeft: "auto", fontSize: 12, color: "var(--gm-text-sub)" }}>
                      {p.todos_done}/{p.todos_total}
                    </span>
                  </div>
                  <Progress percent={pct} size="small" showInfo={false} />
                </div>
              );
            })
        )}
      </Card>
    </div>
  );
}
