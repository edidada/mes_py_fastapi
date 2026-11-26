"""数据库方言适配层（C2）。

目标：让 SQLAlchemy 引擎与建表 DDL 同时兼容 SQLite（开发/测试默认）与
PostgreSQL（生产可选），而不改变 SQLite 下的既有行为。

设计约束（见 docs/technical-debt-design.md §C2）：
- 纯标准库 + SQLAlchemy，不引入新依赖（CI 用 poetry.lock 安装）。
- 不引入 aiosqlite 以外的驱动到默认依赖；PG 驱动由部署镜像自行安装。
- SQLite 分支输出与原实现逐字相同，保证既有 310 测试零变化。
"""

from __future__ import annotations

import re

_SQLITE_PREFIXES = ("sqlite",)
_PG_PREFIXES = ("postgresql", "postgres")


def backend_name(database_url: str) -> str:
    """返回规范化方言名：``sqlite`` / ``postgresql`` / ``other``。"""
    url = (database_url or "").lower()
    if url.startswith(_SQLITE_PREFIXES):
        return "sqlite"
    if url.startswith(_PG_PREFIXES):
        return "postgresql"
    return "other"


def is_sqlite(database_url: str) -> bool:
    return backend_name(database_url) == "sqlite"


def configure_connection(dbapi_connection, database_url: str) -> None:
    """在连接建立时执行方言专属设置。

    SQLite 下开启外键约束（与原 ``create_db_engine`` 内联实现一致）；
    其它方言（PG）不执行任何 PRAGMA。
    """
    if not is_sqlite(database_url):
        return
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


_CREATE_VIEW_RE = re.compile(
    r"^CREATE VIEW IF NOT EXISTS\s+(\w+)\s+AS\s+",
    flags=re.IGNORECASE,
)
_STRFTIME_RE = re.compile(
    r"strftime\(\s*'%s'\s*,\s*([^)]+?)\s*\)",
    flags=re.IGNORECASE,
)


def adapt_view_ddl(ddl: str, database_url: str) -> str:
    """把 SQLite 风格的视图 DDL 转换为目标方言。

    - SQLite：原样返回，保证零行为变化。
    - PostgreSQL：``CREATE VIEW IF NOT EXISTS`` → ``CREATE OR REPLACE VIEW``；
      ``strftime('%s', col)`` → ``EXTRACT(EPOCH FROM col::timestamp)``。
    - 其它方言：原样返回（不在本次支持范围）。
    """
    if backend_name(database_url) != "postgresql":
        return ddl

    result = _CREATE_VIEW_RE.sub(r"CREATE OR REPLACE VIEW \1 AS ", ddl)
    result = _STRFTIME_RE.sub(r"EXTRACT(EPOCH FROM \1::timestamp)", result)
    return result
