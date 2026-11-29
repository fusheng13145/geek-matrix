/** 统一 API 客户端：fetch 封装 + 各模块端点。 */

const BASE = "/api";

export function getToken(): string {
  return localStorage.getItem("gm_token") || "";
}
export function setToken(token: string) {
  if (token) localStorage.setItem("gm_token", token);
  else localStorage.removeItem("gm_token");
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
  };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(`${BASE}${path}`, { headers, ...options });
  if (!resp.ok) {
    let detail = `请求失败（${resp.status}）`;
    try {
      const data = await resp.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    } catch {
      /* keep default */
    }
    if (resp.status === 401) setToken(""); // 过期令牌清理，提示重新登录
    throw new Error(detail);
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

const json = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

// ---------- 认证 ----------
export const authStatus = () => request<{ auth_enabled: boolean }>("/auth/status");
export const login = (username: string, password: string) =>
  request<{ id: string; username: string; access_token: string }>("/auth/login", json({ username, password }));
export const registerUser = (username: string, password: string, display_name?: string) =>
  request<{ id: string; username: string; access_token: string }>("/auth/register", json({ username, password, display_name }));
export const getMe = () => request<{ id: string; username: string; display_name: string }>("/auth/me");
export const logout = () => setToken("");

// ---------- 知识图谱 ----------
export const getGraph = (maxNotes = 60) =>
  request<{
    nodes: { id: string; label: string; type: string; size?: number; status?: string }[];
    edges: { source: string; target: string }[];
  }>(`/graph?max_notes=${maxNotes}`);

// ---------- WebDAV 备份 / ICS ----------
export const webdavBackup = () => request<{ uploaded: string[]; errors: string[]; notes: number }>("/sync/backup", { method: "POST" });
export const icsUrl = () => `${BASE}/events/export.ics`;

// ---------- 周报统计 / 回收站 ----------
export interface WeeklyStats {
  days: { date: string; notes: number; todos_done: number; jobs: number; events: number }[];
  totals: { notes: number; todos_done: number; jobs: number; events: number };
}
export const weeklyStats = (days = 7) =>
  request<WeeklyStats>(`/stats/weekly?days=${days}`);

export interface TrashItem {
  id: string;
  title: string;
  deleted_at: string | null;
  kind: string;
}
export interface TrashData {
  notes: TrashItem[];
  todos: TrashItem[];
  events: TrashItem[];
}
export const listTrash = () => request<TrashData>("/trash");
export const restoreTrashItem = (kind: string, id: string) =>
  request<{ ok: boolean }>(`/trash/${kind}/${id}/restore`, { method: "POST" });
export const purgeTrashItem = (kind: string, id: string) =>
  request<{ ok: boolean }>(`/trash/${kind}/${id}`, { method: "DELETE" });

// ---------- 仪表盘 ----------
export const getDashboard = () => request<import("./types").DashboardData>("/dashboard");

// ---------- 待办 ----------
export const listTodos = (params: { status?: string; priority?: string } = {}) =>
  request<import("./types").Todo[]>(`/todos${toQuery(params)}`);
export const todayTodos = () => request<import("./types").Todo[]>("/todos/today");
export const createTodo = (body: {
  title: string;
  description?: string;
  priority?: string;
  due_at?: string | null;
  project_id?: string | null;
  repeat?: string;
}) => request<import("./types").Todo>("/todos", json(body));
export const updateTodo = (
  id: string,
  body: Partial<{ title: string; description: string; priority: string; status: string; due_at: string | null; project_id: string | null }>,
) =>
  request<import("./types").Todo>(`/todos/${id}`, { method: "PATCH", body: JSON.stringify(body) });
export const deleteTodo = (id: string) => request<{ ok: boolean }>(`/todos/${id}`, { method: "DELETE" });

// ---------- 日程 ----------
export const listEvents = (params: { start?: string; end?: string } = {}) =>
  request<import("./types").Event[]>(`/events${toQuery(params)}`);
export const createEvent = (body: {
  title: string;
  description?: string;
  start_at: string;
  end_at?: string | null;
  all_day?: boolean;
}) => request<import("./types").Event>("/events", json(body));
export const updateEvent = (
  id: string,
  body: Partial<{ title: string; description: string; start_at: string; end_at: string | null; all_day: boolean }>,
) => request<import("./types").Event>(`/events/${id}`, { method: "PATCH", body: JSON.stringify(body) });
export const deleteEvent = (id: string) => request<{ ok: boolean }>(`/events/${id}`, { method: "DELETE" });

// ---------- 笔记 ----------
export interface NoteListParams {
  q?: string;
  status?: string;
  tag?: string;
  limit?: number;
}
export const listNotes = (params: NoteListParams = {}) =>
  request<import("./types").NoteSummary[] | import("./types").SearchHit[]>(`/notes${toQuery(params)}`);
export const getNote = (id: string) => request<import("./types").NoteDetail>(`/notes/${id}`);
export const createNote = (body: { title: string; content: string; tags?: string[] }) =>
  request<import("./types").NoteDetail>("/notes", json(body));
export const updateNote = (id: string, body: Partial<{ title: string; content: string; tags: string[] }>) =>
  request<import("./types").NoteDetail>(`/notes/${id}`, { method: "PATCH", body: JSON.stringify(body) });
export const publishNote = (id: string) =>
  request<import("./types").NoteDetail>(`/notes/${id}/publish`, { method: "POST" });
export const deleteNote = (id: string) => request<{ ok: boolean }>(`/notes/${id}`, { method: "DELETE" });
export const listTags = () => request<{ name: string; count: number }[]>("/notes/tags");
/** Obsidian 导出（浏览器直接下载） */
export const exportNoteUrl = (id: string) => `${BASE}/notes/${id}/export`;
export const exportAllNotesUrl = () => `${BASE}/notes/export/all`;

// ---------- 项目管理 ----------
export const listProjects = (params: { status?: string; q?: string } = {}) =>
  request<import("./types").Project[]>(`/projects${toQuery(params)}`);
export const createProject = (body: {
  name: string;
  description?: string;
  status?: string;
  tech_stack?: string[];
  repo_url?: string;
  local_path?: string;
}) => request<import("./types").Project>("/projects", json(body));
export const updateProject = (
  id: string,
  body: Partial<{
    name: string;
    description: string;
    status: string;
    tech_stack: string[];
    repo_url: string;
    local_path: string;
  }>,
) => request<import("./types").Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(body) });
export const deleteProject = (id: string) =>
  request<{ ok: boolean }>(`/projects/${id}`, { method: "DELETE" });
