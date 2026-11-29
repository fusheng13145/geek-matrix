import { useState } from "react";
import {
  Button,
  Card,
  DatePicker,
  Form,
  Input,
  Popconfirm,
  Segmented,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dayjs, { Dayjs } from "dayjs";
import { createTodo, deleteTodo, listProjects, listTodos, updateTodo } from "../api";
import { TodoKanban } from "../components/TodoKanban";
import type { Todo } from "../api/types";

const PRIORITY_COLORS: Record<string, string> = { high: "red", medium: "orange", low: "blue" };
const PRIORITY_LABELS: Record<string, string> = { high: "高", medium: "中", low: "低" };

export default function Todos() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<string | undefined>();
  const [priority, setPriority] = useState<string | undefined>();
  const [view, setView] = useState<"list" | "kanban">("list");
  const [form] = Form.useForm();

  const { data: todos = [], isLoading } = useQuery({
    queryKey: ["todos", status, priority],
    queryFn: () => listTodos({ status, priority }),
  });

  const { data: projects = [] } = useQuery({ queryKey: ["projects"], queryFn: () => listProjects({}) });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["todos"] });

  const createMut = useMutation({
    mutationFn: createTodo,
    onSuccess: () => {
      form.resetFields();
      invalidate();
    },
  });
  const updateMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => updateTodo(id, body),
    onSuccess: invalidate,
  });
  const deleteMut = useMutation({
    mutationFn: deleteTodo,
    onSuccess: invalidate,
  });

  async function submit(values: { title: string; priority?: string; due_at?: Dayjs; project_id?: string; repeat?: string }) {
    await createMut.mutateAsync({
      title: values.title,
      priority: values.priority ?? "medium",
      due_at: values.due_at ? values.due_at.toISOString() : null,
      project_id: values.project_id || null,
      repeat: values.repeat || "none",
    });
  }

  return (
    <div style={{ maxWidth: 760 }}>
      <div style={{ marginBottom: 14 }}>
        <div className="page-title">待办清单</div>
        <div className="page-subtitle">今日要事与来自解析的行动项</div>
      </div>

      <Card size="small" style={{ marginBottom: 12 }}>
        <Form form={form} layout="inline" onFinish={submit}>
          <Form.Item name="title" rules={[{ required: true, message: "请输入待办内容" }]}>
            <Input placeholder="新增待办…" style={{ width: 300 }} onPressEnter={() => form.submit()} />
          </Form.Item>
          <Form.Item name="priority" initialValue="medium">
            <Select
              style={{ width: 90 }}
              options={[
                { value: "high", label: "高" },
                { value: "medium", label: "中" },
                { value: "low", label: "低" },
              ]}
            />
          </Form.Item>
          <Form.Item name="due_at">
            <DatePicker showTime placeholder="截止时间" />
          </Form.Item>
          <Form.Item name="project_id">
            <Select
              allowClear
              placeholder="所属项目"
              style={{ width: 150 }}
              options={projects.map((pj) => ({ value: pj.id, label: pj.name }))}
            />
          </Form.Item>
          <Form.Item name="repeat" initialValue="none">
            <Select
              style={{ width: 120 }}
              options={[
                { value: "none", label: "不循环" },
                { value: "daily", label: "每天" },
                { value: "weekly", label: "每周" },
              ]}
            />
          </Form.Item>
          <Form.Item>
            <Button type="primary" icon={<PlusOutlined />} htmlType="submit" loading={createMut.isPending}>
              添加
            </Button>
          </Form.Item>
        </Form>
      </Card>

      <Space style={{ marginBottom: 12 }}>
        <Segmented
          value={view}
          onChange={(v) => setView(v as "list" | "kanban")}
          options={[
            { value: "list", label: "列表" },
            { value: "kanban", label: "看板" },
          ]}
        />
        <Select
          allowClear
          placeholder="状态"
          style={{ width: 120 }}
          value={status}
          onChange={setStatus}
          options={[
            { value: "pending", label: "待办" },
            { value: "in_progress", label: "进行中" },
            { value: "done", label: "已完成" },
          ]}
        />
        <Select
          allowClear
          placeholder="优先级"
          style={{ width: 120 }}
          value={priority}
          onChange={setPriority}
          options={[
            { value: "high", label: "高" },
            { value: "medium", label: "中" },
            { value: "low", label: "低" },
          ]}
        />
      </Space>

      {view === "kanban" && (
        <TodoKanban
          todos={todos}
          onStatusChange={(id, st) => updateMut.mutate({ id, body: { status: st } })}
          projectName={(pid) => projects.find((pj) => pj.id === pid)?.name}
        />
      )}

      <Card loading={isLoading} size="small" hidden={view === "kanban"}>
        {todos.length === 0 && view === "list" && <Typography.Text type="secondary">暂无待办</Typography.Text>}
        {todos.map((t: Todo) => {
          const overdue = t.due_at && t.status === "pending" && dayjs(t.due_at).isBefore(dayjs());
          return (
            <div
              key={t.id}
              style={{
                display: "flex",
                alignItems: "center",
                padding: "10px 4px",
                borderBottom: "1px solid #f0f0f0",
              }}
            >
              <input
                type="checkbox"
                checked={t.status === "done"}
                onChange={() =>
                  updateMut.mutate({ id: t.id, body: { status: t.status === "pending" ? "done" : "pending" } })
                }
                style={{ marginRight: 10, transform: "scale(1.3)" }}
              />
              <div style={{ flex: 1 }}>
                <span
                  style={{
                    textDecoration: t.status === "done" ? "line-through" : "none",
                    color: t.status === "done" ? "#999" : "inherit",
                  }}
                >
                  {t.title}
                </span>
                {t.status === "in_progress" && (
                  <Tag style={{ marginLeft: 8 }} color="orange">
                    进行中
                  </Tag>
                )}
                {t.source === "parse" && (
                  <Tag style={{ marginLeft: 8 }} color="purple">
                    来自解析
                  </Tag>
                )}
                {t.project_id && (
                  <Tag style={{ marginLeft: 4 }} color="geekblue">
                    {projects.find((pj) => pj.id === t.project_id)?.name ?? "项目"}
                  </Tag>
                )}
                {t.repeat && t.repeat !== "none" && (
                  <Tag style={{ marginLeft: 4 }} color="cyan">
                    {t.repeat === "daily" ? "每天" : "每周"}
                  </Tag>
                )}
              </div>
              <Space>
                <Tag color={PRIORITY_COLORS[t.priority]}>{PRIORITY_LABELS[t.priority] ?? t.priority}</Tag>
                {t.due_at && (
                  <Typography.Text type={overdue ? "danger" : "secondary"} style={{ fontSize: 12 }}>
                    {dayjs(t.due_at).format("MM-DD HH:mm")}
                  </Typography.Text>
                )}
                <Popconfirm title="确认删除？" onConfirm={() => deleteMut.mutate(t.id)}>
                  <Button type="text" size="small" icon={<DeleteOutlined />} danger />
                </Popconfirm>
              </Space>
            </div>
          );
        })}
      </Card>
    </div>
  );
}
