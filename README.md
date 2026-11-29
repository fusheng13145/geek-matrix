# 极客矩阵 · 个人知识工作台

个人专属工作台：**待办清单 + 知识库 + 日程管理 + 视频知识解析**，统一插件化架构支撑后续扩展。

「一键导入 → AI 提炼 → 知识沉淀 → 待办/日程联动」的完整闭环，本地优先、数据自主可控。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | FastAPI + SQLAlchemy 2.0 (async) + Pydantic v2 + Alembic |
| 异步任务 | 自建轻量 DB 任务队列（jobs 表 + 独立 worker 进程，断点续传） |
| 数据库 | SQLite（WAL，FTS5 + jieba 中文全文检索）→ 后期可迁移 PostgreSQL |
| 大模型 | 本地 Qwen（Ollama OpenAI 兼容接口，可换 vLLM / LM Studio / 云端 API） |
| 语音转写 | faster-whisper（模型尺寸可配） |
| OCR | RapidOCR（关键帧抽取 + 感知哈希画面去重 + 时间轴合并，融合进 AI 提示词） |
| 内容源 | 本地文件（视频/音频/PDF/TXT/MD）、抖音、B站（yt-dlp）、网页剪藏（trafilatura）、RSS |
| 语义检索/RAG | 本机 bge-m3 向量（Ollama /v1/embeddings）+ numpy 余弦检索，跨笔记 AI 问答带来源标注 |
| 复习联动 | 艾宾浩斯曲线 1/2/4/7/15 天（答错重置），到期自动生成复习待办 |
| 多用户 | JWT 认证（`AUTH_ENABLED` 开关，默认本机单用户免登录），数据按 user_id 隔离 |
| 生态 | 知识图谱（力导向）、日历 .ics 导出/订阅、WebDAV 备份、Bark 推送、浏览器扩展（extension/） |
| 前端 | Vite + React + TypeScript + Ant Design 5 + TanStack Query |
| LLM 插件 | 知识点提取 / 闪卡生成 / 笔记翻译（Pydantic 结构化输出 + 长视频分段/长文档切块合并） |

## 目录结构

```text
geek-matrix/
├── backend/
│   ├── app/
│   │   ├── core/        # 配置 / 数据库 / 日志 / 媒体工具
│   │   ├── models/      # SQLAlchemy 模型
│   │   ├── schemas/     # Pydantic 校验
│   │   ├── api/         # 路由（todos / events / notes / parse / settings / dashboard）
│   │   ├── services/    # 笔记服务（FTS 索引）/ 解析任务服务
│   │   ├── plugins/     # 插件框架（基类 / 注册中心）+ 内容源 + AI 插件
│   │   └── worker/      # DB 任务队列 worker + 解析 pipeline
│   ├── alembic/         # 数据库迁移
│   └── tests/           # pytest
├── frontend/
│   └── src/
│       ├── api/         # 请求客户端 + 类型
│       ├── pages/       # 工作台 / 视频解析 / 知识库 / 待办 / 日程 / 设置
│       └── components/
└── docs/                # 方案文档
```

## 环境要求

- Python 3.11+
- Node 20+
- FFmpeg（视频音频提取依赖；安装后加入 PATH，或在 `backend/.env` 设置 `FFMPEG_PATH`）
- Ollama（或其他 OpenAI 兼容模型服务），已拉取模型如 `qwen2.5:7b-instruct`

## 快速启动

### 1. 后端

```bash
cd backend
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"      # Windows
# Linux/macOS: pip install -e ".[dev]"

cp .env.example .env                       # 按需修改（模型地址/whisper 尺寸等）
.venv/Scripts/python -m alembic upgrade head

# 启动 API（终端 1）
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
# 启动解析 worker（终端 2）
.venv/Scripts/python -m app.worker.main
```

