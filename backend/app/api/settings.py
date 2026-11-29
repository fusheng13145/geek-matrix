"""设置 API：插件配置查看与热更新、系统状态。"""

import json

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.media import find_ffmpeg
from app.models.plugin import PluginConfig
from app.plugins.framework.registry import registry
from app.plugins.ai.llm import LLMClient
from app.schemas.plugin import PluginConfigOut, PluginConfigUpdate, SystemStatusOut
from app.services import parse_service  # noqa: F401 保持服务导入一致

router = APIRouter(prefix="/settings", tags=["settings"])

SECRET_KEYS = {"api_key", "secret", "token"}


def _mask(plugin_id: str, config: dict) -> dict:
    masked = dict(config)
    for k in masked:
        if k.lower() in SECRET_KEYS and masked[k]:
            masked[k] = "******"
    return masked


def _cfg_out(row: PluginConfig) -> PluginConfigOut:
    try:
        config = json.loads(row.config_json or "{}")
    except ValueError:
        config = {}
    return PluginConfigOut(
        plugin_id=row.plugin_id,
        name=row.name,
        plugin_type=row.plugin_type,
        enabled=row.enabled,
        config=_mask(row.plugin_id, config),
    )


@router.get("", response_model=list[PluginConfigOut])
async def list_settings(db: SessionDep):
    rows = list((await db.execute(select(PluginConfig).order_by(PluginConfig.plugin_id))).scalars())
    return [_cfg_out(r) for r in rows]


@router.put("/{plugin_id}", response_model=PluginConfigOut)
async def update_settings(db: SessionDep, plugin_id: str, data: PluginConfigUpdate):
    row = (
        await db.execute(select(PluginConfig).where(PluginConfig.plugin_id == plugin_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "插件不存在")

    try:
        config = json.loads(row.config_json or "{}")
    except ValueError:
        config = {}
    if data.config is not None:
        for k, v in data.config.items():
            # 前端回传掩码值时保持原值不变
            if k in SECRET_KEYS and v == "******":
                continue
            config[k] = v
    if data.enabled is not None:
        row.enabled = data.enabled
    row.config_json = json.dumps(config, ensure_ascii=False)
    await db.commit()

    await registry.reload(db)
    await db.refresh(row)
    return _cfg_out(row)


@router.get("/stats", response_model=list[dict])
async def plugin_stats(db: SessionDep):
    """各插件调用统计：次数 / 成功率 / 平均耗时 / 最近错误。"""
    from sqlalchemy import select

    from app.models.plugin import PluginInvocation

    rows = list(
        (
            await db.execute(
                select(PluginInvocation).order_by(PluginInvocation.created_at.desc()).limit(1000)
            )
        ).scalars()
    )
    agg: dict[str, dict] = {}
    for r in rows:
        a = agg.setdefault(
            r.plugin_id,
            {"plugin_id": r.plugin_id, "calls": 0, "success": 0, "total_ms": 0,
             "last_error": "", "last_called_at": None},
        )
        a["calls"] += 1
        a["success"] += 1 if r.success else 0
        a["total_ms"] += r.duration_ms
        if a["last_called_at"] is None or (r.created_at and r.created_at > a["last_called_at"]):
            a["last_called_at"] = r.created_at
        if not r.success and not a["last_error"]:
            a["last_error"] = r.error
    out = []
    for a in agg.values():
        out.append(
            {
                "plugin_id": a["plugin_id"],
                "calls": a["calls"],
                "success_rate": round(a["success"] / a["calls"], 3) if a["calls"] else 0,
                "avg_ms": int(a["total_ms"] / a["calls"]) if a["calls"] else 0,
                "last_error": a["last_error"],
                "last_called_at": a["last_called_at"],
            }
        )
    out.sort(key=lambda x: x["calls"], reverse=True)
    return out


@router.get("/invocations", response_model=list[dict])
async def plugin_invocations(db: SessionDep, limit: int = 50):
    """最近的插件调用日志。"""
    from sqlalchemy import select

    from app.models.plugin import PluginInvocation

    rows = list(
        (
            await db.execute(
                select(PluginInvocation).order_by(PluginInvocation.created_at.desc()).limit(limit)
            )
        ).scalars()
    )
    return [
        {
            "plugin_id": r.plugin_id,
            "success": bool(r.success),
            "duration_ms": r.duration_ms,
            "error": r.error,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/system", response_model=SystemStatusOut)
async def system_status(db: SessionDep):
    llm_cfg = registry.get_config("ai.llm")
    client = LLMClient()
    connected = await client.check_connection()
    from app.core.config import get_settings

    s = get_settings()
    return SystemStatusOut(
        ffmpeg_available=find_ffmpeg() is not None,
        whisper_model_size=registry.get_config("ai.asr").get("model_size", s.whisper_model_size),
        llm_model=llm_cfg.get("model", s.llm_model),
        llm_base_url=llm_cfg.get("base_url", s.llm_base_url),
        llm_connected=connected,
        storage_dir=str(s.storage_dir),
    )
