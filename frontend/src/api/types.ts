/** 后端 API 类型定义（与 backend/app/schemas 对应） */

export interface Todo {
  id: string;
  title: string;
  description: string;
  priority: string; // low / medium / high
  status: string; // pending / done
  due_at: string | null;
  source: string;
  source_ref: string;
  project_id: string | null;
  repeat: string;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Event {
  id: string;
  title: string;
  description: string;
  start_at: string;
  end_at: string | null;
  all_day: boolean;
  source: string;
  source_ref: string;
  created_at: string;
  updated_at: string;
}

export interface NoteSummary {
  id: string;
  title: string;
  status: string;
  source_type: string;
  source_url: string;
  tags: string[];
  project_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgePoint {
  id: string;
  title: string;
  content: string;
  level: number;
  start_time: number | null;
  end_time: number | null;
  sort_order: number;
}

export interface NoteDetail extends NoteSummary {
  content: string;
  author: string;
  duration_sec: number;
  knowledge_points: KnowledgePoint[];
}

export interface SearchHit {
  note: NoteSummary;
  snippet: string;
}

export interface ParseJob {
  id: string;
  source_type: string;
  source_url: string;
  title: string;
  status: string;
  error_msg: string;
  result_note_id: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
  /** 去重命中：true 表示返回的是已有任务/已有结果 */
  duplicate?: boolean;
}

export interface ActionItem {
  index: number;
  text: string;
  suggested: string;
  converted_todo_id: string | null;
  converted_event_id: string | null;
}

export interface KPNode {
  title: string;
  content?: string;
  start?: number | null;
  end?: number | null;
  children?: KPNode[];
}

export interface ParseJobDetail extends ParseJob {
  duration_sec: number;
  full_text: string;
  ocr_text: string;
  content_type: string;
  summary: string;
  knowledge_points: KPNode[];
  concepts: { term: string; definition?: string }[];
  highlights: { text: string; start?: number | null }[];
  actions: ActionItem[];
  tags: string[];
  note_id: string | null;
  note_status: string | null;
  file_available: boolean;
}

export interface PluginConfig {
  plugin_id: string;
  name: string;
  plugin_type: string;
  enabled: boolean;
  config: Record<string, unknown>;
}

export interface PluginStats {
  plugin_id: string;
  calls: number;
  success_rate: number;
  avg_ms: number;
  last_error: string;
  last_called_at: string | null;
}

export interface InvocationLog {
  plugin_id: string;
  success: boolean;
  duration_ms: number;
  error: string;
  created_at: string | null;
}

export interface SystemStatus {
  ffmpeg_available: boolean;
  whisper_model_size: string;
  llm_model: string;
  llm_base_url: string;
  llm_connected: boolean;
  storage_dir: string;
}

export interface DashboardData {
  date: string;
  todos_today: Todo[];
  events_today: Event[];
  recent_notes: NoteSummary[];
  recent_jobs: ParseJob[];
  note_count: number;
  reviews_due: {
    id: string;
    note_id: string;
    note_title: string;
    knowledge_point: string;
    interval_stage: number;
    due_date: string;
    todo_id: string;
  }[];
}

export interface SemanticHit {
  note_id: string;
  title: string;
  chunk: string;
  score: number;
}

export interface AskResult {
  answer: string;
  sources: { note_id: string; title: string; score: number }[];
}

export interface FlashcardItem {
  id: string;
  front: string;
  back: string;
  sort_order: number;
}

export interface MindmapData {
  title: string;
  tree: { title: string; key: string; children: { title: string; key: string; children: unknown[] }[] }[];
  markdown: string;
}

export interface Project {
  id: string;
  name: string;
  description: string;
  status: string;
  tech_stack: string[];
  repo_url: string;
  local_path: string;
  start_date: string | null;
  todos_total: number;
  todos_done: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectDetail extends Project {
  todos: { id: string; title: string; status: string; priority: string; due_at: string | null }[];
  events: { id: string; title: string; start_at: string; all_day: boolean }[];
  notes: { id: string; title: string; status: string; updated_at: string }[];
  events_count: number;
  notes_count: number;
}