### 2. 前端

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173（/api 已代理到 8000）
```

### 3. 使用

1. 打开工作台 → 「视频解析」→ 拖拽/选择本地视频或音频文件上传
2. worker 自动执行：音频提取 → 语音转写 → AI 知识点提炼 → 生成 Markdown 笔记草稿
3. 在任务详情中编辑确认笔记入库；行动点一键转待办或创建日程
4. 「知识库」中全文检索（中文分词），「设置」中热更新模型与插件配置

## 测试

```bash
cd backend
.venv/Scripts/python -m pytest tests/ -q
```

测试覆盖：待办/日程/笔记 CRUD、中文全文检索、行动点联动、任务队列重试与恢复、
pipeline 单元测试（长视频分段、LLM 输出校验、Markdown 模板，LLM/ASR 均为 mock）。

## 路线图

- **阶段二（已完成）**：抖音导入插件（yt-dlp）、OCR + 多模态融合、时间戳跳转回看、导入去重
- **阶段三（已完成）**：插件调用统计、B站/网页剪藏/RSS 内容源、PDF/纯文本导入、Obsidian 导出、标签自动对齐
- **阶段四（已完成）**：向量语义检索、跨笔记 RAG 问答、艾宾浩斯复习联动（1/2/4/7/15 天）、闪卡生成、思维导图、翻译、朗读
- **阶段五（已完成）**：多用户认证（可选开关）、知识图谱、日历 .ics 导出/订阅、WebDAV 备份、Bark 推送、浏览器扩展、播客 RSS 音频
- **借鉴集成（已完成）**：Ctrl+K 全局命令面板（Notion/Logseq 式）、记录热力图（Memos 式）、双向链接（Obsidian/Logseq 式 `[[]]`+反链面板）、相关笔记推荐（Reor 式语义关联）、桌面版打包
- **待办**：邮件聚合（IMAP）、看板视图（需引入拖拽依赖，暂缓）、PostgreSQL/MinIO 实际切换

## 桌面版（双击运行）

技术方案：**pywebview 原生窗口 + PyInstaller 打包**（纯 Python 栈，单进程内嵌 API 服务与解析 worker，前端由后端静态托管，无需 Node 运行时与浏览器）。

### 构建（开发者）

```bash
# 0) 前置：backend/.venv 已装依赖，Node 可用
cd backend
python build_desktop.py            # 前端构建 → 复制产物 → PyInstaller 打包（一次完成）
python build_desktop.py --skip-frontend   # 复用已有前端产物增量打包
```

产物：`backend/dist/极客矩阵/`（onedir 目录，含 `极客矩阵.exe` 与运行时）。

### 安装与运行（使用者）

1. 把整个 `dist/极客矩阵/` 目录拷贝到任意位置（如 `D:\极客矩阵\`）
2. 双击 `极客矩阵.exe` —— 自动打开原生窗口，数据保存在同目录 `data/` 下（数据库/存储/日志），随目录拷贝即迁移
3. 可选：右键发送到桌面快捷方式；`Ctrl+K` 打开全局搜索面板

### 构建验证（自动化冒烟）

```bash
.\dist\极客矩阵\极客矩阵.exe --smoke-test
type dist\极客矩阵\desktop-smoke-result.txt   # 期望输出：DESKTOP_SMOKE_OK port=xxxx
```

说明：
- 语音转写模型（whisper）首次解析时联网下载；桌面版同样支持 `AUTH_ENABLED` 等环境变量（在 exe 同目录放 `.env`）
- 打包体积约 1.5-2 GB（内含 whisper/onnxruntime/ffmpeg 运行时）；如需瘦身体积，可在 spec 中排除不需要的组件

## 升级与扩展说明

- **PostgreSQL**：代码通过 SQLAlchemy URL 连接数据库，切换时安装 `asyncpg` 并把 `.env` 的
  `DB_PATH` 换为连接串（如 `postgresql+asyncpg://user:pass@host/db`），再运行
  `alembic upgrade head` 即可；FTS5 全文检索需相应替换为 PostgreSQL 中文分词方案。
- **MinIO/S3 对象存储**：当前媒体文件走本地目录（`DATA_DIR`）；接入对象存储需将
  `app/worker/pipeline` 的文件读写替换为 S3 SDK，接口层已集中，改动面可控。
- **邮件聚合**：列入待办（IMAP 拉取 → 网页剪藏链路），未在本版实现。
- **公众号文章**：无需专门插件，`mp.weixin.qq.com` 文章链接直接走网页剪藏即可。
- **浏览器扩展**：在 Chrome `chrome://extensions` 开发者模式加载 `extension/` 目录，
  弹窗中填写服务地址与令牌（多用户模式）后即可右键/点击一键导入。

## 合规说明

所有解析内容仅限个人学习使用，禁止二次分发与商用传播；视频下载严格限制频率，禁止批量爬取，尊重原作者知识产权。
