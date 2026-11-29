"""RSS 订阅源插件：解析订阅，列出最新文章，由导入 API 批量建任务（网页剪藏链路）。

fetch() 不用于订阅本身；文章正文由 source.webclip 插件抓取。
"""

import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

import feedparser

from app.plugins.framework.base import BaseContentSourcePlugin, ContentItem
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)

RSS_HINT_RE = re.compile(r"(\.xml$|/feed|/rss|/atom|format=rss|format=atom|\bfeed=?|\brss=?)", re.IGNORECASE)


class RssError(RuntimeError):
    pass


class RssSourcePlugin(BaseContentSourcePlugin):
    @property
    def plugin_id(self) -> str:
        return "source.rss"

    @property
    def plugin_name(self) -> str:
        return "RSS 订阅"

    def match(self, input_str: str) -> bool:
        """URL 关键词启发式匹配（可通过导入 API 的 force_source 强制指定）。"""
        url = (input_str or "").strip()
        return bool(re.match(r"^https?://\S+$", url, re.I)) and bool(RSS_HINT_RE.search(url))

    async def list_entries(self, input_str: str) -> list[dict]:
        """拉取订阅源的最新文章列表（供导入 API 批量建任务）。"""
        cfg = registry.get_config(self.plugin_id)
        max_entries = int(cfg.get("max_entries", 10))

        url = (input_str or "").strip()
        feed = await asyncio.to_thread(feedparser.parse, url)
        if feed.get("bozo") and not feed.get("entries"):
            raise RssError(f"订阅源解析失败：{feed.get('bozo_exception', '无效的 RSS/Atom 地址')[:200]}")

        entries: list[dict] = []
        for entry in feed.entries[:max(1, max_entries)]:
            link = (entry.get("link") or "").strip()
            if not link:
                continue
            published = entry.get("published_parsed") or entry.get("updated_parsed")
            published_dt = (
                datetime.fromtimestamp(
                    __import__("calendar").timegm(published), tz=timezone.utc
                ).replace(tzinfo=None)
                if published
                else None
            )
            entries.append(
                {
                    "url": link,
                    "title": (entry.get("title") or link)[:300],
                    "published_at": published_dt.isoformat() if published_dt else None,
                }
            )
        return entries

    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        """订阅源本身不产出内容；正常流程经由 list_entries 拆分为文章任务。

        保留兜底实现：取最新一篇文章的链接交给网页剪藏逻辑。
        """
        entries = await self.list_entries(input_str)
        if not entries:
            raise RssError("订阅源中没有可导入的文章")
        from app.plugins.sources.webclip import WebClipSourcePlugin

        clipper = WebClipSourcePlugin()
        return await clipper.fetch(entries[0]["url"], save_dir)
