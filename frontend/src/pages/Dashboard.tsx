import { Card, Col, Empty, List, Row, Tag, Timeline, Typography } from "antd";
import type { ReactNode } from "react";
import {
  CalendarOutlined,
  CheckSquareOutlined,
  DatabaseOutlined,
  DownloadOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { answerReview, getDashboard } from "../api";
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
  return <Tag color={STATUS_COLORS[status] ?? "default"}>{status}</Tag>;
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
  icon: ReactNode;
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

export default function Dashboard() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: getDashboard,
    refetchInterval: 15000,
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

  return (
    <div>
      <div style={{ marginBottom: 18 }}>
        <div className="page-title">
          {greeting()}，继续沉淀知识
          <span style={{ fontWeight: 400, fontSize: 14, color: "#8b93a7", marginLeft: 10 }}>
            {d?.date ?? ""}
          </span>
        </div>
        <div className="page-subtitle">今日待办、日程、复习与最新笔记，一页尽览</div>
      </div>

      <Row gutter={14}>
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

      <Row gutter={14} style={{ marginTop: 16 }}>
        <Col span={12}>
          <Card title="今日待办" size="small" className="gm-card" loading={isLoading}>
            {pendingToday.length === 0 && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无今日待办，享受清爽的一天" />}
            <List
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
          </Card>

          <Card
            title="今日复习"
            size="small"
            className="gm-card"
            style={{ marginTop: 14 }}
            loading={isLoading}
            extra={<Tag color="purple">艾宾浩斯 1/2/4/7/15 天</Tag>}
          >
            {reviews.length === 0 && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无到期复习，保持节奏" />}
            <List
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
                    title={r.knowledge_point}
                    description={
                      <span>
                        来自「{r.note_title}」 ·{" "}
                        <Tag color="geekblue" style={{ marginLeft: 4 }}>
                          第 {r.interval_stage + 1} 轮
                        </Tag>
                        到期 {r.due_date}
                      </span>
                    }
                  />
                </List.Item>
              )}
            />
          </Card>

          <Card title="最近解析任务" size="small" className="gm-card" style={{ marginTop: 14 }} loading={isLoading}>
            {d?.recent_jobs.length === 0 && (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有解析任务，去「视频解析」导入视频吧" />
            )}
            <List
              dataSource={d?.recent_jobs ?? []}
              renderItem={(j: ParseJob) => (
                <List.Item>
                  <List.Item.Meta title={j.title || "(未命名)"} description={new Date(j.created_at).toLocaleString("zh-CN")} />
                  <StatusBadge status={j.status} />
                </List.Item>
              )}
            />
          </Card>
        </Col>

        <Col span={12}>
          <Card title="今日日程" size="small" className="gm-card" loading={isLoading}>
            {(d?.events_today.length ?? 0) === 0 && (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="今天暂无日程安排" />
            )}
            <Timeline
              items={(d?.events_today ?? []).map((e) => ({
                children: (
                  <div>
                    <b>{e.title}</b>
                    <div style={{ color: "#999", fontSize: 12 }}>
                      {e.all_day ? "全天" : new Date(e.start_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}
                      {e.source === "parse" && <Tag style={{ marginLeft: 8 }} color="purple">来自视频解析</Tag>}
                    </div>
                  </div>
                ),
              }))}
            />
          </Card>

          <Card title="最近笔记" size="small" className="gm-card" style={{ marginTop: 14 }} loading={isLoading}>
            {(d?.recent_notes.length ?? 0) === 0 && (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="知识库还是空的" />
            )}
            <List
              dataSource={d?.recent_notes ?? []}
              renderItem={(n) => (
                <List.Item>
                  <List.Item.Meta
                    title={n.title}
                    description={
                      <span>
                        {n.tags.map((t) => (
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
          </Card>
        </Col>
      </Row>
    </div>
  );
}
