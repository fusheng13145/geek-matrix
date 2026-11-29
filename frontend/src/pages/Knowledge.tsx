import { useState, type ReactNode } from "react";
import {
  Button,
  Card,
  Drawer,
  Empty,
  Form,
  Input,
  List,
  Modal,
  Popconfirm,
  Segmented,
  Select,
  Space,
  Spin,
  Tabs,
  Tag,
  Tree,
  Typography,
} from "antd";
import {
  DeleteOutlined,
  DownloadOutlined,
  EditOutlined,
  PlusOutlined,
  QuestionCircleOutlined,
  RestOutlined,
  SoundOutlined,
  TranslationOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  askKnowledgeBase,
  createNote,
  deleteNote,
  exportAllNotesUrl,
  exportNoteUrl,
  generateFlashcards,
  getBacklinks,
  getGraph,
  getRelated,
  listProjects,
  listTrash,
  purgeTrashItem,
  restoreTrashItem,
  getMindmap,
  getNote,
  listFlashcards,
  listNotes,
  listTags,
  publishNote,
  semanticSearch,
  translateNote,
  updateNote,
  type NoteListParams,
  type TrashData,
} from "../api";
import { ForceGraph, type GraphNode } from "../components/ForceGraph";
import type {
  AskResult,
  FlashcardItem,
  MindmapData,
  NoteDetail,
  NoteSummary,
  SearchHit,
  SemanticHit,
} from "../api/types";
import { MarkdownView } from "../components/MarkdownView";

type TreeNode = { title: ReactNode; key: string; children?: TreeNode[] };

function mapTree(nodes: MindmapData["tree"]): TreeNode[] {
  return nodes.map((n) => ({
    title: n.title,
    key: n.key,
    children: Array.isArray(n.children) ? mapTree(n.children as MindmapData["tree"]) : undefined,
  }));
}

