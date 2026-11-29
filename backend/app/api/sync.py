"""同步 API：WebDAV 备份（笔记 Markdown zip + 日程 ics 推送到网盘）。"""

import io
import zipfile
from datetime import datetime

import httpx
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import SessionDep, UserDep
from app.models.note import Note
from app.plugins.framework.registry import registry

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post("/backup")
async def webdav_backup(db: SessionDep, ctx: UserDep):
    """把全部笔记（Obsidian Markdown zip）与日程 ics 推送到 WebDAV 网盘。"""
    cfg = registry.get_config("tool.webdav")
    url = (cfg.get("url") or "").strip().rstrip("/")
    username = (cfg.get("username") or "").strip()
    password = (cfg.get("password") or "").strip()
    remote_dir = (cfg.get("remote_dir") or "geek-matrix").strip("/")
    if not url:
        raise HTTPException(400, "未配置 WebDAV 地址（设置 → tool.webdav）")

    notes = list(
        (
            await db.execute(select(Note).where(Note.user_id == ctx.user_id).order_by(Note.created_at))
        ).scalars()
    )
    if not notes:
        raise HTTPException(404, "知识库为空，没有可备份的笔记")

    # 组装 zip（复用 Obsidian 导出格式）
    from app.api.notes import _obsidian_markdown, _safe_filename

    buffer = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for note in notes:
            name = _safe_filename(note.title)
            base, i = name, 2
            while f"{name}.md" in used:
                name = f"{base} ({i})"
                i += 1
            used.add(f"{name}.md")
            zf.writestr(f"{name}.md", _obsidian_markdown(note))
        # 日程 ics
        from app.api.events import export_ics

        ics_resp = await export_ics(db, ctx)
        ics_body = ics_resp.body.decode("utf-8")
        zf.writestr("geek-matrix.ics", ics_body)
    buffer.seek(0)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    auth = (username, password) if username else None
    results = {"uploaded": [], "errors": []}
    async with httpx.AsyncClient(timeout=60, auth=auth, follow_redirects=False) as client:
        # 确保远端目录存在（MKCOL，已存在则忽略 405）
        try:
            r = await client.request("MKCOL", f"{url}/{remote_dir}")
            if r.status_code not in (201, 405):
                results["errors"].append(f"MKCOL {remote_dir}: HTTP {r.status_code}")
        except httpx.HTTPError as exc:
            results["errors"].append(f"连接 WebDAV 失败：{str(exc)[:150]}")
            raise HTTPException(502, f"连接 WebDAV 失败：{str(exc)[:150]}") from exc

        for filename, payload in (
            (f"notes-backup-{stamp}.zip", buffer.getvalue()),
            ("geek-matrix-latest.zip", buffer.getvalue()),
            ("geek-matrix.ics", ics_body.encode("utf-8")),
        ):
            try:
                r = await client.put(f"{url}/{remote_dir}/{filename}", content=payload)
                if r.status_code in (200, 201, 204):
                    results["uploaded"].append(filename)
                else:
                    results["errors"].append(f"PUT {filename}: HTTP {r.status_code}")
            except httpx.HTTPError as exc:
                results["errors"].append(f"PUT {filename}: {str(exc)[:150]}")

    if not results["uploaded"]:
        raise HTTPException(502, f"备份失败：{'；'.join(results['errors'])}")
    return {"uploaded": results["uploaded"], "errors": results["errors"], "notes": len(notes)}
