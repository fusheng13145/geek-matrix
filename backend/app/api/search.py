"""智能检索 API：向量语义检索、RAG 知识问答、全库重索引、全局搜索（命令面板）。"""

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.event import Event
from app.models.note import Note
from app.models.project import Project
from app.models.todo import Todo
from app.plugins.ai.llm import LLMClient
from app.services import embedding as embedding_service
from app.services import note_service


def _parse_tech(raw: str) -> list:
    import json

    try:
        return list(json.loads(raw or "[]"))
    except ValueError:
        return []

router = APIRouter(prefix="/search", tags=["search"])

RAG_SYSTEM_PROMPT = """你是「极客矩阵」的个人知识助手。基于提供的笔记片段回答用户问题：
1. 只依据片段内容回答；片段不足以回答时明确说明「知识库中没有相关内容」，不要编造。
2. 回答简洁（不超过 300 字），关键结论处用 [笔记标题] 标注来源。
3. 使用简体中文回答（除非用户用其他语言提问）。"""


class AskReq(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=6, ge=1, le=20)


class AskResp(BaseModel):
    answer: str
    sources: list[dict]


@router.get("/semantic")
async def semantic_search(db: SessionDep, q: str, k: int = Query(default=8, ge=1, le=30)):
    """向量语义检索：按含义（而非关键词）查找相关笔记片段。"""
    return await embedding_service.semantic_search(db, q, k=k)


@router.get("/global")
async def global_search(db: SessionDep, ctx: UserDep, q: str = Query(min_length=1, max_length=100)):
    """全局搜索（Ctrl+K 命令面板）：一次请求聚合 笔记/待办/日程 命中。"""
    like = f"%{q}%"

    notes = list(
        (
            await db.execute(
                select(Note)
                .where(
                    Note.user_id == ctx.user_id,
                    Note.deleted_at.is_(None),
                    (Note.title.ilike(like)) | (Note.content.ilike(like)),
                )
                .order_by(Note.updated_at.desc())
                .limit(5)
            )
        ).scalars()
    )
    todos = list(
        (
            await db.execute(
                select(Todo)
                .where(Todo.user_id == ctx.user_id, Todo.deleted_at.is_(None), Todo.title.ilike(like))
                .order_by(Todo.created_at.desc())
                .limit(5)
            )
        ).scalars()
    )
    events = list(
        (
            await db.execute(
                select(Event)
                .where(Event.user_id == ctx.user_id, Event.deleted_at.is_(None), Event.title.ilike(like))
                .order_by(Event.start_at.desc())
                .limit(5)
            )
        ).scalars()
    )
    projects = list(
        (
            await db.execute(
                select(Project)
                .where(
                    Project.user_id == ctx.user_id,
                    Project.deleted_at.is_(None),
                    (Project.name.ilike(like)) | (Project.description.ilike(like)),
                )
                .order_by(Project.updated_at.desc())
                .limit(5)
            )
        ).scalars()
    )
    return {
        "projects": [
            {"id": pj.id, "name": pj.name, "status": pj.status, "tech_stack": _parse_tech(pj.tech_stack)}
            for pj in projects
        ],
        "notes": [
            {"id": n.id, "title": n.title, "status": n.status, "tags": [t.name for t in n.tags]}
            for n in notes
        ],
        "todos": [{"id": t.id, "title": t.title, "status": t.status, "priority": t.priority} for t in todos],
        "events": [
            {"id": e.id, "title": e.title, "start_at": e.start_at.isoformat(), "all_day": e.all_day}
            for e in events
        ],
    }


@router.post("/ask", response_model=AskResp)
async def ask_knowledge_base(db: SessionDep, data: AskReq):
    """跨笔记 RAG 问答：检索相关片段 → 本地大模型组织答案（附来源）。"""
    hits = await embedding_service.semantic_search(db, data.question, k=data.top_k)
    if not hits:
        return AskResp(
            answer="知识库还没有可检索的笔记向量（可能尚未生成索引），请先在知识库中沉淀几篇笔记。",
            sources=[],
        )

    context = "\n\n".join(
        f"【片段{i + 1}｜来源：{h['title']}】\n{h['chunk']}" for i, h in enumerate(hits)
    )
    client = LLMClient()
    answer = await client.chat(
        RAG_SYSTEM_PROMPT,
        f"以下是知识库中检索到的笔记片段：\n\n{context}\n\n用户问题：{data.question}",
    )
    sources = [{"note_id": h["note_id"], "title": h["title"], "score": h["score"]} for h in hits]
    return AskResp(answer=answer, sources=sources)


@router.post("/reindex")
async def reindex_all(db: SessionDep, ctx: UserDep):
    """为全库笔记重建向量索引（首次启用或切换嵌入模型后使用）。"""
    notes = (await note_service.list_notes(db, limit=500, user_id=ctx.user_id)) or []
    ok, fail = 0, 0
    for note in notes:
        result = await embedding_service.index_note(db, note.id, note.title, note.content)
        if result >= 0:
            ok += 1
        else:
            fail += 1
    await db.commit()
    return {"indexed": ok, "failed": fail, "total": len(notes)}