function stripMarkdown(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, " 代码块 ")
    .replace(/[#>*`\[\]!\-|]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 4000);
}

export default function Knowledge() {
  const qc = useQueryClient();
  const [searchMode, setSearchMode] = useState<"keyword" | "semantic">("keyword");
  const [q, setQ] = useState("");
  const [semanticHits, setSemanticHits] = useState<SemanticHit[] | null>(null);
  const [semanticLoading, setSemanticLoading] = useState(false);
  const [tag, setTag] = useState<string | undefined>();
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [createForm] = Form.useForm();
  const [editForm] = Form.useForm();

  // 智能问答
  const [askOpen, setAskOpen] = useState(false);
  const [askQuestion, setAskQuestion] = useState("");
  const [askResult, setAskResult] = useState<AskResult | null>(null);
  const [asking, setAsking] = useState(false);

  // 反向链接 / 相关笔记
  const [backlinks, setBacklinks] = useState<{ id: string; title: string; excerpt: string }[] | null>(null);
  const [related, setRelated] = useState<{ id: string; title: string; score: number }[] | null>(null);

  // 回收站
  const [trashOpen, setTrashOpen] = useState(false);
  const [trashData, setTrashData] = useState<TrashData | null>(null);
  const [trashLoading, setTrashLoading] = useState(false);

  // 知识图谱
  const [graphOpen, setGraphOpen] = useState(false);
  const [graphData, setGraphData] = useState<{ nodes: GraphNode[]; edges: { source: string; target: string }[] } | null>(null);
  const [graphLoading, setGraphLoading] = useState(false);

  // 闪卡 / 导图 / 朗读 / 翻译
  const [mindmap, setMindmap] = useState<MindmapData | null>(null);
  const [cards, setCards] = useState<FlashcardItem[] | null>(null);
  const [cardsLoading, setCardsLoading] = useState(false);
  const [flipIdx, setFlipIdx] = useState<number | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [translation, setTranslation] = useState<string | null>(null);
  const [translating, setTranslating] = useState(false);

  const params: NoteListParams = { tag, limit: 50 };
  if (q && searchMode === "keyword") params.q = q;

  const { data: raw = [], isLoading } = useQuery({
    queryKey: ["notes", searchMode === "keyword" ? q : "", tag],
    queryFn: () => listNotes(params),
  });

  const { data: tags = [] } = useQuery({ queryKey: ["tags"], queryFn: listTags });
  const { data: projects = [] } = useQuery({ queryKey: ["projects"], queryFn: () => listProjects({}) });

  const isSearch = q !== "" && searchMode === "keyword";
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

  async function onSearch(v: string) {
    if (searchMode === "semantic") {
      if (!v.trim()) return;
      setSemanticLoading(true);
      setSemanticHits(null);
      try {
        setSemanticHits(await semanticSearch(v, 10));
      } finally {
        setSemanticLoading(false);
      }
    } else {
      setQ(v);
    }
  }

  async function openDetail(id: string) {
    setOpenId(id);
    setEditing(false);
    setFlipIdx(null);
    setMindmap(null);
    setCards(null);
    try {
      const [mm, fc, bl, rel] = await Promise.all([
        getMindmap(id),
        listFlashcards(id),
        getBacklinks(id).catch(() => []),
        getRelated(id).catch(() => []),
      ]);
      setMindmap(mm);
      setCards(fc);
      setBacklinks(bl);
      setRelated(rel);
    } catch {
      /* 导图/闪卡加载失败不阻塞笔记展示 */
    }
  }

  function startEdit(d: NoteDetail) {
    editForm.setFieldsValue({ title: d.title, content: d.content, tags: d.tags, project_id: d.project_id });
    setEditing(true);
  }

  async function doAsk() {
    if (!askQuestion.trim()) return;
    setAsking(true);
    setAskResult(null);
    try {
      setAskResult(await askKnowledgeBase(askQuestion));
    } catch (e) {
      setAskResult({ answer: (e as Error).message, sources: [] });
    } finally {
      setAsking(false);
    }
  }

  async function openTrash() {
    setTrashOpen(true);
    setTrashLoading(true);
    try {
      setTrashData(await listTrash());
    } finally {
      setTrashLoading(false);
    }
  }

  async function restoreItem(kind: string, id: string) {
    await restoreTrashItem(kind, id);
    setTrashData(await listTrash());
    invalidate();
  }

  async function purgeItem(kind: string, id: string) {
    await purgeTrashItem(kind, id);
    setTrashData(await listTrash());
  }

  async function openGraph() {
    setGraphOpen(true);
    setGraphLoading(true);
    try {
      setGraphData(await getGraph(80));
    } finally {
      setGraphLoading(false);
    }
  }

  async function genCards() {
    if (!openId) return;
    setCardsLoading(true);
    try {
      setCards(await generateFlashcards(openId));
      setFlipIdx(null);
    } catch (e) {
      setCards([]);
    } finally {
      setCardsLoading(false);
    }
  }

  function toggleSpeak(content: string) {
    if (!("speechSynthesis" in window)) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const utter = new SpeechSynthesisUtterance(stripMarkdown(content));
    utter.lang = "zh-CN";
    utter.rate = 1;
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utter);
    setSpeaking(true);
  }

  async function doTranslate(d: NoteDetail) {
    setTranslating(true);
    try {
      const r = await translateNote(d.id, "英文");
      setTranslation(r.translation);
    } catch (e) {
      setTranslation((e as Error).message);
    } finally {
      setTranslating(false);
    }
  }

  async function saveTranslationAsNote() {
    if (!detail || !translation) return;
    await createMut.mutateAsync({
      title: `${detail.title}（英文翻译）`,
      content: translation,
      tags: detail.tags,
    });
    setTranslation(null);
  }

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <div className="page-title">知识库</div>
        <div className="page-subtitle">沉淀每一份输入：视频、文档、网页与订阅，均可检索、提问与复习</div>
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 10,
          flexWrap: "wrap",
          padding: "10px 14px",
          background: "#fff",
          borderRadius: 10,
          border: "1px solid #eef0f6",
          marginBottom: 14,
        }}
      >
        <Segmented
          value={searchMode}
          onChange={(v) => {
            setSearchMode(v as "keyword" | "semantic");
            setQ("");
            setSemanticHits(null);
          }}
          options={[
            { value: "keyword", label: "关键词" },
            { value: "semantic", label: "语义" },
          ]}
        />
        <Input.Search
          placeholder={searchMode === "semantic" ? "按含义查找相关笔记，如「如何安排复习」" : "关键词全文检索"}
          style={{ width: 360 }}
          allowClear
          enterButton
          loading={semanticLoading}
          onSearch={onSearch}
        />
        <Select allowClear placeholder="按标签筛选" style={{ width: 150 }} value={tag} onChange={setTag}
          options={tags.map((t) => ({ value: t.name, label: `${t.name} (${t.count})` }))} />
        <div style={{ flex: 1 }} />
        <Button icon={<QuestionCircleOutlined />} onClick={() => setAskOpen(true)}>
          AI 问答
        </Button>
        <Button onClick={openGraph}>知识图谱</Button>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
          新建笔记
        </Button>
        <Button icon={<DownloadOutlined />} href={exportAllNotesUrl()}>
          导出全部
        </Button>
      </div>

      {searchMode === "semantic" ? (
        semanticHits === null ? (
          <Card size="small" className="gm-card">
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="输入问题或主题，按含义检索全部笔记" />
          </Card>
        ) : semanticHits.length === 0 ? (
          <Card size="small" className="gm-card">
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有找到语义相关的内容" />
          </Card>
        ) : (
          semanticHits.map((h, i) => (
            <div key={`${h.note_id}-${i}`} className="gm-row-card" onClick={() => openDetail(h.note_id)}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <a style={{ fontWeight: 600, fontSize: 15 }}>{h.title}</a>
                <span className="score-track">
                  <span className="score-fill" style={{ width: `${Math.round(h.score * 100)}%` }} />
                </span>
                <span style={{ color: "#7c5cff", fontSize: 12 }}>{Math.round(h.score * 100)}%</span>
              </div>
              <div style={{ fontSize: 13, color: "#5a6180", marginTop: 6, lineHeight: 1.7 }}>
                {h.chunk.slice(0, 200)}
              </div>
            </div>
          ))
        )
      ) : (
        <Card loading={isLoading} size="small" className="gm-card">
          {isSearch ? (
            hits.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="未检索到相关内容" />
            ) : (
              hits.map((h) => (
                <div key={h.note.id} className="gm-row-card" onClick={() => openDetail(h.note.id)}>
                  <a style={{ fontWeight: 600, fontSize: 15 }}>{h.note.title}</a>
                  <div style={{ fontSize: 13, color: "#5a6180", marginTop: 4 }} dangerouslySetInnerHTML={{ __html: h.snippet }} />
                  <Space style={{ marginTop: 6 }}>
                    {h.note.tags.map((t) => (
                      <Tag key={t}>#{t}</Tag>
                    ))}
                    <span style={{ color: "#999", fontSize: 12 }}>{new Date(h.note.updated_at).toLocaleString("zh-CN")}</span>
                  </Space>
                </div>
              ))
            )
          ) : notes.length === 0 ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="知识库还没有笔记，导入视频/文档或新建笔记开始沉淀知识" />
          ) : (
            notes.map((n) => (
              <div key={n.id} className="gm-row-card" onClick={() => openDetail(n.id)}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <a style={{ fontWeight: 600, fontSize: 15 }}>{n.title}</a>
                  {n.status === "draft" && <Tag color="orange">草稿待确认</Tag>}
                </div>
                <Space style={{ marginTop: 6 }}>
                  {n.tags.map((t) => (
                    <Tag key={t}>#{t}</Tag>
                  ))}
                  <span style={{ color: "#999", fontSize: 12 }}>{new Date(n.updated_at).toLocaleString("zh-CN")}</span>
                </Space>
              </div>
            ))
          )}
        </Card>
      )}

      {/* 回收站抽屉 */}
      <Drawer
        title="回收站（软删除内容可恢复）"
        width={620}
        open={trashOpen}
        onClose={() => setTrashOpen(false)}
        destroyOnClose
      >
        {trashLoading ? (
          <div style={{ textAlign: "center", padding: 40 }}>
            <Spin />
          </div>
        ) : trashData ? (
          <Tabs
            items={[
              {
                key: "notes",
                label: `笔记 (${trashData.notes.length})`,
                children: <TrashList items={trashData.notes} emptyText="没有已删除的笔记" onRestore={restoreItem} onPurge={purgeItem} />,
              },
              {
                key: "todos",
                label: `待办 (${trashData.todos.length})`,
                children: <TrashList items={trashData.todos} emptyText="没有已删除的待办" onRestore={restoreItem} onPurge={purgeItem} />,
              },
              {
                key: "events",
                label: `日程 (${trashData.events.length})`,
                children: <TrashList items={trashData.events} emptyText="没有已删除的日程" onRestore={restoreItem} onPurge={purgeItem} />,
              },
            ]}
          />
        ) : null}
      </Drawer>

      {/* AI 问答抽屉 */}
      <Drawer
        title="AI 知识问答（跨笔记 RAG）"
        width={640}
        open={askOpen}
        onClose={() => setAskOpen(false)}
        destroyOnClose
      >
        <Input.Search
          placeholder="向知识库提问，例如：我收藏过哪些关于学习方法的内容？"
          enterButton="提问"
          value={askQuestion}
          onChange={(e) => setAskQuestion(e.target.value)}
          onSearch={doAsk}
          loading={asking}
        />
        {asking && (
          <div style={{ textAlign: "center", marginTop: 24 }}>
            <Spin tip="正在检索笔记并组织答案…" />
          </div>
        )}
        {askResult && !asking && (
          <div style={{ marginTop: 16 }}>
            <MarkdownView content={askResult.answer} />
            {askResult.sources.length > 0 && (
              <Card title="参考来源" size="small" style={{ marginTop: 16 }}>
                {askResult.sources.map((s, i) => (
                  <div key={i} style={{ padding: "4px 0" }}>
                    <a onClick={() => { setAskOpen(false); openDetail(s.note_id); }}>{s.title}</a>
                    <Tag style={{ marginLeft: 8 }} color="blue">{Math.round(s.score * 100)}%</Tag>
                  </div>
                ))}
              </Card>
            )}
          </div>
        )}
      </Drawer>

      {/* 知识图谱抽屉 */}
      <Drawer
        title="知识图谱（笔记 ↔ 标签）"
        width={780}
        open={graphOpen}
        onClose={() => setGraphOpen(false)}
        destroyOnClose
      >
        {graphLoading ? (
          <div style={{ textAlign: "center", padding: 40 }}>
            <Spin />
          </div>
        ) : graphData && graphData.nodes.length > 0 ? (
          <>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              紫色为标签（大小 = 关联笔记数），蓝色为笔记；点击笔记节点可打开详情。
            </Typography.Text>
            <div style={{ marginTop: 8 }}>
              <ForceGraph
                nodes={graphData.nodes}
                edges={graphData.edges}
                width={700}
                height={520}
                onNodeClick={(node) => {
                  if (node.type === "note") {
                    setGraphOpen(false);
                    void openDetail(node.id);
                  }
                }}
              />
            </div>
          </>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有可展示的笔记与标签" />
        )}
      </Drawer>

      {/* 笔记详情抽屉 */}
      <Drawer
        title={detail?.title ?? "笔记"}
        width={760}
        open={!!openId}
        onClose={() => setOpenId(null)}
        extra={
          detail && (
            <Space wrap>
              <Button
                icon={<SoundOutlined />}
                onClick={() => toggleSpeak(detail.content)}
                type={speaking ? "primary" : "default"}
              >
                {speaking ? "停止朗读" : "朗读"}
              </Button>
              <Button
                icon={<TranslationOutlined />}
                onClick={() => doTranslate(detail)}
                loading={translating}
              >
                翻译
              </Button>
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
            <Form.Item name="project_id" label="所属项目">
              <Select
                allowClear
                placeholder="可选"
                options={projects.map((pj) => ({ value: pj.id, label: pj.name }))}
              />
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
              {detail.project_id && (
                <Tag color="geekblue">{projects.find((pj) => pj.id === detail.project_id)?.name ?? "项目"}</Tag>
              )}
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

            {/* 思维导图 */}
            {mindmap && mindmap.tree.length > 0 && (
              <Card
                title="思维导图"
                size="small"
                style={{ marginTop: 16 }}
                extra={
                  <a
                    href={`data:text/markdown;charset=utf-8,${encodeURIComponent(mindmap.markdown)}`}
                    download={`${detail.title}-mindmap.md`}
                  >
                    导出 markmap
                  </a>
                }
              >
                <Tree treeData={mapTree(mindmap.tree)} defaultExpandAll selectable={false} />
              </Card>
            )}

            {/* 闪卡 */}
            <Card
              title="闪卡（点击翻面）"
              size="small"
              style={{ marginTop: 16 }}
              extra={
                <Button size="small" onClick={genCards} loading={cardsLoading}>
                  AI 生成
                </Button>
              }
            >
              {cards === null ? (
                <Typography.Text type="secondary">点击「AI 生成」创建复习闪卡</Typography.Text>
              ) : cards.length === 0 ? (
                <Typography.Text type="secondary">暂无闪卡</Typography.Text>
              ) : (
                cards.map((c, i) => (
                  <div
                    key={c.id}
                    onClick={() => setFlipIdx(flipIdx === i ? null : i)}
                    style={{
                      padding: "8px 12px",
                      margin: "6px 0",
                      borderRadius: 8,
                      background: flipIdx === i ? "#e6ebff" : "#fafafa",
                      cursor: "pointer",
                      border: "1px solid #f0f0f0",
                    }}
                  >
                    <b>{flipIdx === i ? "答：" : "问："}</b>
                    {flipIdx === i ? c.back : c.front}
                  </div>
                ))
              )}
            </Card>

            {/* 反向链接 */}
            {backlinks && backlinks.length > 0 && (
              <Card title={`反向链接 · ${backlinks.length} 篇`} size="small" style={{ marginTop: 16 }}>
                {backlinks.map((b) => (
                  <div key={b.id} style={{ padding: "4px 0" }}>
                    <a onClick={() => openDetail(b.id)} style={{ fontWeight: 600 }}>
                      {b.title}
                    </a>
                    <div style={{ fontSize: 12, color: "#8b93a7" }}>…{b.excerpt}…</div>
                  </div>
                ))}
              </Card>
            )}

            {/* 相关笔记推荐（语义） */}
            {related && related.length > 0 && (
              <Card title="相关笔记（语义推荐）" size="small" style={{ marginTop: 16 }}>
                {related.map((r) => (
                  <div key={r.id} style={{ display: "flex", alignItems: "center", padding: "4px 0" }}>
                    <a onClick={() => openDetail(r.id)}>{r.title}</a>
                    <Tag color="blue" style={{ marginLeft: 8 }}>
                      {Math.round(r.score * 100)}%
                    </Tag>
                  </div>
                ))}
              </Card>
            )}
          </>
        )}
      </Drawer>

      {/* 翻译结果 */}
      <Modal
        title="英文翻译"
        open={translation !== null}
        onCancel={() => setTranslation(null)}
        width={720}
        footer={
          <Space>
            <Button onClick={() => setTranslation(null)}>关闭</Button>
            <Button type="primary" onClick={saveTranslationAsNote} loading={createMut.isPending}>
              另存为新笔记
            </Button>
          </Space>
        }
      >
        <MarkdownView content={translation ?? ""} />
      </Modal>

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
          <Form.Item name="project_id" label="所属项目">
            <Select
              allowClear
              placeholder="可选：归属到某个项目"
              options={projects.map((pj) => ({ value: pj.id, label: pj.name }))}
            />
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

function TrashList({
  items,
  emptyText,
  onRestore,
  onPurge,
}: {
  items: { id: string; title: string; deleted_at: string | null; kind: string }[];
  emptyText: string;
  onRestore: (kind: string, id: string) => Promise<void>;
  onPurge: (kind: string, id: string) => Promise<void>;
}) {
  if (items.length === 0) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={emptyText} />;
  }
  return (
    <List
      size="small"
      dataSource={items}
      renderItem={(item) => (
        <List.Item
          actions={[
            <a key="restore" onClick={() => onRestore(item.kind ?? "note", item.id)}>
              恢复
            </a>,
            <Popconfirm key="purge" title="彻底删除后不可恢复，确认？" onConfirm={() => onPurge(item.kind ?? "note", item.id)}>
              <a style={{ color: "#cf1322" }}>彻底删除</a>
            </Popconfirm>,
          ]}
        >
          <List.Item.Meta
            title={item.title || "（未命名）"}
            description={
              item.deleted_at ? `删除于 ${new Date(item.deleted_at).toLocaleString("zh-CN")}` : ""
            }
          />
        </List.Item>
      )}
    />
  );
}
