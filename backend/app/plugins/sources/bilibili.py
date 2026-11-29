"""B站内容源插件：yt-dlp 下载，支持 BV/av 链接与 b23.tv 短链。"""

import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from app.plugins.framework.base import BaseContentSourcePlugin, ContentItem
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)

BILIBILI_URL_RE = re.compile(
    r"https?://(?:www\.bilibili\.com/video/(?:BV[\w]+|av\d+)|b23\.tv/[\w]+)/?\S*",
    re.IGNORECASE,
)


class BilibiliError(RuntimeError):
    pass


class BilibiliSourcePlugin(BaseContentSourcePlugin):
    @property
    def plugin_id(self) -> str:
        return "source.bilibili"

    @property
    def plugin_name(self) -> str:
        return "B站视频导入"

    @staticmethod
    def extract_url(input_str: str) -> str | None:
        match = BILIBILI_URL_RE.search(input_str or "")
        if not match:
            return None
        return match.group(0).rstrip("，。、,.！!？?）)】]")

    def match(self, input_str: str) -> bool:
        return self.extract_url(input_str) is not None

    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        url = self.extract_url(input_str)
        if not url:
            raise BilibiliError("输入中未找到 B站视频链接")

        cfg = registry.get_config(self.plugin_id)
        cookies_file = (cfg.get("cookies_file") or "").strip()
        max_mb = int(cfg.get("max_filesize_mb", 500))

        dest_dir = Path(save_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        info = await asyncio.to_thread(
            self._download, url, str(dest_dir), cookies_file, max_mb * 1024 * 1024
        )
        filepath = info.get("_filepath") or ""
        if not filepath or not Path(filepath).exists():
            raise BilibiliError("下载完成但未找到视频文件")

        ts = info.get("timestamp")
        publish_time = (
            datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None) if ts else None
        )
        return ContentItem(
            source_type="bilibili",
            source_url=url,
            title=str(info.get("title") or "B站视频")[:300],
            author=str(info.get("uploader") or "")[:100],
            publish_time=publish_time,
            duration_sec=int(info.get("duration") or 0),
            content_type="video",
            local_file_path=filepath,
            raw_data={"bvid": info.get("id", ""), "webpage_url": info.get("webpage_url", "")},
        )

    def _download(self, url: str, dest_dir: str, cookies_file: str, max_bytes: int) -> dict:
        import yt_dlp

        opts = {
            "outtmpl": f"{dest_dir}/raw.%(ext)s",
            # B站默认取最高清晰度（未登录一般 480p；配置 cookies_file 可提升清晰度）
            "format": "bv*+ba/b[ext=mp4]/best",
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "retries": 3,
            "socket_timeout": 30,
            "max_filesize": max_bytes,
            "overwrites": True,
        }
        if cookies_file and Path(cookies_file).exists():
            opts["cookiefile"] = cookies_file
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
        except yt_dlp.utils.DownloadError as exc:
            raise BilibiliError(
                f"B站解析失败：{str(exc)[:300]}。清晰度受限或风控时可在设置中配置 cookies_file"
            ) from exc
        info = info or {}
        requested = info.get("requested_downloads") or []
        if requested and requested[0].get("filepath"):
            info["_filepath"] = requested[0]["filepath"]
        else:
            with yt_dlp.YoutubeDL({"quiet": True, "outtmpl": f"{dest_dir}/raw.%(ext)s"}) as ydl:
                info["_filepath"] = ydl.prepare_filename(info)
        return info
