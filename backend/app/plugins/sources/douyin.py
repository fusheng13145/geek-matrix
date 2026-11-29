"""抖音内容源插件：yt-dlp 下载，支持分享口令 / 短链 / 完整链接三种输入。

合规约束：仅个人学习低频使用，插件不提供批量能力；下载失败重试由队列层承担，
最终失败时错误信息保留（前端降级提示）。
"""

import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from app.plugins.framework.base import BaseContentSourcePlugin, ContentItem
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)

# 分享口令 / 短链 / 完整链接中都能提取出 URL
DOUYIN_URL_RE = re.compile(
    r"https?://(?:v\.douyin\.com|www\.douyin\.com|www\.iesdouyin\.com)/[\w\-./?=&%]+",
    re.IGNORECASE,
)


class DouyinError(RuntimeError):
    pass


class DouyinSourcePlugin(BaseContentSourcePlugin):
    @property
    def plugin_id(self) -> str:
        return "source.douyin"

    @property
    def plugin_name(self) -> str:
        return "抖音视频导入"

    @staticmethod
    def extract_url(input_str: str) -> str | None:
        """从任意文本（含分享口令）中提取抖音链接。"""
        match = DOUYIN_URL_RE.search(input_str or "")
        if not match:
            return None
        return match.group(0).rstrip("，。、,.！!？?）)】]")

    def match(self, input_str: str) -> bool:
        return self.extract_url(input_str) is not None

    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        url = self.extract_url(input_str)
        if not url:
            raise DouyinError("输入中未找到抖音链接（支持分享口令 / 短链 / 完整链接）")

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
            raise DouyinError("下载完成但未找到视频文件")

        publish_time = None
        ts = info.get("timestamp") or info.get("release_timestamp")
        if ts:
            publish_time = datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
        elif info.get("upload_date"):
            try:
                publish_time = datetime.strptime(info["upload_date"], "%Y%m%d")
            except ValueError:
                publish_time = None

        return ContentItem(
            source_type="douyin",
            source_url=url,
            title=str(info.get("title") or "抖音视频")[:300],
            author=str(info.get("uploader") or info.get("channel") or "")[:100],
            publish_time=publish_time,
            duration_sec=int(info.get("duration") or 0),
            content_type="video",
            local_file_path=filepath,
            raw_data={"extractor": info.get("extractor_key", ""), "webpage_url": info.get("webpage_url", "")},
        )

    def _download(self, url: str, dest_dir: str, cookies_file: str, max_bytes: int) -> dict:
        """阻塞下载（线程池执行）。返回 info dict，含 _filepath。"""
        import yt_dlp

        opts = {
            "outtmpl": f"{dest_dir}/raw.%(ext)s",
            # 无水印优先：抖音 best 一般即为无水印源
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
            msg = str(exc)
            if "max-filesize" in msg.lower() or "larger than" in msg.lower():
                raise DouyinError("视频超过大小限制，已取消下载") from exc
            raise DouyinError(
                f"抖音解析失败：{msg[:300]}。若为私密/风控视频，可在设置中配置 cookies_file 后重试"
            ) from exc

        info = info or {}
        requested = info.get("requested_downloads") or []
        if requested and requested[0].get("filepath"):
            info["_filepath"] = requested[0]["filepath"]
        else:
            # 退化：按 outtmpl 推断
            with yt_dlp.YoutubeDL({"quiet": True, "outtmpl": f"{dest_dir}/raw.%(ext)s"}) as ydl:
                info["_filepath"] = ydl.prepare_filename(info)
        return info
