import { Card, Col, Empty, List, Row, Statistic, Tag, Timeline, Typography } from "antd";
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

export default function Dashboard() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: getDashboard,
    refetchInterval: 15000,
  });

  const d: DashboardData | undefined = data;
  const pendingToday = d?.todos_today.filter((t) => t.status === "pending") ?? [];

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
      <Typography.Title level={3} style={{ marginTop: 0 }}>
        今日概览 · {d?.date ?? ""}
      </Typography.Title>

      <Row gutter={16}>
        <Col span={6}>
          <Card size="small">
            <Statistic title="待办（今日到期/逾期）" value={pendingToday.length} />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic title="今日日程" value={d?.events_today.length ?? 0} />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic title="知识库笔记" value={d?.note_count ?? 0} />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic title="解析任务（最近）" value={d?.recent_jobs.length ?? 0} />
          </Card>
        </Col>
      </Row>

      <Row gutter={16} style={{ marginTop: 16 }}>
        <Col span={12}>
          <Card title="今日待办" size="small" loading={isLoading}>
            {pendingToday.length === 0 && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无今日待办" />}
            <List
              dataSource={pendingToday}
              renderItem={(t) => (
                <List.Item>
                  <List.Item.Meta
                    avatar={
                      <a onClick={() => toggleTodo(t)} style={{ fontSize: 18 }} title="标记完成">
                        ☐
                      </a>
                    }
                    title={t.title}
                    description={
                      <span>
                        {t.due_at && new Date(t.due_at) < new Date() && (
                          <Tag color="red">已逾期</Tag>
                        )}
                        <Tag>{t.priority}</Tag>
                        {t.due_at ? `截止 ${new Date(t.due_at).toLocaleString("zh-CN")}` : ""}
                      </span>
                    }
                  />
                </List.Item>
              )}
            />
          </Card>

          <Card
            title={`今日复习（${(d?.reviews_due ?? []).length}）`}
            size="small"
            style={{ marginTop: 16 }}
            loading={isLoading}
            extra={<Tag>艾宾浩斯 1/2/4/7/15 天</Tag>}
          >
            {(d?.reviews_due.length ?? 0) === 0 && (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无到期复习" />
            )}
            <List
              dataSource={d?.reviews_due ?? []}
              renderItem={(r) => (
                <List.Item
                  actions={[
                    <a key="pass" onClick={() => answerMut.mutate({ id: r.id, result: "pass" })}>
                      记住了
                    </a>,
                    <a key="fail" style={{ color: "#cf1322" }} onClick={() => answerMut.mutate({ id: r.id, result: "fail" })}>
                      忘了
                    </a>,
                  ]}
                >
                  <List.Item.Meta
                    title={r.knowledge_point}
                    description={`来自「${r.note_title}」 · 第 ${r.interval_stage + 1} 轮 · 到期 ${r.due_date}`}
                  />
                </List.Item>
              )}
            />
          </Card>

          <Card title="最近解析任务" size="small" style={{ marginTop: 16 }} loading={isLoading}>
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
          <Card title="今日日程" size="small" loading={isLoading}>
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
                      {e.source === "parse" && <Tag style={{ marginLeft: 8 }}>来自视频解析</Tag>}
                    </div>
                  </div>
                ),
              }))}
            />
          </Card>

          <Card title="最近笔记" size="small" style={{ marginTop: 16 }} loading={isLoading}>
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
