"""通用响应结构。"""

from pydantic import BaseModel


class OkResp(BaseModel):
    ok: bool = True
    message: str = ""


class IdResp(BaseModel):
    id: str
