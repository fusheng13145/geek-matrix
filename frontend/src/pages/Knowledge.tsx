import { useState } from "react";
import {
  Button,
  Card,
  Drawer,
  Empty,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import { DeleteOutlined, DownloadOutlined, EditOutlined, PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createNote,
  deleteNote,
  exportAllNotesUrl,
  exportNoteUrl,
  getNote,
  listNotes,
  listTags,
  publishNote,
  updateNote,
  type NoteListParams,
} from "../api";
import type { NoteDetail, SearchHit, NoteSummary } from "../api/types";
import { MarkdownView } from "../components/MarkdownView";

export default function Knowledge() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [tag, setTag] = useState<string | undefined>();
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [createForm] = Form.useForm();
  const [editForm] = Form.useForm();

  const params: NoteListParams = { tag, limit: 50 };
  if (q) params.q = q;

  const { data: raw = [], isLoading } = useQuery({
    queryKey: ["notes", q, tag],
    queryFn: () => listNotes(params),
  });

  const { data: tags = [] } = useQuery({ queryKey: ["tags"], queryFn: listTags });

  const isSearch = q !== "";
  const hits = isSearch ? (raw as SearchHit[]) : [];
  const notes = !isSearch ? (raw as NoteSummary[]) : [];

  const { data: detail } = useQuery({
    queryKey: ["note", openId],
    queryFn: () => getNote(openId!),
    enabled: !!openId,
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["notes"] });
    qc.invalidateQueries({ queryKey: ["tags"] });
    qc.invalidateQueries({ queryKey: ["note"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const createMut = useMutation({
    mutationFn: createNote,
    onSuccess: () => {
      setCreateOpen(false);
      createForm.resetFields();
      invalidate();
    },
  });
  const updateMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => updateNote(id, body),
    onSuccess: () => {
      setEditing(false);
      invalidate();
    },
  });
  const publishMut = useMutation({ mutationFn: publishNote, onSuccess: invalidate });
  const deleteMut = useMutation({
    mutationFn: deleteNote,
    onSuccess: () => {
      setOpenId(null);
      invalidate();
    },
  });

  function openDetail(id: string) {
    setOpenId(id);
    setEditing(false);
  }

  function startEdit(d: NoteDetail) {
    editForm.setFieldsValue({ title: d.title, content: d.content, tags: d.tags });
    setEditing(true);
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12 }}>
        <Typography.Title level={3} style={{ margin: 0 }}>
          知识库
        </Typography.Title>
        <Input.Search
          placeholder="全文检索：关键词可溯源到笔记内容"
          style={{ width: 380 }}
          allowClear
          enterButton
          onSearch={(v) => setQ(v)}
        />
        <Select allowClear placeholder="按标签筛选" style={{ width: 160 }} value={tag} onChange={setTag}
          options={tags.map((t) => ({ value: t.name, label: `${t.name} (${t.count})` }))} />
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
          新建笔记
        </Button>
        <Button icon={<DownloadOutlined />} href={exportAllNotesUrl()} disabled={notes.length === 0 && hits.length === 0}>
          导出全部（Obsidian）
        </Button>
      </div>

      <Card loading={isLoading} size="small">
        {isSearch ? (
          hits.length === 0 ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="未检索到相关内容" />
          ) : (
            hits.map((h) => (
              <div key={h.note.id} style={{ padding: "10px 4px", borderBottom: "1px solid #f0f0f0" }}>
                <a onClick={() => openDetail(h.note.id)} style={{ fontWeight: 600 }}>
                  {h.note.title}
                </a>
                <div style={{ fontSize: 13, color: "#555", marginTop: 2 }} dangerouslySetInnerHTML={{ __html: h.snippet }} />
                <Space style={{ marginTop: 4 }}>
                  {h.note.tags.map((t) => (
                    <Tag key={t}>#{t}</Tag>
                  ))}
                  <span style={{ color: "#999", fontSize: 12 }}>{new Date(h.note.updated_at).toLocaleString("zh-CN")}</span>
                </Space>
              </div>
            ))
          )
        ) : notes.length === 0 ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="知识库还没有笔记，导入视频或新建笔记开始沉淀知识" />
        ) : (
          notes.map((n) => (
            <div key={n.id} style={{ display: "flex", alignItems: "center", padding: "10px 4px", borderBottom: "1px solid #f0f0f0" }}>
              <div style={{ flex: 1 }}>
                <a onClick={() => openDetail(n.id)} style={{ fontWeight: 600 }}>
                  {n.title}
                </a>
                <Space style={{ marginTop: 2 }}>
                  {n.tags.map((t) => (
                    <Tag key={t}>#{t}</Tag>
                  ))}
                </Space>
              </div>
              {n.status === "draft" && <Tag color="orange">草稿待确认</Tag>}
              <span style={{ color: "#999", fontSize: 12, marginLeft: 12 }}>{new Date(n.updated_at).toLocaleString("zh-CN")}</span>
            </div>
          ))
        )}
      </Card>

      {/* 笔记详情抽屉 */}
      <Drawer
        title={detail?.title ?? "笔记"}
        width={720}
        open={!!openId}
        onClose={() => setOpenId(null)}
        extra={
          detail && (
            <Space>
              <Button icon={<DownloadOutlined />} href={exportNoteUrl(detail.id)}>
                导出
              </Button>
              {detail.status === "draft" && (
                <Button type="primary" onClick={() => publishMut.mutate(detail.id)}>
                  确认入库
                </Button>
              )}
              {!editing && (
                <Button icon={<EditOutlined />} onClick={() => startEdit(detail)}>
                  编辑
                </Button>
              )}
              <Popconfirm title="确认删除笔记？" onConfirm={() => deleteMut.mutate(detail.id)}>
                <Button danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </Space>
          )
        }
      >
        {detail && editing && (
          <Form form={editForm} layout="vertical" onFinish={(v) => updateMut.mutate({ id: detail.id, body: v })}>
            <Form.Item name="title" label="标题" rules={[{ required: true }]}>
              <Input />
            </Form.Item>
            <Form.Item name="tags" label="标签">
              <Select mode="tags" open={false} suffixIcon={null} placeholder="输入后回车添加" />
            </Form.Item>
            <Form.Item name="content" label="内容（Markdown）">
              <Input.TextArea rows={22} style={{ fontFamily: "monospace" }} />
            </Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" loading={updateMut.isPending}>
                保存
              </Button>
              <Button onClick={() => setEditing(false)}>取消</Button>
            </Space>
          </Form>
        )}
        {detail && !editing && (
          <>
            <div style={{ marginBottom: 8 }}>
              {detail.tags.map((t) => (
                <Tag key={t}>#{t}</Tag>
              ))}
              {detail.source_url && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  来源：{detail.source_url}
                </Typography.Text>
              )}
            </div>
            <MarkdownView content={detail.content} />
            {detail.knowledge_points.length > 0 && (
              <Card title="结构化知识点" size="small" style={{ marginTop: 16 }}>
                {detail.knowledge_points.map((kp) => (
                  <div key={kp.id} style={{ padding: "4px 0", paddingLeft: kp.level === 2 ? 20 : 0 }}>
                    <b>
                      {kp.level === 1 ? "●" : "└"} {kp.title}
                    </b>
                    {kp.start_time !== null && (
                      <Typography.Text type="secondary" style={{ fontSize: 12, marginLeft: 8 }}>
                        [{Math.floor(kp.start_time / 60)}:{String(kp.start_time % 60).padStart(2, "0")}]
                      </Typography.Text>
                    )}
                    <div style={{ fontSize: 13, color: "#555" }}>{kp.content}</div>
                  </div>
                ))}
              </Card>
            )}
          </>
        )}
      </Drawer>

      {/* 新建笔记 */}
      <Modal
        title="新建笔记"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => createForm.submit()}
        destroyOnClose
      >
        <Form form={createForm} layout="vertical" onFinish={(v) => createMut.mutate(v)}>
          <Form.Item name="title" label="标题" rules={[{ required: true, message: "请输入标题" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="tags" label="标签">
            <Select mode="tags" open={false} suffixIcon={null} placeholder="输入后回车添加" />
          </Form.Item>
          <Form.Item name="content" label="内容（Markdown）">
            <Input.TextArea rows={12} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
