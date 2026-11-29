"""网页剪藏插件：trafilatura 提取文章正文，作为纯文本进入 AI 解析链路。"""

import asyncio
import logging
import re
from pathlib import Path

from app.plugins.framework.base import BaseContentSourcePlugin, ContentItem
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)

HTTP_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
# 已由专门插件处理的平台（剪藏插件只兜底普通网页）
CLAIMED_PREFIXES = ("v.douyin.com", "www.douyin.com", "www.iesdouyin.com",
                    "www.bilibili.com", "b23.tv")


class WebClipError(RuntimeError):
    pass


class WebClipSourcePlugin(BaseContentSourcePlugin):
    @property
    def plugin_id(self) -> str:
        return "source.webclip"

    @property
    def plugin_name(self) -> str:
        return "网页剪藏"

    def match(self, input_str: str) -> bool:
        text = (input_str or "").strip()
        if not HTTP_URL_RE.match(text):
            return False
        try:
            host = re.match(r"https?://([^/]+)/", text + "/").group(1)  # type: ignore[union-attr]
        except AttributeError:
            return False
        return not any(host.endswith(p) for p in CLAIMED_PREFIXES)

    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        url = (input_str or "").strip()
        if not HTTP_URL_RE.match(url):
            raise WebClipError(f"无效的网页链接：{url[:100]}")

        dest_dir = Path(save_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        title, author, text = await asyncio.to_thread(self._extract, url)

        dest = dest_dir / "raw.txt"
        dest.write_text(text, encoding="utf-8")
        return ContentItem(
            source_type="webclip",
            source_url=url,
            title=title[:300],
            author=author[:100],
            duration_sec=0,
            content_type="text",
            local_file_path=str(dest),
            raw_data={"chars": len(text)},
        )

    def _extract(self, url: str) -> tuple[str, str, str]:
        """阻塞提取（线程池执行）。返回 (title, author, text)。"""
        import trafilatura

        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            raise WebClipError(f"网页下载失败：{url[:100]}")

        text = (
            trafilatura.extract(
                downloaded, include_comments=False, include_tables=True, favor_recall=True
            )
            or ""
        ).strip()
        if not text:
            raise WebClipError("未能从网页中提取到正文（可能是动态渲染页面或非文章页）")

        title, author = "", ""
        try:
            meta = trafilatura.extract_metadata(downloaded)
            if meta is not None:
                title = (meta.title or "").strip()
                author = (meta.author or "").strip()
        except Exception:  # noqa: BLE001 元数据缺失不影响正文
            pass
        if not title:
            import re as _re

            match = _re.search(r"<title[^>]*>(.*?)</title>", downloaded, _re.S | _re.I)
            title = _re.sub(r"\s+", " ", match.group(1)).strip() if match else url[:80]
        return title, author, text
