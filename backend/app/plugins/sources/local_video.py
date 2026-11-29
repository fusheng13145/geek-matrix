"""本地视频/音频内容源插件：MVP 唯一内容源，校验文件并探测元信息。"""

import logging
import shutil
from pathlib import Path

from app.core.media import media_kind, probe_metadata
from app.plugins.framework.base import BaseContentSourcePlugin, ContentItem

logger = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".ts", ".flv"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


class LocalVideoSourcePlugin(BaseContentSourcePlugin):
    @property
    def plugin_id(self) -> str:
        return "source.local_video"

    @property
    def plugin_name(self) -> str:
        return "本地视频/音频导入"

    def match(self, input_str: str) -> bool:
        """仅处理已存在的本地文件路径（链接导入由后续平台插件接管）。"""
        p = Path(input_str.strip())
        return p.is_file() and p.suffix.lower() in VIDEO_EXTS | AUDIO_EXTS

    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        src = Path(input_str.strip())
        if not src.is_file():
            raise FileNotFoundError(f"文件不存在：{src}")

        ext = src.suffix.lower()
        if ext not in VIDEO_EXTS | AUDIO_EXTS:
            raise ValueError(f"不支持的文件格式：{ext}")

        # 移入任务目录，统一命名 raw{ext}
        dest_dir = Path(save_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"raw{ext}"
        if src.resolve() != dest.resolve():
            shutil.move(str(src), str(dest))

        meta = await probe_metadata(str(dest))
        duration = int(meta.get("duration_sec", 0))
        return ContentItem(
            source_type="local_video",
            source_url="",
            title=src.stem,
            duration_sec=duration,
            content_type=media_kind(str(dest)),
            local_file_path=str(dest),
            raw_data=meta,
        )
