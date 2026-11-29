"""闪卡生成 AI 插件：笔记内容 → 正面（问题）/ 背面（答案）闪卡组。"""

import logging
from typing import Any

from pydantic import BaseModel, ValidationError

from app.plugins.ai.llm import LLMClient, LLMError
from app.plugins.framework.base import BaseAIPlugin

logger = logging.getLogger(__name__)


class Card(BaseModel):
    front: str
    back: str


class CardSet(BaseModel):
    cards: list[Card] = []


SYSTEM_PROMPT = """你是记忆卡片专家。根据给定的笔记内容生成 5-10 张复习闪卡。
要求：
1. 正面（front）是一个具体的问题或待回忆的概念，背面（back）是简洁准确的答案（1-3 句）。
2. 覆盖笔记的核心知识点，避免琐碎细节；问题要能独立理解，不依赖上下文。
3. 输出合法 JSON：{"cards": [{"front": "...", "back": "..."}]}，不要输出 JSON 以外内容。
4. 使用简体中文。"""


class FlashcardPlugin(BaseAIPlugin):
    @property
    def plugin_id(self) -> str:
        return "ai.flashcards"

    @property
    def plugin_name(self) -> str:
        return "闪卡生成"

    async def invoke(self, input_data: dict, **kwargs) -> dict[str, Any]:
        title = input_data.get("title", "")
        content = input_data.get("content", "")
        if not content.strip():
            raise LLMError("笔记内容为空，无法生成闪卡")

        user = f"笔记标题：{title}\n\n笔记内容：\n{content[:12000]}"
        client = LLMClient()
        last_err: Exception | None = None
        for attempt in range(2):
            raw = await client.chat(SYSTEM_PROMPT, user, json_mode=True)
            try:
                data = LLMClient.extract_json(raw)
                card_set = CardSet.model_validate(data)
                if not card_set.cards:
                    raise LLMError("闪卡为空")
                return card_set.model_dump()
            except (LLMError, ValidationError) as exc:
                last_err = exc
                logger.warning("闪卡输出校验失败（第 %d 次）：%s", attempt + 1, exc)
        raise LLMError(f"闪卡生成失败：{last_err}")
