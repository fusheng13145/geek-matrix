"""全局配置：.env 环境变量 + 默认值，相对路径一律锚定到 backend 目录。

PyInstaller 桌面版：可写数据（数据库/存储/日志/.env）锚定到 exe 所在目录，
打包内置资源（前端 dist 等）锚定到解包目录 _MEIPASS。
"""

import sys
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

FROZEN = getattr(sys, "frozen", False)
# exe / 仓库 backend 目录（可写数据根）
BASE_DIR = (
    Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent.parent
)
# 打包资源根（只读内置资源）
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))


def _resolve(value: str | Path) -> Path:
    """相对路径锚定 backend 目录，绝对路径原样使用。"""
    p = Path(value)
    return p if p.is_absolute() else (BASE_DIR / p).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- 基础 ----
    db_path: str = "./data/geek_matrix.db"
    data_dir: str = "./data/storage"
    log_dir: str = "./logs"
    log_level: str = "INFO"

    # ---- 大模型（OpenAI 兼容接口） ----
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen2.5:7b-instruct"
    llm_api_key: str = ""
    llm_temperature: float = 0.3
    llm_num_ctx: int = 16384

    # ---- 语音转写 ----
    whisper_model_size: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    # HuggingFace 镜像端点（国内网络下载 whisper 模型用，如 https://hf-mirror.com）
    hf_endpoint: str = ""

    # ---- 上传与网络 ----
    max_upload_mb: int = 500
    # FFmpeg 可执行文件路径；留空自动探测 PATH 与常见安装位置
    ffmpeg_path: str = ""
    # 前端构建产物目录（桌面版由打包资源提供；留空自动探测）
    frontend_dist: str = ""
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ---- 文件生命周期（天） ----
    retain_video_days: int = 7
    retain_middle_days: int = 3

    # ---- 多用户与认证（默认关闭：本机单用户免登录） ----
    auth_enabled: bool = False
    jwt_secret: str = "geek-matrix-local-secret-change-me-in-multiuser"

    @property
    def resolved_frontend_dist(self) -> Path:
        if self.frontend_dist:
            return _resolve(self.frontend_dist)
        bundled = BUNDLE_DIR / "frontend_dist"
        if bundled.exists():
            return bundled
        repo_dist = BASE_DIR.parent / "frontend" / "dist"
        return repo_dist if repo_dist.exists() else bundled

    @property
    def database_path(self) -> Path:
        path = _resolve(self.db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def storage_dir(self) -> Path:
        return _resolve(self.data_dir)

    @property
    def logs_path(self) -> Path:
        return _resolve(self.log_dir)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def database_url(self) -> str:
        return f"sqlite+aiosqlite:///{self.database_path.as_posix()}"

    @property
    def database_url_sync(self) -> str:
        return f"sqlite:///{self.database_path.as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()


# 预留多用户：MVP 阶段所有数据归属默认用户
DEFAULT_USER_ID = "00000000-0000-0000-0000-000000000001"
