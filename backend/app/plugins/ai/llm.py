"""LLM 客户端：统一 OpenAI 兼容接口封装（本机 Ollama Qwen / 云端 API 均适用）。"""

import json
import logging
import re

from openai import AsyncOpenAI

from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


def _normalize_local_url(base_url: str) -> str:
    """本地地址统一为 127.0.0.1。

    httpx 在部分 Windows 环境下把 localhost 解析为 IPv6(::1)，
    而本机服务（Ollama 等）通常只监听 127.0.0.1，会导致连接失败。
    """
    return re.sub(r"(?<=//)localhost(?=:|/|$)", "127.0.0.1", (base_url or "").strip())


class LLMClient:
    """读取 ai.llm 插件配置的轻封装，不引入 LangChain。"""

    def __init__(self) -> None:
        cfg = registry.get_config("ai.llm")
        self.base_url: str = _normalize_local_url(cfg.get("base_url") or "http://localhost:11434/v1")
        self.model: str = cfg.get("model") or "qwen2.5:7b-instruct"
        self.api_key: str = cfg.get("api_key") or "ollama"
        self.temperature: float = float(cfg.get("temperature", 0.3))
        self._client = AsyncOpenAI(base_url=self.base_url, api_key=self.api_key, timeout=600, max_retries=1)

    async def check_connection(self) -> bool:
        try:
            await self._client.models.list()
            return True
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def extract_json(raw: str) -> dict:
        """从回复中稳健提取 JSON（容忍 markdown 代码块与前后杂文本）。"""
        raw = raw.strip()
        fence = re.search(r"```(?:json)?\s*(.+?)\s*```", raw, re.DOTALL)
        if fence:
            raw = fence.group(1)
        try:
            return json.loads(raw)
        except ValueError:
            pass
        # 退化：截取首个 { 到最后一个 } 
        start, end = raw.find("{"), raw.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except ValueError:
                pass
        raise LLMError("模型输出无法解析为 JSON")

    async def chat(self, system: str, user: str, json_mode: bool = False) -> str:
        kwargs: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = await self._client.chat.completions.create(**kwargs)
            content = resp.choices[0].message.content or ""
        except Exception as exc:  # noqa: BLE001
            if json_mode:
                # 服务端不支持 response_format 时降级为普通调用
                logger.warning("json_mode 调用失败，降级普通调用：%s", exc)
                kwargs.pop("response_format", None)
                resp = await self._client.chat.completions.create(**kwargs)
                content = resp.choices[0].message.content or ""
            else:
                raise LLMError(f"LLM 调用失败：{exc}") from exc

        if not content.strip():
            raise LLMError("LLM 返回空内容")
        return content

    async def chat_json(self, system: str, user: str) -> dict:
        return self.extract_json(await self.chat(system, user, json_mode=True))
