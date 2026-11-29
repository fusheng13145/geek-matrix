"""插件注册中心：默认插件声明 + 自动扫描注册 + 配置中心（DB 热更新）。"""

import importlib
import inspect
import logging
import pkgutil

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.plugin import PluginConfig
from app.plugins.framework.base import (
    BaseAIPlugin,
    BaseContentSourcePlugin,
    BaseToolPlugin,
)

logger = logging.getLogger(__name__)


def _settings_to_dict() -> dict:
    s = get_settings()
    return {
        "base_url": s.llm_base_url,
        "model": s.llm_model,
        "api_key": s.llm_api_key,
        "temperature": s.llm_temperature,
    }


def _default_plugins() -> list[dict]:
    return [
        {
            "plugin_id": "source.local_video",
            "name": "本地文件导入（视频/音频/文档）",
            "plugin_type": "source",
            "config": {"max_upload_mb": get_settings().max_upload_mb},
        },
        {
            "plugin_id": "source.douyin",
            "name": "抖音视频导入（yt-dlp）",
            "plugin_type": "source",
            "config": {"max_filesize_mb": 500, "cookies_file": ""},
        },
        {
            "plugin_id": "source.bilibili",
            "name": "B站视频导入（yt-dlp）",
            "plugin_type": "source",
            "config": {"max_filesize_mb": 500, "cookies_file": ""},
        },
        {
            "plugin_id": "source.webclip",
            "name": "网页剪藏",
            "plugin_type": "source",
            "config": {},
        },
        {
            "plugin_id": "source.rss",
            "name": "RSS 订阅",
            "plugin_type": "source",
            "config": {"max_entries": 10, "podcast_audio": True},
        },
        {
            "plugin_id": "source.podcast",
            "name": "播客音频导入",
            "plugin_type": "source",
            "config": {"max_filesize_mb": 300},
        },
        {
            "plugin_id": "tool.bark",
            "name": "消息推送（Bark）",
            "plugin_type": "tool",
            "config": {"server": "https://api.day.app", "device_key": "", "notify_on_complete": True},
        },
        {
            "plugin_id": "tool.webdav",
            "name": "WebDAV 备份",
            "plugin_type": "tool",
            "config": {"url": "", "username": "", "password": "", "remote_dir": "geek-matrix"},
        },
        {
            "plugin_id": "ai.llm",
            "name": "大模型服务（OpenAI 兼容接口）",
            "plugin_type": "ai",
            "config": _settings_to_dict(),
        },
        {
            "plugin_id": "ai.ocr",
            "name": "画面文字识别（RapidOCR）",
            "plugin_type": "ai",
            "config": {"enabled": True, "interval_sec": 5, "max_frames": 80, "phash_threshold": 6},
        },
        {
            "plugin_id": "ai.embedding",
            "name": "文本向量（语义检索/RAG）",
            "plugin_type": "ai",
            "config": {
                "base_url": get_settings().llm_base_url,
                "model": "bge-m3",
                "chunk_chars": 500,
                "chunk_overlap": 80,
            },
        },
        {
            "plugin_id": "ai.asr",
            "name": "语音转写（faster-whisper）",
            "plugin_type": "ai",
            "config": {
                "model_size": get_settings().whisper_model_size,
                "device": get_settings().whisper_device,
                "compute_type": get_settings().whisper_compute_type,
            },
        },
        {
            "plugin_id": "ai.knowledge_extract",
            "name": "知识点提取",
            "plugin_type": "ai",
            "config": {"max_segment_sec": 600, "retry_times": 1},
        },
        {
            "plugin_id": "ai.flashcards",
            "name": "闪卡生成",
            "plugin_type": "ai",
            "config": {"max_cards": 10},
        },
        {
            "plugin_id": "ai.translate",
            "name": "笔记翻译",
            "plugin_type": "ai",
            "config": {},
        },
    ]


