"""C2 方言适配单元测试：纯字符串断言，不连接真实数据库。

覆盖 SQLite 原样返回、PostgreSQL 的视图 DDL 转换与连接配置分发。
"""

from app.dialect import adapt_view_ddl, backend_name, configure_connection, is_sqlite

_SQLITE_URL = "sqlite+aiosqlite:///./mes.db"
_PG_URL = "postgresql+asyncpg://user:pwd@localhost:5432/mes"


def test_backend_name_and_is_sqlite() -> None:
    assert backend_name(_SQLITE_URL) == "sqlite"
    assert is_sqlite(_SQLITE_URL) is True
    assert backend_name(_PG_URL) == "postgresql"
    assert is_sqlite(_PG_URL) is False
    assert backend_name("mysql+aiomysql://x") == "other"


def test_sqlite_view_ddl_unchanged() -> None:
    ddl = (
        "CREATE VIEW IF NOT EXISTS v_x AS "
        "SELECT strftime('%s','now') AS n FROM t"
    )
    assert adapt_view_ddl(ddl, _SQLITE_URL) == ddl


def test_postgres_view_ddl_adapted() -> None:
    ddl = (
        "CREATE VIEW IF NOT EXISTS v_equipment_current_state AS "
        "SELECT strftime('%s', e.last_heartbeat_at) AS age FROM asset_equipment e"
    )
    out = adapt_view_ddl(ddl, _PG_URL)
    assert "CREATE OR REPLACE VIEW v_equipment_current_state AS" in out
    assert "IF NOT EXISTS" not in out
    assert "strftime" not in out
    assert "EXTRACT(EPOCH FROM e.last_heartbeat_at::timestamp)" in out


class _FakeCursor:
    def __init__(self) -> None:
        self.executed: list[str] = []

    def execute(self, sql: str) -> None:
        self.executed.append(sql)

    def close(self) -> None:
        pass


class _FakeConn:
    def __init__(self) -> None:
        self.cursor_obj = _FakeCursor()

    def cursor(self) -> _FakeCursor:
        return self.cursor_obj


def test_configure_connection_sqlite_enables_foreign_keys() -> None:
    conn = _FakeConn()
    configure_connection(conn, _SQLITE_URL)
    assert conn.cursor_obj.executed == ["PRAGMA foreign_keys=ON"]


def test_configure_connection_postgres_is_noop() -> None:
    conn = _FakeConn()
    configure_connection(conn, _PG_URL)
    assert conn.cursor_obj.executed == []
