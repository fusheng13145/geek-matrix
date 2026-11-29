"""音频/媒体处理：ffmpeg 提取 16kHz 单声道 WAV，适配 ASR 输入。"""

import logging
from pathlib import Path

from app.core.media import find_ffmpeg, run_command

logger = logging.getLogger(__name__)


class MediaError(RuntimeError):
    pass


async def extract_audio(source_path: str, out_path: str) -> str:
    """从视频提取单声道 16kHz WAV（音频文件直接复制复用）。"""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if Path(source_path).suffix.lower() == ".wav":
        import shutil

        shutil.copyfile(source_path, out)
        return str(out)

    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        raise MediaError("未找到 FFmpeg，请安装后重试（或通过 FFMPEG_PATH 指定路径）")

    code, _, err = await run_command(
        ffmpeg,
        ["-y", "-i", source_path, "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(out)],
        timeout=1800,
    )
    if code != 0 or not out.exists():
        raise MediaError(f"音频提取失败：{err[-500:]}")
    return str(out)
