"""极客矩阵桌面版启动器（PyInstaller 入口）。

- 单进程：FastAPI 服务（线程）+ 解析 worker（线程）+ pywebview 原生窗口
- --smoke-test：不打开窗口，启动服务并通过健康检查后写入
  desktop-smoke-result.txt（供构建流水线自动化验证）
"""

import argparse
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_backend(port: int) -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")


def _start_worker() -> None:
    """解析 worker 内嵌为后台线程（桌面版无需独立进程）。"""
    import asyncio

    from app.worker.main import main as worker_main

    asyncio.run(worker_main())


def _wait_health(port: int, timeout_sec: float = 60) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:  # noqa: BLE001 服务未就绪继续等
            time.sleep(0.4)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="极客矩阵桌面版")
    parser.add_argument("--smoke-test", action="store_true", help="构建验证：起服务→健康检查→写结果文件退出")
    args = parser.parse_args()

    port = _find_free_port()

    if args.smoke_test:
        import os as _os

        _os.environ["GM_SMOKE"] = "1"

    # 首次启动自动初始化数据库（建表 + FTS + 默认插件）
    from sqlalchemy import create_engine, inspect

    from app.core.config import get_settings
    from app.core.dbinit import database_ready, init_database_sync

    engine = create_engine(get_settings().database_url_sync)
    if not database_ready(engine):
        with engine.connect() as conn:
            init_database_sync(conn)
            conn.commit()
        print("[init] 数据库初始化完成")
    engine.dispose()

    # 解析 worker（守护线程：随主进程退出）
    threading.Thread(target=_start_worker, name="gm-worker", daemon=True).start()
    # 后端服务
    threading.Thread(target=_start_backend, args=(port,), name="gm-backend", daemon=True).start()

    if args.smoke_test:
        # 后端生命周期完成后自行写结果并退出（GM_SMOKE=1），最多等待 120 秒
        result_file = Path(sys.executable).resolve().parent / "desktop-smoke-result.txt"
        deadline = time.time() + 120
        while time.time() < deadline:
            if result_file.exists():
                print(result_file.read_text(encoding="utf-8"))
                return 0
            time.sleep(1)
        print("BACKEND_FAILED", file=sys.stderr)
        return 1

    if not _wait_health(port):
        print("BACKEND_FAILED", file=sys.stderr)
        return 1

    import webview

    window = webview.create_window(
        "极客矩阵 · 个人知识工作台",
        f"http://127.0.0.1:{port}",
        width=1360,
        height=880,
        min_size=(1024, 700),
    )
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
