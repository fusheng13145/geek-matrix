"""Bark 消息推送工具插件（iOS Bark / 兼容 Server 酱等 HTTP 推送端点）。

配置：server（如 https://api.day.app）、device_key、enabled。
解析完成 / 失败时调用 run() 推送通知；失败不影响主流程。
"""

import logging
from typing import Any

import httpx

from app.plugins.framework.base import BaseToolPlugin
from app.plugins.framework.registry import registry

logger = logging.getLogger(__name__)


class BarkPushPlugin(BaseToolPlugin):
    @property
    def plugin_id(self) -> str:
        return "tool.bark"

    @property
    def plugin_name(self) -> str:
        return "消息推送（Bark）"

    async def run(self, input_data: dict, **kwargs) -> dict[str, Any]:
        cfg = registry.get_config(self.plugin_id)
        server = (cfg.get("server") or "https://api.day.app").rstrip("/")
        device_key = (cfg.get("device_key") or "").strip()
        if not device_key:
            raise RuntimeError("未配置 Bark device_key（设置 → tool.bark）")

        title = (input_data.get("title") or "极客矩阵")[:50]
        body = (input_data.get("body") or "")[:200]

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{server}/{device_key}/{requests_quote(title)}/{requests_quote(body)}"
            )
            resp.raise_for_status()
            return {"ok": True, "status": resp.status_code}


def requests_quote(text: str) -> str:
    from urllib.parse import quote

    return quote(text, safe="")


def is_push_enabled() -> bool:
    try:
        return registry.is_enabled("tool.bark")
    except Exception:  # noqa: BLE001
        return False
