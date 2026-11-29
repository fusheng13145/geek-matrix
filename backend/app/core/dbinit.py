"""数据库自动初始化：建表 + FTS + 默认插件种子（服务启动与桌面版共用）。

仅在检测到库为空（todos 表不存在）时执行；与 Alembic 迁移兼容
（0001 迁移为幂等建表 + OR IGNORE 种子，自动初始化后升级无损）。
"""

import json
import logging

from sqlalchemy import inspect

from app.models import Base
from app.services.fts import FTS_DDL

logger = logging.getLogger(__name__)


def _seed_plugin_configs(conn) -> None:  # noqa: ANN001
    from app.plugins.framework.registry import _default_plugins

    for d in _default_plugins():
        conn.execute(
            __import__("sqlalchemy").text(
                "INSERT OR IGNORE INTO plugin_configs "
                "(id, plugin_id, name, plugin_type, enabled, config_json, created_at, updated_at) "
                "VALUES (:id, :pid, :name, :ptype, 1, :cfg, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {
                "id": d["plugin_id"].replace(".", "-"),
                "pid": d["plugin_id"],
                "name": d["name"],
                "ptype": d["plugin_type"],
                "cfg": json.dumps(d["config"], ensure_ascii=False),
            },
        )


def init_database_sync(conn) -> None:  # noqa: ANN001
    """在同步连接上执行完整初始化（幂等）。"""
    Base.metadata.create_all(bind=conn)
    conn.exec_driver_sql(FTS_DDL)
    _seed_plugin_configs(conn)


def database_ready(engine) -> bool:  # noqa: ANN001
    return inspect(engine).has_table("todos")
