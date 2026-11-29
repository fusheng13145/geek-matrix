"""插件调用追踪：包装插件调用，记录成功率 / 耗时 / 错误到 plugin_invocations。"""

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from app.models.plugin import PluginInvocation

logger = logging.getLogger(__name__)


async def _write_invocation(plugin_id: str, success: bool, duration_ms: int, error: str) -> None:
    from app.core.db import session_scope

    try:
        async with session_scope() as session:
            session.add(
                PluginInvocation(
                    plugin_id=plugin_id,
                    success=1 if success else 0,
                    duration_ms=duration_ms,
                    error=error,
                )
            )
            await session.commit()
    except Exception:  # noqa: BLE001 日志失败不影响主流程
        logger.exception("插件调用日志写入失败：%s", plugin_id)


async def track_plugin_call(plugin_id: str, run: Callable[[], Awaitable[Any]]) -> Any:
    """执行插件调用并记录日志。用法：result = await track_plugin_call(pid, lambda: plugin.fetch(...))"""
    start = time.perf_counter()
    try:
        result = await run()
        await _write_invocation(plugin_id, True, int((time.perf_counter() - start) * 1000), "")
        return result
    except Exception as exc:
        await _write_invocation(plugin_id, False, int((time.perf_counter() - start) * 1000), str(exc)[:500])
        raise
