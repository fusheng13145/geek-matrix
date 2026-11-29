"""播客音频内容源插件：下载音频文件（mp3/m4a 等），直接进入 ASR 解析链路。"""

import asyncio
import logging
from pathlib import Path

import httpx

from app.plugins.framework.base import BaseContentSourcePlugin, ContentItem
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)

AUDIO_URL_RE = __import__("re").compile(
    r"^https?://\S+\.(mp3|m4a|aac|wav|ogg|opus)(\?\S*)?$", __import__("re").IGNORECASE
)


class PodcastError(RuntimeError):
    pass


class PodcastSourcePlugin(BaseContentSourcePlugin):
    @property
    def plugin_id(self) -> str:
        return "source.podcast"

    @property
    def plugin_name(self) -> str:
        return "播客音频导入"

    def match(self, input_str: str) -> bool:
        return bool(AUDIO_URL_RE.match((input_str or "").strip()))

    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        url = (input_str or "").strip()
        if not AUDIO_URL_RE.match(url):
            raise PodcastError(f"不是直接的音频文件地址：{url[:100]}")

        cfg = registry.get_config(self.plugin_id)
        max_bytes = int(cfg.get("max_filesize_mb", 300)) * 1024 * 1024

        dest_dir = Path(save_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        ext = url.split("?")[0].rsplit(".", 1)[-1].lower()
        dest = dest_dir / f"raw.{ext}"

        downloaded = 0
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            async with client.stream("GET", url) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("content-length", 0) or 0)
                if total and total > max_bytes:
                    raise PodcastError(f"音频超过大小限制（{max_bytes // 1024 // 1024} MB）")
                with dest.open("wb") as f:
                    async for chunk in resp.aiter_bytes(1024 * 256):
                        downloaded += len(chunk)
                        if downloaded > max_bytes:
                            raise PodcastError("音频超过大小限制，已中断下载")
                        f.write(chunk)

        if not dest.exists() or dest.stat().st_size == 0:
            raise PodcastError("音频下载失败（空文件）")
        return ContentItem(
            source_type="podcast",
            source_url=url,
            title="",
            duration_sec=0,
            content_type="audio",
            local_file_path=str(dest),
            raw_data={"size_bytes": dest.stat().st_size},
        )
