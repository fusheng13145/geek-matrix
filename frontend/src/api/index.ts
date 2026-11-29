/** 统一 API 客户端：fetch 封装 + 各模块端点。 */

const BASE = "/api";

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const resp = await fetch(`${BASE}${path}`, {
    headers: options.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    let detail = `请求失败（${resp.status}）`;
    try {
      const data = await resp.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    } catch {
      /* keep default */
    }
    throw new Error(detail);
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

const json = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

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
}) => request<import("./types").Todo>("/todos", json(body));
export const updateTodo = (id: string, body: Partial<{ title: string; description: string; priority: string; status: string; due_at: string | null }>) =>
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
