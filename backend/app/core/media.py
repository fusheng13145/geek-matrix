"""FFmpeg / FFprobe 可执行文件探测与调用工具。"""

import asyncio
import json
import logging
import os
import shutil
from pathlib import Path

from app.core.config import BASE_DIR, get_settings

logger = logging.getLogger(__name__)

_FFMPEG_NAMES = ("ffmpeg.exe", "ffmpeg")


def _candidate_dirs() -> list[Path]:
    """常见安装位置（winget / 手动解压）。"""
    local = os.environ.get("LOCALAPPDATA", "")
    return [
        BASE_DIR / ".tools" / "ffmpeg" / "bin",
        Path(local) / "Microsoft" / "WinGet" / "Links" if local else None,
        Path(local) / "Microsoft" / "WinGet" / "Packages" if local else None,
    ]


def _resolve(name: str) -> Path | None:
    settings = get_settings()
    override = settings.ffmpeg_path
    if override:
        p = Path(override)
        if p.is_dir():
            cand = p / name
            if cand.exists():
                return cand
        elif p.exists():
            # 覆盖项直接指向可执行文件，或指向 ffmpeg 时同目录找 ffprobe
            sibling = p.parent / name
            return sibling if sibling.exists() else p

    which = shutil.which(name)
    if which:
        return Path(which)

    for d in _candidate_dirs():
        if d is None:
            continue
        if d.is_file() and d.name.lower() == name.lower():
            return d
        if d.is_dir() and (d / name).exists():
            return d / name

    # winget Packages 目录层级不定，做一次受限 glob 搜索
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        pkg_root = Path(local) / "Microsoft" / "WinGet" / "Packages"
        if pkg_root.is_dir():
            try:
                hits = list(pkg_root.glob(f"*/**/{name}"))
                if hits:
                    return hits[0]
            except OSError:
                pass
    return None


def _imageio_ffmpeg() -> Path | None:
    """pip 包 imageio-ffmpeg 自带的 ffmpeg 二进制（无 ffprobe）。"""
    try:
        import imageio_ffmpeg

        return Path(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:  # noqa: BLE001
        return None


def find_ffmpeg() -> Path | None:
    return _resolve("ffmpeg") or _imageio_ffmpeg()


def find_ffprobe() -> Path | None:
    return _resolve("ffprobe")


async def run_command(exe: Path, args: list[str], timeout: int = 600) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        str(exe), *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        proc.kill()
        raise
    return proc.returncode, stdout.decode(errors="replace"), stderr.decode(errors="replace")


async def probe_metadata(file_path: str) -> dict:
    """媒体元信息：优先 ffprobe；缺失时用 ffmpeg -i 输出解析时长。"""
    ffprobe = find_ffprobe()
    if ffprobe is not None:
        code, out, _ = await run_command(
            ffprobe,
            ["-v", "quiet", "-print_format", "json", "-show_format", file_path],
            timeout=60,
        )
        if code == 0:
            try:
                fmt = json.loads(out).get("format", {})
                return {
                    "duration_sec": int(float(fmt.get("duration", 0))),
                    "format_name": fmt.get("format_name", ""),
                    "size_bytes": int(fmt.get("size", 0) or 0),
                }
            except (ValueError, KeyError):
                return {}

    # 兜底：ffmpeg -i 在无输出文件时以错误码退出，但会把 Duration 打到 stderr
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        return {}
    code, _, err = await run_command(ffmpeg, ["-i", file_path], timeout=60)
    import re

    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if not match:
        return {}
    h, m, s = match.groups()
    duration = int(float(h) * 3600 + float(m) * 60 + float(s))
    return {"duration_sec": duration, "format_name": "", "size_bytes": 0}


def media_kind(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    if ext in {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}:
        return "audio"
    return "video"
