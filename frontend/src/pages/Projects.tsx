import { useState } from "react";
import { App as AntApp } from "antd";
import {
  Button,
  Card,
  Col,
  DatePicker,
  Drawer,
  Empty,
  Form,
  Input,
  List,
  Modal,
  Popconfirm,
  Progress,
  Row,
  Segmented,
  Select,
  Space,
  Tabs,
  Tag,
  Typography,
} from "antd";
import {
  GithubOutlined,
  FolderOpenOutlined,
  PlusOutlined,
  DeleteOutlined,
  EditOutlined,
  CopyOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dayjs, { Dayjs } from "dayjs";
import {
  createProject,
  createTodo,
  deleteProject,
  getProjectCommits,
  getProjectDetail,
  listProjects,
  updateProject,
} from "../api";
import type { Project, ProjectDetail } from "../api/types";

const STATUS_META: Record<string, { label: string; color: string }> = {
  active: { label: "进行中", color: "blue" },
  completed: { label: "已完成", color: "green" },
  archived: { label: "已归档", color: "default" },
};

export default function Projects() {
  const qc = useQueryClient();
  const { message } = AntApp.useApp();
  const [status, setStatus] = useState<string | undefined>();
  const [q, setQ] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Project | null>(null);
  const [templateKey, setTemplateKey] = useState<string | undefined>();

  const TEMPLATES: Record<string, { label: string; tasks: string[] }> = {
    web: { label: "Web 应用", tasks: ["需求梳理与技术选型", "搭建项目骨架", "核心功能开发", "接口联调与测试", "部署上线"] },
    script: { label: "数据/脚本工具", tasks: ["明确输入输出", "原型验证", "功能实现", "整理使用说明"] },
    learning: { label: "学习项目", tasks: ["收集学习资料", "制定学习计划", "动手实践", "输出总结笔记"] },
    research: { label: "调研项目", tasks: ["确定调研问题", "收集对比资料", "输出调研报告"] },
  };
  const [detailId, setDetailId] = useState<string | null>(null);
  const [form] = Form.useForm();

  const { data: projects = [], isLoading } = useQuery({
    queryKey: ["projects", status, q],
    queryFn: () => listProjects({ status, q: q || undefined }),
  });

  const { data: detail } = useQuery({
    queryKey: ["project", detailId],
    queryFn: () => getProjectDetail(detailId!),
    enabled: !!detailId,
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["projects"] });
    qc.invalidateQueries({ queryKey: ["project"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["todos"] });
  };

  const createMut = useMutation({
    mutationFn: (body: Parameters<typeof createProject>[0] & { template?: string }) => {
      const { template, ...rest } = body;
      return createProject(rest).then((created) => ({ created, template }));
    },
    onSuccess: async ({ created, template }) => {
      setFormOpen(false);
      form.resetFields();
      setTemplateKey(undefined);
      invalidate();
      message.success("项目已创建");
      if (template && TEMPLATES[template]) {
        for (const task of TEMPLATES[template].tasks) {
          await fetch("/api/todos", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: task, project_id: created.id }),
          });
        }
        message.success(`已按模板预置 ${TEMPLATES[template].tasks.length} 个任务`);
        invalidate();
      }
    },
  });
  const updateMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => updateProject(id, body),
    onSuccess: () => {
      setFormOpen(false);
      invalidate();
    },
  });
  const deleteMut = useMutation({
    mutationFn: deleteProject,
    onSuccess: () => {
      message.success("已移入回收站");
      setDetailId(null);
      invalidate();
    },
  });

  function openCreate() {
    setEditing(null);
    form.setFieldsValue({
      name: "",
      description: "",
      status: "active",
      tech_stack: [],
      repo_url: "",
      local_path: "",
      start_date: dayjs(),
    });
    setFormOpen(true);
  }

  function openEdit(p: Project) {
    setEditing(p);
    form.setFieldsValue({
      name: p.name,
      description: p.description,
      status: p.status,
      tech_stack: p.tech_stack,
      repo_url: p.repo_url,
      local_path: p.local_path,
      start_date: p.start_date ? dayjs(p.start_date) : null,
    });
    setFormOpen(true);
  }

  function submit(v: {
    name: string;
    description?: string;
    status?: string;
    tech_stack?: string[];
    repo_url?: string;
    local_path?: string;
    start_date?: Dayjs;
  }) {
    const body = {
      name: v.name,
      description: v.description ?? "",
      status: v.status ?? "active",
      tech_stack: v.tech_stack ?? [],
      repo_url: v.repo_url ?? "",
      local_path: v.local_path ?? "",
      start_date: v.start_date ? v.start_date.format("YYYY-MM-DD") : null,
    };
    if (editing) updateMut.mutate({ id: editing.id, body });
    else createMut.mutate({ ...body, template: templateKey });
  }

  return (
    <div>
      <div style={{ marginBottom: 14, display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div>
          <div className="page-title">项目管理</div>
          <div className="page-subtitle">统一管理你的开发项目：任务、日程、笔记与进度聚合</div>
        </div>
        <div style={{ flex: 1 }} />
        <Segmented
          value={status ?? "all"}
          onChange={(v) => setStatus(v === "all" ? undefined : (v as string))}
          options={[
            { value: "all", label: "全部" },
            { value: "active", label: "进行中" },
            { value: "completed", label: "已完成" },
            { value: "archived", label: "已归档" },
          ]}
        />
        <Input.Search placeholder="搜索项目名称" style={{ width: 220 }} allowClear onSearch={setQ} />
        <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
          新建项目
        </Button>
      </div>

      <Row gutter={[14, 14]}>
        {projects.map((p) => {
          const pct = p.todos_total > 0 ? Math.round((p.todos_done / p.todos_total) * 100) : null;
          return (
            <Col span={8} key={p.id}>
              <Card
                size="small"
                className="gm-card"
                style={{ height: "100%" }}
                onClick={() => setDetailId(p.id)}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ fontWeight: 700, fontSize: 15 }}>{p.name}</span>
                  <Tag color={STATUS_META[p.status]?.color}>{STATUS_META[p.status]?.label}</Tag>
                </div>
                {p.description && (
                  <Typography.Paragraph type="secondary" ellipsis={{ rows: 2 }} style={{ marginTop: 6, marginBottom: 6, fontSize: 12 }}>
                    {p.description}
                  </Typography.Paragraph>
                )}
                <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                  {p.tech_stack.slice(0, 5).map((t) => (
                    <Tag key={t} style={{ fontSize: 11 }}>
                      {t}
                    </Tag>
                  ))}
                </div>
                {pct !== null && (
                  <div style={{ marginTop: 8 }}>
                    <Progress percent={pct} size="small" status={pct === 100 ? "success" : "active"} />
                    <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                      任务 {p.todos_done}/{p.todos_total}
                    </Typography.Text>
                  </div>
                )}
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8, color: "#8b93a7", fontSize: 12 }}>
                  {p.repo_url && (
                    <a
                      href={p.repo_url}
                      target="_blank"
                      rel="noreferrer"
                      onClick={(e) => e.stopPropagation()}
                      style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
                    >
                      <GithubOutlined /> 仓库
                    </a>
                  )}
                  {p.local_path && (
                    <a
                      onClick={(e) => {
                        e.stopPropagation();
                        navigator.clipboard.writeText(p.local_path);
                        message.success("本地路径已复制");
                      }}
                      style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
                    >
                      <CopyOutlined /> 复制路径
                    </a>
                  )}
                  <span style={{ marginLeft: "auto" }}>更新 {dayjs(p.updated_at).format("MM-DD")}</span>
                  <Button
                    type="text"
                    size="small"
                    icon={<EditOutlined />}
                    onClick={(e) => {
                      e.stopPropagation();
                      openEdit(p);
                    }}
                  />
                </div>
              </Card>
            </Col>
          );
        })}
        {projects.length === 0 && !isLoading && (
          <Col span={24}>
            <Card>
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有项目，点击「新建项目」开始统一管理" />
            </Card>
          </Col>
        )}
      </Row>

      {/* 新建/编辑 */}
      <Modal
        title={editing ? "编辑项目" : "新建项目"}
        open={formOpen}
        onCancel={() => setFormOpen(false)}
        onOk={() => form.submit()}
        destroyOnClose
      >
        <Form form={form} layout="vertical" onFinish={submit}>
          <Form.Item name="name" label="项目名称" rules={[{ required: true, message: "请输入项目名称" }]}>
            <Input placeholder="如：极客矩阵" />
          </Form.Item>
          <Form.Item name="description" label="项目描述">
            <Input.TextArea rows={3} placeholder="一句话说明项目目标" />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select
              options={[
                { value: "active", label: "进行中" },
                { value: "completed", label: "已完成" },
                { value: "archived", label: "已归档" },
              ]}
            />
          </Form.Item>
          <Form.Item name="tech_stack" label="技术栈（回车添加）">
            <Select mode="tags" open={false} suffixIcon={null} placeholder="如 Python / FastAPI / React" />
          </Form.Item>
          <Form.Item name="repo_url" label="仓库地址">
            <Input placeholder="https://github.com/…" />
          </Form.Item>
          <Form.Item name="local_path" label="本地路径">
            <Input placeholder="D:\projects\my-app" />
          </Form.Item>
          <Form.Item name="start_date" label="开始日期">
            <DatePicker style={{ width: "100%" }} />
          </Form.Item>
          {!editing && (
            <Form.Item label="任务模板（自动预置任务清单）">
              <Select
                allowClear
                placeholder="可选：选择模板后自动创建任务"
                value={templateKey}
                onChange={setTemplateKey}
                options={Object.entries(TEMPLATES).map(([k, v]) => ({ value: k, label: v.label }))}
              />
            </Form.Item>
          )}
        </Form>
      </Modal>

      {/* 详情抽屉 */}
      <Drawer
        title={detail?.name ?? "项目详情"}
        width={720}
        open={!!detailId}
        onClose={() => setDetailId(null)}
        extra={
          detail && (
            <Space>
              <Button icon={<EditOutlined />} onClick={() => openEdit(detail)}>
                编辑
              </Button>
              <Popconfirm title="移入回收站？" onConfirm={() => deleteMut.mutate(detail.id)}>
                <Button danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>
          )
        }
      >
        {detail && (
          <>
            <Space wrap style={{ marginBottom: 8 }}>
              <Tag color={STATUS_META[detail.status]?.color}>{STATUS_META[detail.status]?.label}</Tag>
              {detail.tech_stack.map((t) => (
                <Tag key={t}>#{t}</Tag>
              ))}
              <span style={{ color: "#999", fontSize: 12 }}>
                开始 {detail.start_date ?? "-"} · 笔记 {detail.notes_count} · 日程 {detail.events_count}
              </span>
            </Space>
            <Typography.Paragraph type="secondary">{detail.description || "（无描述）"}</Typography.Paragraph>
            {detail.repo_url && (
              <Typography.Paragraph>
                <a href={detail.repo_url} target="_blank" rel="noreferrer">
                  <GithubOutlined /> {detail.repo_url}
                </a>
              </Typography.Paragraph>
            )}
            {detail.local_path && (
              <Typography.Paragraph>
                <Button
                  size="small"
                  icon={<FolderOpenOutlined />}
                  onClick={() => {
                    navigator.clipboard.writeText(detail.local_path);
                    message.success("本地路径已复制");
                  }}
                >
                  复制本地路径：{detail.local_path}
                </Button>
              </Typography.Paragraph>
            )}

            <Tabs
              items={[
                {
                  key: "todos",
                  label: `任务 (${detail.todos.length})`,
                  children: <ProjectTodos detail={detail} onChanged={invalidate} />,
                },
                {
                  key: "notes",
                  label: `笔记 (${detail.notes.length})`,
                  children:
                    detail.notes.length === 0 ? (
                      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="在知识库中把笔记归属到本项目" />
                    ) : (
                      <List
                        size="small"
                        dataSource={detail.notes}
                        renderItem={(n) => (
                          <List.Item>
                            <List.Item.Meta
                              title={n.title}
                              description={new Date(n.updated_at).toLocaleString("zh-CN")}
                            />
                            {n.status === "draft" && <Tag color="orange">草稿</Tag>}
                          </List.Item>
                        )}
                      />
                    ),
                },
                {
                  key: "commits",
                  label: "Git 动态",
                  children: <ProjectCommits projectId={detail.id} hasPath={!!detail.local_path} />,
                },
                {
                  key: "events",
                  label: `日程 (${detail.events.length})`,
                  children:
                    detail.events.length === 0 ? (
                      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="在日程管理中把事件归属到本项目" />
                    ) : (
                      <List
                        size="small"
                        dataSource={detail.events}
                        renderItem={(e) => (
                          <List.Item>
                            <List.Item.Meta title={e.title} description={new Date(e.start_at).toLocaleString("zh-CN")} />
                          </List.Item>
                        )}
                      />
                    ),
                },
              ]}
            />
          </>
        )}
      </Drawer>
    </div>
  );
}