export const getProjectDetail = (id: string) =>
  request<import("./types").ProjectDetail>(`/projects/${id}`);

// ---------- 智能检索 / RAG / 复习 / 闪卡 / 导图 / 翻译 ----------
export const semanticSearch = (q: string, k = 8) =>
  request<import("./types").SemanticHit[]>(`/search/semantic?q=${encodeURIComponent(q)}&k=${k}`);
export interface GlobalSearchResult {
  projects: { id: string; name: string; status: string; tech_stack: string[] }[];
  notes: { id: string; title: string; status: string; tags: string[] }[];
  todos: { id: string; title: string; status: string; priority: string }[];
  events: { id: string; title: string; start_at: string; all_day: boolean }[];
}
export const globalSearch = (q: string) =>
  request<GlobalSearchResult>(`/search/global?q=${encodeURIComponent(q)}`);
export const askKnowledgeBase = (question: string) =>
  request<import("./types").AskResult>("/search/ask", json({ question }));
export const reindexVectors = () => request<{ indexed: number; failed: number; total: number }>("/search/reindex", { method: "POST" });
export const dueReviews = () =>
  request<
    {
      id: string;
      note_id: string;
      note_title: string;
      knowledge_point: string;
      interval_stage: number;
      due_date: string;
      todo_id: string;
    }[]
  >("/reviews/due");
export const answerReview = (id: string, result: "pass" | "fail") =>
  request<{ id: string; interval_stage: number; due_date: string; status: string }>(
    `/reviews/${id}/answer`,
    json({ result }),
  );
export const generateFlashcards = (noteId: string) =>
  request<import("./types").FlashcardItem[]>(`/notes/${noteId}/flashcards`, { method: "POST" });
export const listFlashcards = (noteId: string) =>
  request<import("./types").FlashcardItem[]>(`/notes/${noteId}/flashcards`);
export const getMindmap = (noteId: string) =>
  request<import("./types").MindmapData>(`/notes/${noteId}/mindmap`);