class PluginRegistry:
    """管理插件类实例与配置。ai.llm / ai.asr 为共享配置项（无独立类）。"""

    def __init__(self) -> None:
        self._instances: dict[str, object] = {}
        self._configs: dict[str, dict] = {}
        self._enabled: dict[str, bool] = {}
        self._names: dict[str, str] = {}
        self._types: dict[str, str] = {}
        self._loaded = False

    # ---- 加载 ----
    async def load(self, session: AsyncSession) -> None:
        defaults = {d["plugin_id"]: d for d in _default_plugins()}

        # 1) 确保默认插件配置行存在
        rows = {
            r.plugin_id: r
            for r in (await session.execute(select(PluginConfig))).scalars().all()
        }
        for pid, d in defaults.items():
            if pid not in rows:
                import json

                row = PluginConfig(
                    plugin_id=pid, name=d["name"], plugin_type=d["plugin_type"],
                    enabled=True, config_json=json.dumps(d["config"], ensure_ascii=False),
                )
                session.add(row)
                rows[pid] = row
        await session.commit()

        # 2) 自动扫描插件目录并注册实例
        self._scan_and_instantiate()

        # 3) 配置合并到内存：默认值 <- DB
        merged: dict[str, dict] = {}
        for pid, d in defaults.items():
            merged[pid] = dict(d["config"])
        import json

        for pid, row in rows.items():
            db_cfg = {}
            try:
                db_cfg = json.loads(row.config_json or "{}")
            except ValueError:
                pass
            merged.setdefault(pid, {}).update(db_cfg or {})
            self._names[pid] = row.name
            self._types[pid] = row.plugin_type
            self._enabled[pid] = bool(row.enabled)

        self._configs = merged
        self._loaded = True
        logger.info("插件注册完成：%s", sorted(self._configs.keys()))

    def _scan_and_instantiate(self) -> None:
        import app.plugins.ai as ai_pkg
        import app.plugins.sources as sources_pkg
        import app.plugins.tools as tools_pkg

        for pkg in (sources_pkg, ai_pkg, tools_pkg):
            for mod_info in pkgutil.iter_modules(pkg.__path__):
                module = importlib.import_module(f"{pkg.__name__}.{mod_info.name}")
                for _, obj in inspect.getmembers(module, inspect.isclass):
                    if (
                        issubclass(obj, (BaseContentSourcePlugin, BaseAIPlugin, BaseToolPlugin))
                        and obj.__module__ == module.__name__
                        and obj not in (BaseContentSourcePlugin, BaseAIPlugin, BaseToolPlugin)
                    ):
                        try:
                            inst = obj()
                            self._instances[inst.plugin_id] = inst
                            self._names.setdefault(inst.plugin_id, inst.plugin_name)
                            self._types.setdefault(
                                inst.plugin_id,
                                "source"
                                if isinstance(inst, BaseContentSourcePlugin)
                                else "tool"
                                if isinstance(inst, BaseToolPlugin)
                                else "ai",
                            )
                        except Exception:  # noqa: BLE001 插件实例化失败不影响核心
                            logger.exception("插件实例化失败：%s", obj.__name__)

    async def reload(self, session: AsyncSession) -> None:
        self._loaded = False
        self._instances.clear()
        await self.load(session)

    # ---- 查询 ----
    def ensure_loaded(self) -> None:
        if not self._loaded:
            raise RuntimeError("插件注册中心尚未加载")

    def get_config(self, plugin_id: str) -> dict:
        self.ensure_loaded()
        return dict(self._configs.get(plugin_id, {}))

    def is_enabled(self, plugin_id: str) -> bool:
        self.ensure_loaded()
        return self._enabled.get(plugin_id, False)

    def plugin_ids(self) -> list[str]:
        self.ensure_loaded()
        return sorted(self._configs.keys())

    def plugin_name(self, plugin_id: str) -> str:
        return self._names.get(plugin_id, plugin_id)

    def plugin_type(self, plugin_id: str) -> str:
        return self._types.get(plugin_id, "source")

    def instance(self, plugin_id: str) -> object | None:
        self.ensure_loaded()
        return self._instances.get(plugin_id)

    def source_plugins(self) -> list[BaseContentSourcePlugin]:
        return [
            i for i in self._instances.values()
            if isinstance(i, BaseContentSourcePlugin)
        ]

    def route_source(self, input_str: str) -> BaseContentSourcePlugin | None:
        """按输入内容自动匹配内容源插件（调用路由）。"""
        for plugin in self.source_plugins():
            if plugin.match(input_str):
                return plugin
        return None

    def ai_plugins(self) -> list[BaseAIPlugin]:
        return [i for i in self._instances.values() if isinstance(i, BaseAIPlugin)]


registry = PluginRegistry()
