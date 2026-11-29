import { Button, Card, Col, Empty, Input, List, Progress, Row, Segmented, Tag, Timeline, Typography } from "antd";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import {
  CalendarOutlined,
  CheckSquareOutlined,
  DatabaseOutlined,
  DeleteOutlined,
  DownloadOutlined,
  LinkOutlined,
  PlusOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { answerReview, createNote, createTodo, getDashboard, listProjects, weeklyStats } from "../api";
import { useNavigate } from "react-router-dom";
import { PomodoroCard } from "../components/PomodoroCard";
import { HabitsCard } from "../components/HabitsCard";
import { HeatmapGrid } from "../components/HeatmapGrid";
import { parseStatusLabel } from "../utils/labels";
import type { DashboardData } from "../api/types";
import type { ParseJob, Todo } from "../api/types";

const STATUS_COLORS: Record<string, string> = {
  PENDING: "default",
  EXTRACTING: "processing",
  TRANSCRIBING: "processing",
  ANALYZING: "processing",
  COMPLETED: "success",
  FAILED: "error",
};

function StatusBadge({ status }: { status: string }) {
  return <Tag color={STATUS_COLORS[status] ?? "default"}>{parseStatusLabel(status)}</Tag>;
}

function greeting() {
  const h = new Date().getHours();
  if (h < 6) return "夜深了";
  if (h < 12) return "早上好";
  if (h < 14) return "中午好";
  if (h < 18) return "下午好";
  return "晚上好";
}

function StatCard({
  icon,
  tint,
  value,
  label,
}: {
  icon: React.ReactNode;
  tint: { bg: string; fg: string };
  value: number | string;
  label: string;
}) {
  return (
    <Card size="small" className="stat-card gm-card">
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <div className="stat-icon" style={{ background: tint.bg, color: tint.fg }}>
          {icon}
        </div>
        <div>
          <div className="stat-value">{value}</div>
          <div className="stat-label">{label}</div>
        </div>
      </div>
    </Card>
  );
}

function EmptyHint({ text }: { text: string }) {
  return (
    <div className="compact-empty">
      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={text} />
    </div>
  );
}

export default function Dashboard() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: getDashboard,
    refetchInterval: 15000,
  });
  const { data: heatmap } = useQuery({ queryKey: ["heatmap"], queryFn: () => weeklyStats(182) });
  const navigate = useNavigate();
  const { data: activeProjects = [] } = useQuery({
    queryKey: ["projects"],
    queryFn: () => listProjects({ status: "active" }),
  });

  const d: DashboardData | undefined = data;
  const pendingToday = d?.todos_today.filter((t) => t.status === "pending") ?? [];
  const reviews = d?.reviews_due ?? [];

  async function toggleTodo(todo: Todo) {
    await fetch(`/api/todos/${todo.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: todo.status === "pending" ? "done" : "pending" }),
    });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  }

  const answerMut = useMutation({
    mutationFn: ({ id, result }: { id: string; result: "pass" | "fail" }) => answerReview(id, result),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dashboard"] }),
  });

  // ---- 日常：时钟 / 速记 / 常用链接 ----
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 30000);
    return () => clearInterval(timer);
  }, []);

  const [quickMode, setQuickMode] = useState<"todo" | "memo">("todo");
  const [quickText, setQuickText] = useState("");
  const [quickSaving, setQuickSaving] = useState(false);

  async function quickSave() {
    const text = quickText.trim();
    if (!text) return;
    setQuickSaving(true);
    try {
      if (quickMode === "todo") {
        await createTodo({ title: text.slice(0, 200) });
      } else {
        await createNote({
          title: text.split("\n")[0].slice(0, 30) || "速记",
          content: text,
          tags: ["速记"],
        });
      }
      setQuickText("");
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["todos"] });
      qc.invalidateQueries({ queryKey: ["notes"] });
    } finally {
      setQuickSaving(false);
    }
  }

  const [links, setLinks] = useState<{ name: string; url: string }[]>(() => {
    try {
      return JSON.parse(localStorage.getItem("gm_links") || "[]");
    } catch {
      return [];
    }
  });
  const [linkName, setLinkName] = useState("");
  const [linkUrl, setLinkUrl] = useState("");
  const [showLinkForm, setShowLinkForm] = useState(false);

  function saveLinks(next: { name: string; url: string }[]) {
    setLinks(next);
    localStorage.setItem("gm_links", JSON.stringify(next));
  }

  function addLink() {
    const name = linkName.trim() || linkUrl.trim().replace(/^https?:\/\//, "").split("/")[0];
    const url = linkUrl.trim();
    if (!url || !/^https?:\/\//.test(url)) return;
    saveLinks([...links, { name, url }]);
    setLinkName("");
    setLinkUrl("");
    setShowLinkForm(false);
  }

  return (
    <div>
      <div style={{ marginBottom: 16, display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
        <span className="page-title">
          {greeting()}，继续沉淀知识
        </span>
        <span className="page-subtitle" style={{ marginTop: 0 }}>
          {d?.date ?? ""} · 今日待办、日程、复习与最新笔记一页尽览
        </span>
        <span
          style={{
            marginLeft: "auto",
            fontFamily: "ui-monospace, monospace",
            fontSize: 20,
            color: "#3b5bdb",
            fontWeight: 600,
          }}
        >
          {now.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}
        </span>
      </div>

      <Row gutter={[14, 14]}>
        <Col span={6}>
          <StatCard icon={<CheckSquareOutlined />} tint={{ bg: "#e8edff", fg: "#3b5bdb" }} value={pendingToday.length} label="待办（今日到期/逾期）" />
        </Col>
        <Col span={6}>
          <StatCard icon={<CalendarOutlined />} tint={{ bg: "#f0e8ff", fg: "#7c5cff" }} value={d?.events_today.length ?? 0} label="今日日程" />
        </Col>
        <Col span={6}>
          <StatCard icon={<DatabaseOutlined />} tint={{ bg: "#e6f7f2", fg: "#0e9f74" }} value={d?.note_count ?? 0} label="知识库笔记" />
        </Col>
        <Col span={6}>
          <StatCard icon={<DownloadOutlined />} tint={{ bg: "#fff2e6", fg: "#d46b08" }} value={d?.recent_jobs.length ?? 0} label="解析任务（最近）" />
        </Col>
      </Row>

      {/* 速记栏：回车即建待办或速记笔记 */}
      <Card size="small" className="gm-card" style={{ marginTop: 14 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Segmented
            value={quickMode}
            onChange={(v) => setQuickMode(v as "todo" | "memo")}
            options={[
              { value: "todo", label: "记待办" },
              { value: "memo", label: "存速记" },
            ]}
          />
          <Input
            placeholder={
              quickMode === "todo"
                ? "输入待办事项，回车快速添加…"
                : "随手记录想法，回车存为速记笔记（自动打 #速记 标签）…"
            }
            value={quickText}
            onChange={(e) => setQuickText(e.target.value)}
            onPressEnter={quickSave}
            suffix={
              <a onClick={quickSave} style={{ whiteSpace: "nowrap" }}>
                {quickSaving ? "保存中…" : "回车保存"}
              </a>
            }
          />
        </div>
      </Card>

      {/* 主列 + 侧栏：左侧放需要宽度的工作区，右侧放轻量速览 */}
      <Row gutter={[14, 14]} style={{ marginTop: 4 }} align="top">
        <Col span={16}>
          {activeProjects.length > 0 && (
            <Card
              title={`进行中项目 · ${activeProjects.length}`}
              size="small"
              className="gm-card"
              style={{ marginBottom: 14 }}
            >
              {activeProjects.slice(0, 4).map((pj) => {
                const pct = pj.todos_total > 0 ? Math.round((pj.todos_done / pj.todos_total) * 100) : 0;
                return (
                  <div key={pj.id} style={{ marginBottom: 10 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span style={{ fontWeight: 600, fontSize: 13 }}>{pj.name}</span>
                      <span style={{ marginLeft: "auto", fontSize: 11, color: "#8b93a7" }}>
                        {pj.todos_done}/{pj.todos_total} 任务
                      </span>
                    </div>
                    <Progress percent={pct} size="small" showInfo={false} />
                  </div>
                );
              })}
              <a onClick={() => navigate("/projects")} style={{ fontSize: 12 }}>
                查看全部项目 →
              </a>
            </Card>
          )}

          <Card title="今日待办" size="small" className="gm-card" loading={isLoading}>
            {pendingToday.length === 0 ? (
              <EmptyHint text="暂无今日待办" />
            ) : (
              <List
                size="small"
                dataSource={pendingToday}
                renderItem={(t) => (
                  <List.Item
                    actions={[
                      <a key="done" onClick={() => toggleTodo(t)}>
                        标记完成
                      </a>,
                    ]}
                  >
                    <List.Item.Meta
                      title={
                        <span>
                          {t.due_at && new Date(t.due_at) < new Date() && <Tag color="red">已逾期</Tag>}
                          {t.title}
                        </span>
                      }
                      description={
                        <span>
                          <Tag color={t.priority === "high" ? "red" : t.priority === "low" ? "blue" : "orange"}>
                            {t.priority === "high" ? "高" : t.priority === "low" ? "低" : "中"}优先级
                          </Tag>
                          {t.due_at ? `截止 ${new Date(t.due_at).toLocaleString("zh-CN")}` : ""}
                        </span>
                      }
                    />
                  </List.Item>
                )}
              />
            )}
          </Card>

          <WeeklyCard />

          <Card
            title={`最近解析任务${(d?.recent_jobs.length ?? 0) ? ` · ${d?.recent_jobs.length}` : ""}`}
            size="small"
            className="gm-card"
            style={{ marginTop: 14 }}
            loading={isLoading}
          >
            {(d?.recent_jobs.length ?? 0) === 0 ? (
              <EmptyHint text="还没有解析任务，去「视频解析」导入视频吧" />
            ) : (
              <List
                size="small"
                dataSource={d?.recent_jobs ?? []}
                renderItem={(j: ParseJob) => (
                  <List.Item>
                    <List.Item.Meta
                      title={j.title || "(未命名)"}
                      description={new Date(j.created_at).toLocaleString("zh-CN")}
                    />
                    <StatusBadge status={j.status} />
                  </List.Item>
                )}
              />
            )}
          </Card>

          <Card title="最近笔记" size="small" className="gm-card" style={{ marginTop: 14 }} loading={isLoading}>
            {(d?.recent_notes.length ?? 0) === 0 ? (
              <EmptyHint text="知识库还是空的" />
            ) : (
              <List
                size="small"
                dataSource={d?.recent_notes ?? []}
                renderItem={(n) => (
                  <List.Item>
                    <List.Item.Meta
                      title={n.title}
                      description={
                        <span>
                          {n.tags.slice(0, 4).map((t) => (
                            <Tag key={t} style={{ marginInlineEnd: 4 }}>
                              #{t}
                            </Tag>
                          ))}
                          <span style={{ color: "#999" }}>{new Date(n.updated_at).toLocaleString("zh-CN")}</span>
                        </span>
                      }
                    />
                    {n.status === "draft" && <Tag color="orange">待确认</Tag>}
                  </List.Item>
                )}
              />
            )}
          </Card>
        </Col>

        <Col span={8}>
          <HabitsCard />

          <Card
            title="今日复习"
            size="small"
            className="gm-card"
            style={{ marginTop: 14 }}
            loading={isLoading}
            extra={<Tag color="purple">1/2/4/7/15 天</Tag>}
          >
            {reviews.length === 0 ? (
              <EmptyHint text="暂无到期复习" />
            ) : (
              <List
                size="small"
                dataSource={reviews}
                renderItem={(r) => (
                  <List.Item
                    actions={[
                      <a key="pass" style={{ color: "#0e9f74", fontWeight: 600 }} onClick={() => answerMut.mutate({ id: r.id, result: "pass" })}>
                        记住了
                      </a>,
                      <a key="fail" style={{ color: "#cf1322" }} onClick={() => answerMut.mutate({ id: r.id, result: "fail" })}>
                        忘了
                      </a>,
                    ]}
                  >
                    <List.Item.Meta
                      title={<Typography.Text style={{ fontSize: 13 }}>{r.knowledge_point}</Typography.Text>}
                      description={`「${r.note_title}」 · 第 ${r.interval_stage + 1} 轮`}
                    />
                  </List.Item>
                )}
              />
            )}
          </Card>

          <Card title="今日日程" size="small" className="gm-card" style={{ marginTop: 14 }} loading={isLoading}>
            {(d?.events_today.length ?? 0) === 0 ? (
              <EmptyHint text="今天暂无日程安排" />
            ) : (
              <Timeline
                items={(d?.events_today ?? []).map((e) => ({
                  children: (
                    <div>
                      <b style={{ fontSize: 13 }}>{e.title}</b>
                      <div style={{ color: "#999", fontSize: 12 }}>
                        {e.all_day ? "全天" : new Date(e.start_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}
                        {e.source === "parse" && <Tag style={{ marginLeft: 8 }} color="purple">来自解析</Tag>}
                      </div>
                    </div>
                  ),
                }))}
              />
            )}
          </Card>

          <div style={{ marginTop: 14 }}>
            <PomodoroCard />
          </div>

          <Card title="记录热力图" size="small" className="gm-card" style={{ marginTop: 14 }}>
            <HeatmapGrid days={(heatmap?.days ?? []).map((d) => ({ date: d.date, notes: d.notes }))} />
          </Card>

          <Card
            title={
              <span>
                <LinkOutlined style={{ marginRight: 6 }} />
                常用链接
              </span>
            }
            size="small"
            className="gm-card"
            style={{ marginTop: 14 }}
            extra={
              <a onClick={() => setShowLinkForm(!showLinkForm)}>
                <PlusOutlined /> 添加
              </a>
            }
          >
            {links.length === 0 && !showLinkForm && (
              <EmptyHint text="添加常用网站，一键直达" />
            )}
            {showLinkForm && (
              <div style={{ display: "flex", gap: 6, marginBottom: 8 }}>
                <Input size="small" placeholder="名称（可留空）" value={linkName} onChange={(e) => setLinkName(e.target.value)} />
                <Input size="small" placeholder="https://…" value={linkUrl} onChange={(e) => setLinkUrl(e.target.value)} onPressEnter={addLink} />
                <Button size="small" type="primary" onClick={addLink}>确定</Button>
              </div>
            )}
            {links.map((l, i) => (
              <div
                key={i}
                style={{ display: "flex", alignItems: "center", padding: "5px 0", borderBottom: "1px solid #f5f5f5" }}
              >
                <a href={l.url} target="_blank" rel="noreferrer" style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {l.name}
                </a>
                <a
                  style={{ color: "#cf1322", marginLeft: 8 }}
                  onClick={(e) => {
                    e.preventDefault();
                    saveLinks(links.filter((_, idx) => idx !== i));
                  }}
                >
                  <DeleteOutlined />
                </a>
              </div>
            ))}
          </Card>
        </Col>
      </Row>
    </div>
  );
}

/** 本周数据：近 7 天笔记/待办/解析迷你柱状图（纯 CSS，无图表库） */
function WeeklyCard() {
  const { data } = useQuery({ queryKey: ["weeklyStats"], queryFn: () => weeklyStats(7) });
  const days = data?.days ?? [];
  const totals = data?.totals;
  const maxVal = Math.max(1, ...days.flatMap((d) => [d.notes, d.todos_done, d.jobs]));

  return (
    <Card
      title="本周数据"
      size="small"
      className="gm-card"
      extra={
        totals && (
          <span style={{ fontSize: 12, color: "#8b93a7" }}>
            笔记 {totals.notes} · 完成待办 {totals.todos_done} · 解析 {totals.jobs}
          </span>
        )
      }
    >
      <div style={{ display: "flex", gap: 8, alignItems: "flex-end", height: 96 }}>
        {days.map((d) => (
          <div key={d.date} style={{ flex: 1, textAlign: "center" }}>
            <div style={{ display: "flex", gap: 2, alignItems: "flex-end", height: 64, justifyContent: "center" }}>
              {[
                { v: d.notes, c: "#0e9f74", t: "笔记" },
                { v: d.todos_done, c: "#4f6ef2", t: "待办" },
                { v: d.jobs, c: "#d46b08", t: "解析" },
              ].map((bar, i) => (
                <div
                  key={i}
                  title={`${bar.t}: ${bar.v}`}
                  style={{
                    width: 9,
                    height: Math.max(3, (bar.v / maxVal) * 60),
                    background: bar.c,
                    borderRadius: 3,
                    opacity: bar.v ? 1 : 0.25,
                  }}
                />
              ))}
            </div>
            <div style={{ fontSize: 11, color: "#8b93a7", marginTop: 4 }}>{d.date.slice(5)}</div>
          </div>
        ))}
      </div>
    </Card>
  );
}
