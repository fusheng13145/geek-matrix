"""翻译 AI 插件：保留 Markdown 结构的全文翻译。"""

import logging
from typing import Any

from app.plugins.ai.llm import LLMClient, LLMError
from app.plugins.framework.base import BaseAIPlugin

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是专业翻译。把用户提供的 Markdown 笔记完整翻译为目标语言：
1. 保持 Markdown 结构（标题层级、列表、代码块、链接、引用）不变。
2. 代码块内容不翻译；专有名词首次出现可保留原文括注。
3. 直接输出翻译后的 Markdown，不要添加任何解释。"""


class TranslatePlugin(BaseAIPlugin):
    @property
    def plugin_id(self) -> str:
        return "ai.translate"

    @property
    def plugin_name(self) -> str:
        return "笔记翻译"

    async def invoke(self, input_data: dict, **kwargs) -> dict[str, Any]:
        text = (input_data.get("text") or "").strip()
        target_lang = input_data.get("target_lang") or "英文"
        if not text:
            raise LLMError("翻译内容为空")

        client = LLMClient()
        translation = await client.chat(
            SYSTEM_PROMPT,
            f"目标语言：{target_lang}\n\n以下是需要翻译的 Markdown 笔记：\n\n{text[:12000]}",
        )
        return {"translation": translation}
