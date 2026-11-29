"""插件抽象基类：三类外部能力的统一接口规范（沿用初版方案设计）。"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ContentItem(BaseModel):
    """内容源插件统一输出结构。"""

    source_type: str  # douyin / bilibili / local_video / podcast / ...
    source_url: str = ""
    title: str = ""
    author: str = ""
    publish_time: datetime | None = None
    duration_sec: int = 0
    content_type: str = "video"  # video / audio / text
    local_file_path: str = ""
    raw_data: dict[str, Any] = Field(default_factory=dict)


class BaseContentSourcePlugin(ABC):
    """内容源插件：统一拉取外部平台内容，输出标准化 ContentItem。"""

    @property
    @abstractmethod
    def plugin_id(self) -> str: ...

    @property
    @abstractmethod
    def plugin_name(self) -> str: ...

    @abstractmethod
    def match(self, input_str: str) -> bool:
        """判断输入（链接/口令/路径）是否可由该插件处理。"""

    @abstractmethod
    async def fetch(self, input_str: str, save_dir: str) -> ContentItem:
        """拉取内容并保存到本地，返回标准化内容对象。"""


class BaseAIPlugin(ABC):
    """AI 能力插件：封装 AI 原子能力，输出标准化结果。"""

    @property
    @abstractmethod
    def plugin_id(self) -> str: ...

    @property
    @abstractmethod
    def plugin_name(self) -> str: ...

    @abstractmethod
    async def invoke(self, input_data: dict, **kwargs) -> dict:
        """调用 AI 能力，返回标准化结果。"""


class BaseToolPlugin(ABC):
    """工具类插件：封装第三方工具服务（通知推送/日历同步等，阶段三起扩展）。"""

    @property
    @abstractmethod
    def plugin_id(self) -> str: ...

    @property
    @abstractmethod
    def plugin_name(self) -> str: ...

    @abstractmethod
    async def run(self, input_data: dict, **kwargs) -> dict:
        """执行工具能力，返回标准化结果。"""
