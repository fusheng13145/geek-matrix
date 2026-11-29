"""本地文件内容源插件：视频/音频/文档（PDF、纯文本）统一入口。"""

import asyncio
import logging
import shutil
from pathlib import Path

from app.core.media import media_kind, probe_metadata
from app.plugins.framework.base import BaseContentSourcePlugin, ContentItem

logger = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".ts", ".flv"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
DOC_EXTS = {".pdf", ".txt", ".md", ".markdown"}


def extract_document_text(file_path: Path) -> str:
    """PDF/纯文本 → 正文文本（阻塞，线程池调用）。"""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:  # noqa: BLE001 单页解析失败跳过
                continue
        return "\n\n".join(p for p in pages if p.strip()).strip()

    # txt / md：编码探测
    for encoding in ("utf-8", "gbk"):
        try:
            return file_path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return file_path.read_text(encoding="utf-8", errors="replace")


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
        return p.is_file() and p.suffix.lower() in VIDEO_EXTS | AUDIO_EXTS | DOC_EXTS

    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        src = Path(input_str.strip())
        if not src.is_file():
            raise FileNotFoundError(f"文件不存在：{src}")

        ext = src.suffix.lower()
        if ext not in VIDEO_EXTS | AUDIO_EXTS | DOC_EXTS:
            raise ValueError(f"不支持的文件格式：{ext}")

        # 移入任务目录，统一命名 raw{ext}
        dest_dir = Path(save_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)

        # 文档：抽取正文为 raw.txt，进入纯文本解析链路
        if ext in DOC_EXTS:
            text = await asyncio.to_thread(extract_document_text, src)
            if not text.strip():
                raise ValueError(f"未能从文档中提取到文本：{src.name}")
            dest = dest_dir / "raw.txt"
            dest.write_text(text, encoding="utf-8")
            return ContentItem(
                source_type="local_video",
                source_url="",
                title=src.stem,
                duration_sec=0,
                content_type="text",
                local_file_path=str(dest),
                raw_data={"orig_ext": ext, "chars": len(text)},
            )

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