/** 项目任务 Tab：列表 + 快速添加 + 完成/删除 */
function ProjectTodos({ detail, onChanged }: { detail: ProjectDetail; onChanged: () => void }) {
  const [text, setText] = useState("");
  const [adding, setAdding] = useState(false);

  async function add() {
    if (!text.trim()) return;
    setAdding(true);
    try {
      await createTodo({ title: text.trim(), project_id: detail.id });
      setText("");
      onChanged();
    } finally {
      setAdding(false);
    }
  }

  async function toggle(id: string, status: string) {
    await fetch(`/api/todos/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: status === "pending" ? "done" : "pending" }),
    });
    onChanged();
  }

  async function remove(id: string) {
    await fetch(`/api/todos/${id}`, { method: "DELETE" });
    onChanged();
  }

  return (
    <div>
      <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
        <Input
          placeholder="为该项目添加任务，回车快速创建…"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onPressEnter={add}
        />
        <Button type="primary" onClick={add} loading={adding}>
          添加
        </Button>
      </div>
      {detail.todos.length === 0 && (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无任务" />
      )}
      {detail.todos.map((t) => (
        <div key={t.id} style={{ display: "flex", alignItems: "center", padding: "6px 0", borderBottom: "1px solid #f5f5f5" }}>
          <input
            type="checkbox"
            checked={t.status === "done"}
            onChange={() => toggle(t.id, t.status)}
            style={{ marginRight: 10 }}
          />
          <span
            style={{
              flex: 1,
              textDecoration: t.status === "done" ? "line-through" : "none",
              color: t.status === "done" ? "#999" : "inherit",
            }}
          >
            {t.title}
          </span>
          <Popconfirm title="移入回收站？" onConfirm={() => remove(t.id)}>
            <Button type="text" size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </div>
      ))}
    </div>
  );
}

/** 项目 Git 最近提交（基于本地路径，无仓库时友好提示） */
function ProjectCommits({ projectId, hasPath }: { projectId: string; hasPath: boolean }) {
  const { data: commits, isLoading } = useQuery({
    queryKey: ["commits", projectId],
    queryFn: () => getProjectCommits(projectId, 8),
    enabled: !!projectId && hasPath,
  });

  if (!hasPath) {
    return <Typography.Text type="secondary">填写本地路径后可查看 Git 提交动态</Typography.Text>;
  }
  if (isLoading) return <Typography.Text type="secondary">加载中…</Typography.Text>;
  if (!commits || commits.length === 0) {
    return <Typography.Text type="secondary">未检测到 Git 提交（确认路径为有效仓库）</Typography.Text>;
  }
  return (
    <List
      size="small"
      dataSource={commits}
      renderItem={(c) => (
        <List.Item>
          <List.Item.Meta
            title={
              <span>
                <Tag style={{ marginInlineEnd: 8, fontFamily: "monospace" }}>{c.hash}</Tag>
                {c.message}
              </span>
            }
            description={
              <span style={{ fontSize: 12, color: "var(--gm-text-sub)" }}>
                {c.author} · {new Date(c.date).toLocaleString("zh-CN")}
              </span>
            }
          />
        </List.Item>
      )}
    />
  );
}
