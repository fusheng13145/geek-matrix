from pydantic import BaseModel


class PluginConfigOut(BaseModel):
    plugin_id: str
    name: str
    plugin_type: str
    enabled: bool
    config: dict

    model_config = {"from_attributes": True}


class PluginConfigUpdate(BaseModel):
    enabled: bool | None = None
    config: dict | None = None


class SystemStatusOut(BaseModel):
    ffmpeg_available: bool
    whisper_model_size: str
    llm_model: str
    llm_base_url: str
    llm_connected: bool
    storage_dir: str
