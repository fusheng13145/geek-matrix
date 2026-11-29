"""语音转写：faster-whisper 模型按配置懒加载缓存，输出带时间戳与置信度的分段。"""

import asyncio
import json
import logging
from pathlib import Path

from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)

_MODEL_CACHE: dict[str, object] = {}


class ASRError(RuntimeError):
    pass


def _get_model():  # noqa: ANN202
    cfg = registry.get_config("ai.asr")
    size = cfg.get("model_size", "small")
    device = cfg.get("device", "cpu")
    compute = cfg.get("compute_type", "int8")
    key = f"{size}:{device}:{compute}"
    if key not in _MODEL_CACHE:
        # 镜像端点需在 faster_whisper 首次导入前生效
        from app.core.config import get_settings

        hf = get_settings().hf_endpoint
        if hf:
            import os

            os.environ.setdefault("HF_ENDPOINT", hf)

        from faster_whisper import WhisperModel

        logger.info("加载 Whisper 模型：%s（device=%s, compute=%s）", size, device, compute)
        _MODEL_CACHE[key] = WhisperModel(size, device=device, compute_type=compute)
    return _MODEL_CACHE[key]


def _run_transcribe(audio_path: str) -> tuple[list[dict], dict]:
    model = _get_model()
    raw_segments, info = model.transcribe(audio_path, vad_filter=True)
    segments: list[dict] = []
    for seg in raw_segments:
        # avg_logprob ∈ [-∞, 0]，映射为 0~1 置信度；低于阈值标记待纠错
        confidence = round(max(0.0, min(1.0, 1.0 + seg.avg_logprob)), 3)
        segments.append(
            {
                "start": round(float(seg.start), 2),
                "end": round(float(seg.end), 2),
                "text": seg.text.strip(),
                "confidence": confidence,
                "needs_review": confidence < 0.6,
            }
        )
    return segments, {"language": info.language, "duration": float(info.duration)}


async def transcribe(audio_path: str) -> tuple[list[dict], dict]:
    """转写（模型加载与推理均在独立线程执行，不阻塞事件循环）。"""
    try:
        return await asyncio.to_thread(_run_transcribe, audio_path)
    except ASRError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ASRError(f"语音转写失败：{exc}") from exc


async def save_transcript(segments: list[dict], info: dict, out_path: str) -> None:
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(
        json.dumps({"segments": segments, "info": info}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )


def load_transcript(path: str) -> tuple[list[dict], dict] | None:
    """断点续传：已有转写产物则直接加载。"""
    p = Path(path)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data.get("segments", []), data.get("info", {})
    except ValueError:
        return None
