/** 界面统一中文文案映射：状态 / 来源 / 插件字段 / 类型。 */

export const PARSE_STATUS_LABELS: Record<string, string> = {
  PENDING: "排队中",
  EXTRACTING: "提取音频",
  TRANSCRIBING: "语音转写",
  ANALYZING: "AI 解析",
  COMPLETED: "已完成",
  FAILED: "失败",
};

export const SOURCE_TYPE_LABELS: Record<string, string> = {
  local_video: "本地文件",
  douyin: "抖音",
  bilibili: "B站",
  webclip: "网页剪藏",
  rss: "RSS 订阅",
  podcast: "播客",
};

export const PLUGIN_TYPE_LABELS: Record<string, string> = {
  source: "内容源",
  ai: "AI 能力",
  tool: "工具",
};

export const NOTE_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  published: "已入库",
};

/** 设置页技术字段 → 中文标签（未收录的键原样展示）。 */
export const PLUGIN_FIELD_LABELS: Record<string, string> = {
  base_url: "服务地址",
  url: "服务地址",
  model: "模型名称",
  api_key: "API 密钥",
  temperature: "生成随机度",
  num_ctx: "上下文长度",
  max_upload_mb: "上传大小上限（MB）",
  model_size: "模型尺寸",
  device: "运行设备",
  compute_type: "计算精度",
  interval_sec: "抽帧间隔（秒）",
  max_frames: "最大帧数",
  phash_threshold: "画面相似阈值",
  max_segment_sec: "长视频分段时长（秒）",
  retry_times: "校验重试次数",
  chunk_chars: "向量切块大小",
  chunk_overlap: "向量切块重叠",
  max_doc_chars: "文档切块字符数",
  max_filesize_mb: "文件大小上限（MB）",
  cookies_file: "Cookies 文件路径",
  max_entries: "单次导入条数",
  podcast_audio: "识别播客音频",
  server: "推送服务器",
  device_key: "设备密钥",
  notify_on_complete: "解析完成后推送",
  remote_dir: "网盘远端目录",
  username: "用户名",
  password: "密码",
  enabled: "启用",
};

export function parseStatusLabel(status: string): string {
  return PARSE_STATUS_LABELS[status] ?? status;
}

export function sourceTypeLabel(t: string): string {
  return SOURCE_TYPE_LABELS[t] ?? t;
}

export function fieldLabel(key: string): string {
  return PLUGIN_FIELD_LABELS[key] ?? key;
}
