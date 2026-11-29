import { useEffect, useRef, useState } from "react";
import {
  Alert,
  App,
  Button,
  Card,
  DatePicker,
  Drawer,
  Empty,
  Form,
  Input,
  List,
  Popconfirm,
  Select,
  Space,
  Steps,
  Tag,
  Typography,
  Upload,
} from "antd";
import { CloudUploadOutlined, LinkOutlined, RedoOutlined, ThunderboltOutlined, CalendarOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dayjs from "dayjs";
import {
  actionToEvent,
  actionToTodo,
  getJobDetail,
  getNote,
  importUrl,
  jobMediaUrl,
  listJobs,
  publishNote,
  retryJob,
  updateNote,
  uploadVideo,
} from "../api";
import type { ParseJob } from "../api/types";
import { MarkdownView } from "../components/MarkdownView";
import { parseStatusLabel, sourceTypeLabel } from "../utils/labels";
import { AiImageGeneration } from "../components/leibox/ai-generating/AiImageGeneration";

const ACTIVE = ["PENDING", "EXTRACTING", "TRANSCRIBING", "ANALYZING"];
const STATUS_TEXT: Record<string, string> = {
  PENDING: "任务排队中…",
  EXTRACTING: "正在提取音频…",
  TRANSCRIBING: "正在语音转写…",
  ANALYZING: "AI 正在提炼知识点…",
};
const STATUS_COLORS: Record<string, string> = {
  PENDING: "default",
  EXTRACTING: "processing",
  TRANSCRIBING: "processing",
  ANALYZING: "processing",
  COMPLETED: "success",
  FAILED: "error",
};
const STATUS_STEPS: Record<string, number> = {
  PENDING: 0,
  EXTRACTING: 1,
  TRANSCRIBING: 2,
  ANALYZING: 3,
  COMPLETED: 4,
};



export default function Parsing() {
  const qc = useQueryClient();
  const [openJobId, setOpenJobId] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [noteForm] = Form.useForm();
  const [eventForm] = Form.useForm();
  const [eventTarget, setEventTarget] = useState<number | null>(null);
  const [urlInput, setUrlInput] = useState("");
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const { message } = App.useApp();

  const { data: jobs = [] } = useQuery({
    queryKey: ["parseJobs"],
    queryFn: () => listJobs(30),
    refetchInterval: (query) =>
      (query.state.data as ParseJob[] | undefined)?.some((j) => ACTIVE.includes(j.status)) ? 2500 : false,
  });

  // ---- 桌面通知：任务完成/失败时提醒（需浏览器授权一次） ----
  const prevJobsRef = useRef<Map<string, string>>(new Map());
  useEffect(() => {
    if ("Notification" in window && Notification.permission === "default") {
      void Notification.requestPermission();
    }
    const prev = prevJobsRef.current;
    jobs.forEach((j) => {
      const before = prev.get(j.id);
      if (before && before !== j.status && (j.status === "COMPLETED" || j.status === "FAILED")) {
        if ("Notification" in window && Notification.permission === "granted") {
          new Notification(j.status === "COMPLETED" ? "极客矩阵 · 解析完成" : "极客矩阵 · 解析失败", {
            body: `${j.title || "(未命名)"} — ${parseStatusLabel(j.status)}`,
          });
        }
      }
      prev.set(j.id, j.status);
    });
  }, [jobs]);

  const { data: detail } = useQuery({
    queryKey: ["parseJob", openJobId],
    queryFn: () => getJobDetail(openJobId!),
    enabled: !!openJobId,
    refetchInterval: (query) =>
      query.state.data && ACTIVE.includes((query.state.data as { status: string }).status) ? 2000 : false,
  });

  const { data: noteDetail } = useQuery({
    queryKey: ["note", detail?.note_id],
    queryFn: () => getNote(detail!.note_id!),
    enabled: !!detail?.note_id,
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["parseJobs"] });
    qc.invalidateQueries({ queryKey: ["parseJob"] });
    qc.invalidateQueries({ queryKey: ["note"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const uploadMut = useMutation({
    mutationFn: uploadVideo,
    onSuccess: (job) => {
      message.success(
        job.duplicate ? "该内容已有解析结果，直接返回原任务" : "上传成功，已开始解析",
      );
      invalidate();
      setOpenJobId(job.id);
    },
    onError: (e: Error) => message.error(e.message),
  });
  const importMut = useMutation({
    mutationFn: (url: string) => importUrl(url),
    onSuccess: (res) => {
      if (res.jobs.length === 0) {
        message.info(res.message || "没有新文章需要导入");
        return;
      }
      message.success(res.message || (res.jobs[0].duplicate ? "该链接已有导入记录，已返回原有任务" : "导入成功，后台正在处理"));
      setUrlInput("");
      invalidate();
      setOpenJobId(res.jobs[0].id);
    },
    onError: (e: Error) => message.error(e.message),
  });

  function seekTo(start: number, _end?: number) {
    const video = videoRef.current;
    if (video) {
      video.currentTime = start;
      void video.play();
      video.scrollIntoView({ behavior: "smooth", block: "center" });
    } else {
      message.info("原始视频已被清理，无法回看");
    }
  }
  const retryMut = useMutation({ mutationFn: retryJob, onSuccess: invalidate });
  const deleteMut = useMutation({
    mutationFn: (id: string) => fetch(`/api/parse/jobs/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setOpenJobId(null);
      invalidate();
    },
  });
  const publishMut = useMutation({ mutationFn: publishNote, onSuccess: () => { message.success("笔记已入库"); invalidate(); } });
  const saveNoteMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => updateNote(id, body),
    onSuccess: () => {
      setEditing(false);
      message.success("已保存");
      invalidate();
    },
  });
  const todoMut = useMutation({
    mutationFn: (args: { jobId: string; index: number }) => actionToTodo(args.jobId, args.index),
    onSuccess: () => {
      message.success("已转为待办");
      invalidate();
    },
  });
  const eventMut = useMutation({
    mutationFn: (args: { jobId: string; index: number; body: { start_at: string; end_at?: string | null } }) =>
      actionToEvent(args.jobId, args.index, args.body),
    onSuccess: () => {
      message.success("已创建日程");
      setEventTarget(null);
      invalidate();
    },
  });

  return (
    <div style={{ maxWidth: 980 }}>
      <div style={{ marginBottom: 16 }}>
        <div className="page-title">视频知识解析</div>
        <div className="page-subtitle">视频 / 音频 / 文档 一键导入，AI 自动提炼结构化知识笔记</div>
      </div>

      <Upload.Dragger
        className="gm-dragger"
        name="file"
        multiple={false}
        showUploadList={false}
        customRequest={async ({ file, onSuccess, onError }) => {
          try {
            await uploadMut.mutateAsync(file as File);
            onSuccess?.({});
          } catch (e) {
            onError?.(e as Error);
          }
        }}
        accept=".mp4,.mov,.mkv,.avi,.webm,.m4v,.ts,.flv,.mp3,.wav,.m4a,.aac,.flac,.ogg,.opus,.pdf,.txt,.md,.markdown"
      >
        <p className="ant-upload-drag-icon">
          <CloudUploadOutlined style={{ fontSize: 44, color: "#4f6ef2" }} />
        </p>
        <p className="ant-upload-text">点击或拖拽 视频 / 音频 / 文档（PDF、TXT、MD） 到此处上传</p>
        <p className="ant-upload-hint">自动链路：音频提取 → 语音转写 →（OCR 画面文字）→ AI 知识点提炼 → 结构化笔记；文档直接提炼</p>
      </Upload.Dragger>

      <Space.Compact block style={{ marginTop: 12 }}>
        <Input
          placeholder="粘贴链接：抖音/B站分享口令、网页文章、RSS 订阅"
          prefix={<LinkOutlined style={{ color: "#bbb" }} />}
          value={urlInput}
          onChange={(e) => setUrlInput(e.target.value)}
          onPressEnter={() => urlInput && importMut.mutate(urlInput)}
        />
        <Button
          type="primary"
          onClick={() => urlInput && importMut.mutate(urlInput)}
          loading={importMut.isPending}
        >
          链接导入
        </Button>
      </Space.Compact>

      <Card
        title={`解析任务${jobs.length ? ` · 共 ${jobs.length} 个` : ""}`}
        size="small"
        style={{ marginTop: 16 }}
        className="gm-card"
      >
        {jobs.length === 0 && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无解析任务" />}
        <List
          size="small"
          dataSource={jobs}
          renderItem={(j) => (
            <div
              className="job-item"
              data-status={j.status}
              onClick={() => {
                setOpenJobId(j.id);
                setEditing(false);
              }}
              style={{ cursor: "pointer" }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontWeight: 600, fontSize: 14 }}>{j.title || "(未命名)"}</span>
                <Tag>{sourceTypeLabel(j.source_type)}</Tag>
                <div style={{ flex: 1 }} />
                <Tag color={STATUS_COLORS[j.status]}>{parseStatusLabel(j.status)}</Tag>
              </div>
              <div style={{ color: "#999", fontSize: 12, marginTop: 2 }}>
                {new Date(j.created_at).toLocaleString("zh-CN")}
                {j.error_msg ? ` · ${j.error_msg.slice(0, 60)}` : ""}
              </div>
            </div>
          )}
        />
      </Card>

      {/* 任务详情抽屉 */}
      <Drawer
        title={detail?.title || "解析任务"}
        width={760}
        open={!!openJobId}
        onClose={() => setOpenJobId(null)}
        extra={
          detail && (
            <Space>
              {(detail.status === "FAILED" || detail.status === "COMPLETED") && (
                <Popconfirm title="重新解析？" onConfirm={() => retryMut.mutate(detail.id)}>
                  <Button icon={<RedoOutlined />}>重新解析</Button>
                </Popconfirm>
              )}
              <Popconfirm title="删除任务记录？" onConfirm={() => deleteMut.mutate(detail.id)}>
                <Button danger>删除</Button>
              </Popconfirm>
            </Space>
          )
        }
      >
        {detail && (
          <>
            <Steps
              size="small"
              current={STATUS_STEPS[detail.status] ?? 0}
              status={detail.status === "FAILED" ? "error" : detail.status === "COMPLETED" ? "finish" : "process"}
              items={[
                { title: "排队" },
                { title: "音频提取" },
                { title: "语音转写" },
                { title: "AI 解析" },
                { title: "完成" },
              ]}
              style={{ marginBottom: 16 }}
            />

            {detail.status === "FAILED" && (
              <Alert type="error" message="解析失败" description={detail.error_msg || "未知错误"} showIcon style={{ marginBottom: 12 }} />
            )}
            {ACTIVE.includes(detail.status) && (
              <div style={{ textAlign: "center", padding: 16 }}>
                <div style={{ maxWidth: 300, margin: "0 auto" }}>
                  <AiImageGeneration options={{ height: 120 }} />
                </div>
                <Typography.Text type="secondary" style={{ display: "block", marginTop: 8 }}>
                  {STATUS_TEXT[detail.status] ?? detail.status}
                </Typography.Text>
              </div>
            )}

            {detail.status === "COMPLETED" && (
              <>
                {detail.file_available && detail.content_type === "video" && (
                  <video
                    ref={videoRef}
                    src={jobMediaUrl(detail.id)}
                    controls
                    style={{ width: "100%", borderRadius: 8, marginBottom: 12, maxHeight: 420, background: "#000" }}
                  />
                )}

                {detail.summary && (
                  <Alert type="success" message={detail.summary} style={{ marginBottom: 12 }} />
                )}

                {detail.knowledge_points.length > 0 && detail.file_available && detail.content_type === "video" && (
                  <Card title="知识点快速回看" size="small" style={{ marginBottom: 12 }}>
                    {detail.knowledge_points.map((kp, i) => (
                      <Tag
                        key={i}
                        style={{ cursor: "pointer", marginBottom: 6 }}
                        onClick={() => kp.start != null && seekTo(kp.start, kp.end ?? undefined)}
                      >
                        ▶ {kp.title}
                        {kp.start != null && ` [${Math.floor(kp.start / 60)}:${String(kp.start % 60).padStart(2, "0")}]`}
                      </Tag>
                    ))}
                  </Card>
                )}
                {detail.tags.length > 0 && (
                  <div style={{ marginBottom: 8 }}>
                    {detail.tags.map((t) => (
                      <Tag key={t}>#{t}</Tag>
                    ))}
                  </div>
                )}

                {/* 行动点联动 */}
                {detail.actions.length > 0 && (
                  <Card title="行动点（一键联动待办 / 日程）" size="small" style={{ marginBottom: 12 }}>
                    {detail.actions.map((a) => (
                      <div key={a.index} style={{ display: "flex", alignItems: "center", padding: "6px 0" }}>
                        <div style={{ flex: 1 }}>
                          {a.converted_todo_id && <Tag color="green">待办 ✓</Tag>}
                          {a.converted_event_id && <Tag color="green">日程 ✓</Tag>}
                          {a.text}
                        </div>
                        <Space>
                          {!a.converted_todo_id && a.suggested === "todo" && (
                            <Button size="small" icon={<ThunderboltOutlined />} onClick={() => todoMut.mutate({ jobId: detail.id, index: a.index })}>
                              转待办
                            </Button>
                          )}
                          {!a.converted_event_id && a.suggested === "event" && eventTarget !== a.index && (
                            <Button size="small" icon={<CalendarOutlined />} onClick={() => { setEventTarget(a.index); eventForm.setFieldsValue({ start_at: dayjs().add(1, "day").hour(9).minute(0), end_at: dayjs().add(1, "day").hour(10).minute(0) }); }}>
                              转日程
                            </Button>
                          )}
                        </Space>
                      </div>
                    ))}
                    {eventTarget !== null && (
                      <Form form={eventForm} layout="inline" style={{ marginTop: 8 }} onFinish={(v) => eventMut.mutate({ jobId: detail.id, index: eventTarget, body: { start_at: v.start_at.toISOString(), end_at: v.end_at ? v.end_at.toISOString() : null } })}>
                        <Form.Item name="start_at" rules={[{ required: true, message: "选择开始时间" }]}>
                          <DatePicker showTime placeholder="开始时间" format="YYYY-MM-DD HH:mm" />
                        </Form.Item>
                        <Form.Item name="end_at">
                          <DatePicker showTime placeholder="结束时间" format="YYYY-MM-DD HH:mm" />
                        </Form.Item>
                        <Form.Item>
                          <Button type="primary" size="small" htmlType="submit" loading={eventMut.isPending}>
                            创建日程
                          </Button>
                          <Button size="small" onClick={() => setEventTarget(null)} style={{ marginLeft: 8 }}>
                            取消
                          </Button>
                        </Form.Item>
                      </Form>
                    )}
                  </Card>
                )}

                {/* 笔记预览 / 编辑 */}
                {noteDetail && !editing && (
                  <Card
                    title={`笔记草稿${noteDetail.status === "draft" ? "（待确认入库）" : "（已入库）"}`}
                    size="small"
                    extra={
                      <Space>
                        <Button size="small" onClick={() => { noteForm.setFieldsValue({ title: noteDetail.title, content: noteDetail.content }); setEditing(true); }}>
                          编辑
                        </Button>
                        {noteDetail.status === "draft" && (
                          <Button size="small" type="primary" onClick={() => publishMut.mutate(noteDetail.id)}>
                            确认入库
                          </Button>
                        )}
                      </Space>
                    }
                  >
                    <MarkdownView
                      content={noteDetail.content}
                      onSeek={detail.content_type === "video" ? seekTo : undefined}
                    />
                  </Card>
                )}
                {noteDetail && editing && (
                  <Card title="编辑笔记" size="small">
                    <Form form={noteForm} layout="vertical" onFinish={(v) => saveNoteMut.mutate({ id: noteDetail.id, body: v })}>
                      <Form.Item name="title" label="标题">
                        <Input />
                      </Form.Item>
                      <Form.Item name="content" label="内容（Markdown）">
                        <Input.TextArea rows={20} style={{ fontFamily: "monospace" }} />
                      </Form.Item>
                      <Space>
                        <Button type="primary" htmlType="submit" loading={saveNoteMut.isPending}>
                          保存
                        </Button>
                        <Button onClick={() => setEditing(false)}>取消</Button>
                      </Space>
                    </Form>
                  </Card>
                )}

                {/* 转写原文（可溯源；文档导入时正文即笔记，不重复展示） */}
                {detail.content_type !== "text" && (
                  <Card title="转写原文" size="small" style={{ marginTop: 12 }}>
                    <Typography.Paragraph style={{ whiteSpace: "pre-wrap", maxHeight: 260, overflow: "auto", fontSize: 13, color: "#555" }}>
                      {detail.full_text || "（无）"}
                    </Typography.Paragraph>
                  </Card>
                )}

                {/* 画面文字（OCR 多模态融合输入） */}
                {detail.ocr_text && (
                  <Card title="画面文字（OCR）" size="small" style={{ marginTop: 12 }}>
                    <Typography.Paragraph style={{ whiteSpace: "pre-wrap", maxHeight: 200, overflow: "auto", fontSize: 13, color: "#555" }}>
                      {detail.ocr_text}
                    </Typography.Paragraph>
                  </Card>
                )}
              </>
            )}
          </>
        )}
      </Drawer>
    </div>
  );
}
