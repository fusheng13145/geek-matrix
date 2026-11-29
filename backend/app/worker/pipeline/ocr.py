"""画面文字识别：关键帧抽取（ffmpeg 定间隔）→ 感知哈希去重 → RapidOCR → 时间轴合并。

产物 frames_ocr.json（含帧级结果与合并文本），断点续传时直接复用。
"""

import asyncio
import json
import logging
from pathlib import Path

from app.core.media import find_ffmpeg, run_command
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)


class OCRError(RuntimeError):
    pass


_ENGINE = None


def _get_engine():  # noqa: ANN202
    """RapidOCR 引擎懒加载（首次较慢，进程内缓存）。"""
    global _ENGINE
    if _ENGINE is None:
        try:
            from rapidocr import RapidOCR
        except ImportError:
            try:
                from rapidocr_onnxruntime import RapidOCR  # type: ignore
            except ImportError as exc:
                raise OCRError("RapidOCR 未安装（pip install rapidocr）") from exc
        _ENGINE = RapidOCR()
    return _ENGINE


def _ocr_image(engine, image_path: str) -> list[str]:  # noqa: ANN001
    """单帧 OCR，兼容 rapidocr 新旧版本的返回结构。"""
    result = engine(image_path)
    # 新版（rapidocr>=2）：RapidOCROutput，含 txts/scores
    txts = getattr(result, "txts", None)
    if txts:
        return [str(t).strip() for t in txts if str(t).strip()]
    # 旧版（rapidocr_onnxruntime）：[[box, text, score], ...] 或 (result, elapse)
    if isinstance(result, tuple):
        result = result[0]
    if isinstance(result, list):
        return [
            str(item[1]).strip()
            for item in result
            if isinstance(item, (list, tuple)) and len(item) >= 2 and str(item[1]).strip()
        ]
    return []


def _frame_time(index: int, interval_sec: int) -> int:
    return index * interval_sec  # frame_0001 对应 0s


def _phash(image_path: str):  # noqa: ANN202
    import imagehash
    from PIL import Image

    with Image.open(image_path) as img:
        return imagehash.phash(img)


def _merge_timeline(frames: list[dict]) -> str:
    """时间轴合并：相邻相似帧的重复文字只保留首次出现时间。"""
    lines: list[str] = []
    last_texts: set[str] = set()
    for frame in frames:
        new_texts = [t for t in frame.get("texts", []) if t not in last_texts]
        if not new_texts:
            continue
        ts = frame.get("start", 0)
        mm, ss = ts // 60, ts % 60
        lines.append(f"[画面文字 {mm:02d}:{ss:02d}] " + " ".join(new_texts))
        last_texts = set(frame.get("texts", []))
    return "\n".join(lines)


async def run_ocr(video_path: str, frames_dir: str, artifact_path: str) -> dict:
    """抽取关键帧并识别，返回 {"frames": [...], "text": 合并文本}；产物落盘。"""
    cfg = registry.get_config("ai.ocr")
    interval = max(1, int(cfg.get("interval_sec", 5)))
    max_frames = max(1, int(cfg.get("max_frames", 80)))
    phash_threshold = int(cfg.get("phash_threshold", 6))

    frames_dir_path = Path(frames_dir)
    frames_dir_path.mkdir(parents=True, exist_ok=True)

    # 1) 关键帧抽取：每 interval 秒一帧，限制最大帧数
    existing = sorted(frames_dir_path.glob("frame_*.jpg"))
    if not existing:
        ffmpeg = find_ffmpeg()
        if ffmpeg is None:
            raise OCRError("未找到 FFmpeg，无法抽取关键帧")
        fps_expr = f"fps=1/{interval}"
        code, _, err = await run_command(
            ffmpeg,
            [
                "-y", "-i", video_path,
                "-vf", fps_expr,
                "-frames:v", str(max_frames),
                "-q:v", "2",
                str(frames_dir_path / "frame_%04d.jpg"),
            ],
            timeout=900,
        )
        if code != 0 and not any(frames_dir_path.glob("frame_*.jpg")):
            raise OCRError(f"关键帧抽取失败：{err[-300:]}")
        existing = sorted(frames_dir_path.glob("frame_*.jpg"))

    # 2) 逐帧 OCR + 感知哈希去重（重复画面不重复识别）
    engine = _get_engine()
    frames: list[dict] = []
    last_hash = None

    def _process_frame(idx: int, path: Path) -> dict | None:
        nonlocal last_hash
        try:
            h = _phash(str(path))
            if last_hash is not None and (h - last_hash) <= phash_threshold:
                # 与上一帧画面高度相似，文字沿用上一帧（时间轴合并时自动去重）
                return None
            last_hash = h
            texts = _ocr_image(engine, str(path))
        except Exception as exc:  # noqa: BLE001 单帧失败不阻塞整体
            logger.warning("第 %d 帧 OCR 失败：%s", idx, exc)
            return None
        return {"start": _frame_time(idx - 1, interval), "frame": path.name, "texts": texts}

    results = await asyncio.to_thread(
        lambda: [_process_frame(i, p) for i, p in enumerate(existing, start=1)]
    )
    frames = [r for r in results if r is not None]

    data = {"frames": frames, "text": _merge_timeline(frames)}
    Path(artifact_path).parent.mkdir(parents=True, exist_ok=True)
    Path(artifact_path).write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    logger.info("OCR 完成：%d 个有效画面帧", len(frames))
    return data


def load_ocr(artifact_path: str) -> dict | None:
    """断点续传：已有 OCR 产物则直接加载。"""
    p = Path(artifact_path)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return {"frames": data.get("frames", []), "text": data.get("text", "")}
    except ValueError:
        return None
