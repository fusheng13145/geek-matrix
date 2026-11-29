"""SQLite FTS5 全文索引：jieba 预分词 + unicode61 分词器（中文检索关键在预分词）。"""

import re

import jieba
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

FTS_DDL = """
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    note_id UNINDEXED,
    title,
    tags,
    content,
    tokenize='unicode61'
);
"""

jieba.setLogLevel(60)  # 静默 jieba 初始化日志


def create_fts_table(session: AsyncSession) -> None:
    """幂等创建 FTS 表（初始迁移与测试环境共用）。"""
    session.add(text(FTS_DDL))


def _clean(text: str) -> str:
    """轻度清理 Markdown 语法，减少索引噪音。"""
    text = re.sub(r"[#>*`\[\]!\-]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def tokenize(text: str) -> str:
    """jieba 搜索粒度分词，空格连接（FTS5 unicode61 按空格切 token）。"""
    cleaned = _clean(text)
    return " ".join(t for t in jieba.cut_for_search(cleaned) if t.strip())


def build_match_query(query: str) -> str | None:
    """用户查询 → FTS5 MATCH 表达式（多 token OR，bm25 自然按相关度排序）。"""
    tokens = [t for t in jieba.cut_for_search(_clean(query)) if t.strip()]
    if not tokens:
        return None
    escaped = [f'"{t.replace(chr(34), " ")}"' for t in tokens]
    return " OR ".join(escaped)


async def index_note(session: AsyncSession, note_id: str, title: str, tag_names: list[str], content: str) -> None:
    """全量重建单条笔记的索引行（删除旧行后插入）。"""
    await session.execute(text("DELETE FROM notes_fts WHERE note_id = :id"), {"id": note_id})
    await session.execute(
        text("INSERT INTO notes_fts (note_id, title, tags, content) VALUES (:nid, :t, :tg, :c)"),
        {
            "nid": note_id,
            "t": tokenize(title),
            "tg": tokenize(" ".join(tag_names)),
            "c": tokenize(content),
        },
    )


async def deindex_note(session: AsyncSession, note_id: str) -> None:
    await session.execute(text("DELETE FROM notes_fts WHERE note_id = :id"), {"id": note_id})


async def search_note_ids(session: AsyncSession, query: str, limit: int = 50) -> list[tuple[str, str]]:
    """全文检索，返回 [(note_id, snippet)]，按 bm25 相关度排序。"""
    match_expr = build_match_query(query)
    if not match_expr:
        return []
    sql = text(
        "SELECT note_id, snippet(notes_fts, -1, '<mark>', '</mark>', '…', 24) AS snip "
        "FROM notes_fts WHERE notes_fts MATCH :q "
        "ORDER BY bm25(notes_fts) LIMIT :limit"
    )
    rows = (await session.execute(sql, {"q": match_expr, "limit": limit})).all()
    return [(r.note_id, r.snip) for r in rows]
