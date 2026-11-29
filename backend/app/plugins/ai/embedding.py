"""文本向量客户端：OpenAI 兼容 /v1/embeddings（本机 Ollama bge-m3 / 云端均可）。"""

import logging
import re

from openai import AsyncOpenAI

from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)


def _normalize_local_url(base_url: str) -> str:
    """本地地址统一为 127.0.0.1（规避 httpx 在 Windows 下的 IPv6 解析问题）。"""
    return re.sub(r"(?<=//)localhost(?=:|/|$)", "127.0.0.1", (base_url or "").strip())


class EmbeddingError(RuntimeError):
    pass


class EmbeddingClient:
    def __init__(self) -> None:
        cfg = registry.get_config("ai.embedding")
        self.base_url = _normalize_local_url(cfg.get("base_url") or "http://localhost:11434/v1")
        self.model = cfg.get("model") or "bge-m3"
        self.api_key = cfg.get("api_key") or "ollama"
        self._client = AsyncOpenAI(base_url=self.base_url, api_key=self.api_key, timeout=120)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """批量生成向量。"""
        if not texts:
            return []
        try:
            resp = await self._client.embeddings.create(model=self.model, input=texts)
            # 按 index 排序，保证与输入顺序一致
            data = sorted(resp.data, key=lambda d: d.index)
            vectors = [d.embedding for d in data]
            if len(vectors) != len(texts):
                raise EmbeddingError(f"向量数量与输入不一致：{len(vectors)} vs {len(texts)}")
            return vectors
        except EmbeddingError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingError(
                f"向量生成失败（模型 {self.model} @ {self.base_url}）：{str(exc)[:200]}"
            ) from exc

    async def check(self) -> bool:
        try:
            await self.embed(["ping"])
            return True
        except Exception:  # noqa: BLE001
            return False