export interface HabitItem {
  id: string;
  name: string;
  icon: string;
  color: string;
  today_checked: boolean;
  streak: number;
  recent_dates: string[];
  total_checks: number;
}
export const listHabits = () => request<HabitItem[]>("/habits");
export const createHabit = (name: string, icon?: string) =>
  request<{ id: string; name: string }>("/habits", json({ name, icon: icon || "✅" }));
export const toggleHabit = (id: string, date?: string) =>
  request<{ id: string; checked: boolean; streak: number }>(`/habits/${id}/toggle`, json({ date: date || null }));
export const deleteHabit = (id: string) =>
  request<{ ok: boolean }>(`/habits/${id}`, { method: "DELETE" });
export const getProjectCommits = (projectId: string, limit = 5) =>
  request<{ hash: string; author: string; date: string; message: string }[]>(
    `/projects/${projectId}/commits?limit=${limit}`,
  );
export const exportBackup = () =>
  request<{
    version: number;
    projects: unknown[];
    notes: unknown[];
    todos: unknown[];
    events: unknown[];
  }>("/backup/export");
export const importBackup = (data: unknown) =>
  request<{ imported: { projects: number; notes: number; todos: number; events: number } }>(
    "/backup/import",
    json({ data }),
  );
export const getBacklinks = (noteId: string) =>
  request<{ id: string; title: string; excerpt: string }[]>(`/notes/${noteId}/backlinks`);
export const getRelated = (noteId: string, k = 3) =>
  request<{ id: string; title: string; score: number }[]>(`/notes/${noteId}/related?k=${k}`);
export const translateNote = (noteId: string, targetLang: string) =>
  request<{ translation: string; target_lang: string }>(`/notes/${noteId}/translate`, json({ target_lang: targetLang }));

// ---------- 视频解析 ----------
export const uploadVideo = (file: File) => {
  const form = new FormData();
  form.append("file", file);
  return request<import("./types").ParseJob>("/parse/upload", { method: "POST", body: form });
};
export interface ImportResult {
  jobs: import("./types").ParseJob[];
  message: string;
}
export const importUrl = (url: string, forceSource?: string) =>
  request<ImportResult>("/parse/import", json({ url, force_source: forceSource ?? null }));
/** 原始视频地址（支持 Range，供播放器拖动回看） */
export const jobMediaUrl = (jobId: string) => `${BASE}/parse/jobs/${jobId}/media`;
export const listJobs = (limit = 30) => request<import("./types").ParseJob[]>(`/parse/jobs?limit=${limit}`);
export const getJobDetail = (id: string) => request<import("./types").ParseJobDetail>(`/parse/jobs/${id}`);
export const retryJob = (id: string) =>
  request<import("./types").ParseJob>(`/parse/jobs/${id}/retry`, { method: "POST" });
export const deleteJob = (id: string) => request<{ ok: boolean }>(`/parse/jobs/${id}`, { method: "DELETE" });
export const actionToTodo = (jobId: string, index: number, body: { priority?: string } = {}) =>
  request<import("./types").Todo>(`/parse/jobs/${jobId}/actions/${index}/to-todo`, json(body));
export const actionToEvent = (
  jobId: string,
  index: number,
  body: { start_at: string; end_at?: string | null; all_day?: boolean },
) => request<import("./types").Event>(`/parse/jobs/${jobId}/actions/${index}/to-event`, json(body));

// ---------- 设置 ----------
export const listSettings = () => request<import("./types").PluginConfig[]>("/settings");
export const updateSettings = (
  pluginId: string,
  body: { enabled?: boolean; config?: Record<string, unknown> },
) => request<import("./types").PluginConfig>(`/settings/${pluginId}`, { method: "PUT", body: JSON.stringify(body) });
export const getSystemStatus = () => request<import("./types").SystemStatus>("/settings/system");
export const pluginStats = () => request<import("./types").PluginStats[]>("/settings/stats");
export const pluginInvocations = (limit = 50) =>
  request<import("./types").InvocationLog[]>(`/settings/invocations?limit=${limit}`);

// ---------- 工具 ----------
function toQuery(params: object): string {
  const search = new URLSearchParams();
  Object.entries(params as Record<string, unknown>).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") search.set(k, String(v));
  });
  const s = search.toString();
  return s ? `?${s}` : "";
}
