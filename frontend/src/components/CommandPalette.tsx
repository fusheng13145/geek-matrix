/** 全局命令面板（Ctrl+K）：聚合搜索 + 快捷动作，借鉴 Notion/Logseq Quick Switcher。 */

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Empty, Input, Modal, Spin, Tag, type InputRef } from "antd";
import {
  CalendarOutlined,
  CheckSquareOutlined,
  DatabaseOutlined,
  DownloadOutlined,
  FileTextOutlined,
  PlusOutlined,
  ReloadOutlined,
  RestOutlined,
  SoundOutlined,
} from "@ant-design/icons";
import { globalSearch, semanticSearch } from "../api";
import { AppstoreOutlined } from "@ant-design/icons";

export interface PaletteAction {
  key: string;
  label: string;
  icon: React.ReactNode;
  path?: string;
  run?: () => void;
}

const HIGHLIGHTS = [
  { key: "semantic", label: "语义检索：按含义查找笔记", icon: <DatabaseOutlined />, path: "/knowledge" },
  { key: "new-note", label: "新建笔记", icon: <PlusOutlined />, path: "/knowledge" },
  { key: "parsing", label: "导入视频/网页解析", icon: <DownloadOutlined />, path: "/parsing" },
  { key: "todos", label: "查看待办清单", icon: <CheckSquareOutlined />, path: "/todos" },
  { key: "schedule", label: "查看日程", icon: <CalendarOutlined />, path: "/schedule" },
  { key: "trash", label: "打开回收站", icon: <RestOutlined />, path: "/knowledge" },
  { key: "reindex", label: "重建向量索引", icon: <ReloadOutlined />, path: "/settings" },
];

export function CommandPalette({
  open,
  onClose,
  onNavigate,
  onAction,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (path: string) => void;
  onAction?: (key: string) => void;
}) {
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(false);
  const [notes, setNotes] = useState<{ id: string; title: string; status: string }[]>([]);
  const [todos, setTodos] = useState<{ id: string; title: string; status: string }[]>([]);
  const [events, setEvents] = useState<{ id: string; title: string }[]>([]);
  const [projects, setProjects] = useState<{ id: string; name: string; status: string }[]>([]);
  const [semantics, setSemantics] = useState<{ id: string; title: string }[]>([]);
  const inputRef = useRef<InputRef>(null);

  useEffect(() => {
    if (open) {
      setQ("");
      setNotes([]);
      setTodos([]);
      setEvents([]);
      setSemantics([]);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [open]);

  useEffect(() => {
    if (!open || !q.trim()) return;
    const handle = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await globalSearch(q.trim());
        setNotes(res.notes);
        setTodos(res.todos);
        setEvents(res.events);
        setProjects(res.projects ?? []);
        if (res.notes.length === 0 && res.todos.length === 0 && res.events.length === 0) {
          // 关键词无命中 → 回退语义检索（按含义找）
          const sem = await semanticSearch(q.trim(), 5).catch(() => []);
          setSemantics(sem.map((s) => ({ id: s.note_id, title: s.title })));
        } else {
          setSemantics([]);
        }
      } finally {
        setLoading(false);
      }
    }, 250);
    return () => clearTimeout(handle);
  }, [q, open]);

  const actions = useMemo(() => {
    const query = q.trim().toLowerCase();
    return HIGHLIGHTS.filter(
      (a) => !query || a.label.toLowerCase().includes(query) || a.key.includes(query),
    ).slice(0, 4);
  }, [q]);

  function go(path: string) {
    onClose();
    onNavigate(path);
  }

  function runAction(a: PaletteAction) {
    onClose();
    if (a.run) a.run();
    else if (a.path) onNavigate(a.path);
  }

  const hasResults = notes.length + todos.length + events.length + semantics.length > 0;

  return (
    <Modal
      title={null}
      open={open}
      onCancel={onClose}
      footer={null}
      width={560}
      styles={{ body: { padding: 0 } }}
      destroyOnClose
    >
      <div style={{ padding: "12px 14px 0" }}>
        <Input
          ref={inputRef}
          placeholder="搜索笔记 / 待办 / 日程，或执行快捷动作…（Esc 关闭）"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          variant="borderless"
          size="large"
        />
      </div>
      <div style={{ maxHeight: 380, overflow: "auto", padding: "8px 8px 12px" }}>
        {loading && (
          <div style={{ textAlign: "center", padding: 16 }}>
            <Spin size="small" />
          </div>
        )}

        {!loading && actions.length > 0 && (
          <Section title="快捷动作">
            {actions.map((a) => (
              <Row key={a.key} icon={a.icon} label={a.label} onClick={() => runAction(a)} />
            ))}
          </Section>
        )}

        {!loading && notes.length > 0 && (
          <Section title="笔记">
            {notes.map((n) => (
              <Row
                key={n.id}
                icon={<FileTextOutlined />}
                label={n.title}
                suffix={n.status === "draft" ? <Tag color="orange">草稿</Tag> : undefined}
                onClick={() => go("/knowledge")}
              />
            ))}
          </Section>
        )}

        {!loading && projects.length > 0 && (
          <Section title="项目">
            {projects.map((pj) => (
              <Row
                key={pj.id}
                icon={<AppstoreOutlined />}
                label={pj.name}
                suffix={<Tag>{pj.status === "active" ? "进行中" : pj.status}</Tag>}
                onClick={() => go("/projects")}
              />
            ))}
          </Section>
        )}

        {!loading && todos.length > 0 && (
          <Section title="待办">
            {todos.map((t) => (
              <Row
                key={t.id}
                icon={<CheckSquareOutlined />}
                label={t.title}
                onClick={() => go("/todos")}
              />
            ))}
          </Section>
        )}

        {!loading && events.length > 0 && (
          <Section title="日程">
            {events.map((e) => (
              <Row
                key={e.id}
                icon={<CalendarOutlined />}
                label={e.title}
                onClick={() => go("/schedule")}
              />
            ))}
          </Section>
        )}

        {!loading && semantics.length > 0 && (
          <Section title="语义相关（按含义匹配）">
            {semantics.map((n, i) => (
              <Row key={i} icon={<SoundOutlined />} label={n.title} onClick={() => go("/knowledge")} />
            ))}
          </Section>
        )}

        {!loading && !hasResults && q.trim() && (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配的内容或动作" />
        )}
        {!loading && !q.trim() && actions.length === 0 && (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="输入以搜索，或选择快捷动作" />
        )}
      </div>
    </Modal>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <div style={{ fontSize: 11, color: "#8b93a7", padding: "4px 12px" }}>{title}</div>
      {children}
    </div>
  );
}

function Row({
  icon,
  label,
  suffix,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  suffix?: React.ReactNode;
  onClick: () => void;
}) {
  return (
    <div
      onClick={onClick}
      style={{
        display: "flex",
        alignItems: "center",
        gap: 10,
        padding: "8px 12px",
        borderRadius: 8,
        cursor: "pointer",
        color: "#2b2f3a",
      }}
      onMouseEnter={(e) => (e.currentTarget.style.background = "#f0f3ff")}
      onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
    >
      <span style={{ color: "#4f6ef2" }}>{icon}</span>
      <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
        {label}
      </span>
      {suffix}
    </div>
  );
}


