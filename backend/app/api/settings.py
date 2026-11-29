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
