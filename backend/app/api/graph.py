"""知识图谱 API：笔记 ↔ 标签 关系图（前端力导向渲染）。"""

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.note import Note, NoteTag, Tag

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("")
async def knowledge_graph(db: SessionDep, ctx: UserDep, max_notes: int = Query(default=60, ge=5, le=200)):
    """返回 {nodes, edges}：笔记节点与标签节点，边为归属关系。"""
    notes = list(
        (
            await db.execute(
                select(Note)
                .where(Note.user_id == ctx.user_id)
                .order_by(Note.updated_at.desc())
                .limit(max_notes)
            )
        ).scalars()
    )
    note_ids = [n.id for n in notes]
    if not note_ids:
        return {"nodes": [], "edges": []}

    links = list(
        (
            await db.execute(
                select(NoteTag.note_id, Tag.name)
                .join(Tag, Tag.id == NoteTag.tag_id)
                .where(NoteTag.note_id.in_(note_ids))
            )
        ).all()
    )

    tag_nodes: dict[str, dict] = {}
    edges: list[dict] = []
    for note_id, tag_name in links:
        tag_nodes.setdefault(
            tag_name,
            {
                "id": f"tag:{tag_name}",
                "label": f"#{tag_name}",
                "type": "tag",
                "size": 0,
            },
        )
        tag_nodes[tag_name]["size"] += 1
        edges.append({"source": note_id, "target": f"tag:{tag_name}"})

    nodes = [
        {
            "id": n.id,
            "label": (n.title or "（未命名）")[:24],
            "type": "note",
            "status": n.status,
            "size": max(3, min(10, len(n.content) // 400 + 3)),
        }
        for n in notes
    ]
    nodes.extend(tag_nodes.values())
    return {"nodes": nodes, "edges": edges}
