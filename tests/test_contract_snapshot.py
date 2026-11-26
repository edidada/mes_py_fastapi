"""C1 契约兼容守护：锁定既有 URL + HTTP 方法（docs/http-api.md 的运行时投影）。

设计要点（见 docs/technical-debt-design.md §C1）：
- 采用**子集断言**：清单中的每条路由必须存在，防止误删 / 改名 / 改方法；
  新增接口不报错（契约兼容允许新增）。
- 附加数量下限，防止大规模删除。
- 直接读取 ``app.routes``，不创建 TestClient、不触发 lifespan、不连数据库，
  因此零 I/O、不会引入 Windows 上的 aiosqlite 资源泄漏问题。
"""

from app.config import Settings
from app.main import create_app

# 冻结清单：(HTTP 方法, 路径)。来源为 2026-11-26 的 app.routes 实测集合。
_EXPECTED_ROUTES = frozenset(
    {
        # 基础设施
        ("GET", "/health"),
        ("GET", "/ready"),
        ("GET", "/metrics"),
        # 主数据
        ("POST", "/api/v1/master/plants"),
        ("GET", "/api/v1/master/plants"),
        ("POST", "/api/v1/master/materials"),
        ("POST", "/api/v1/master/routings"),
        ("POST", "/api/v1/master/equipment"),
        ("POST", "/api/v1/master/workers"),
        ("POST", "/api/v1/master/recipes"),
        ("GET", "/api/v1/master/recipes/{recipe}/versions/{version}"),
        # 设备 / 维修 / 安灯
        ("POST", "/api/v1/equipment/{equipmentCode}/events"),
        ("GET", "/api/v1/equipment/{equipmentCode}/state"),
        ("POST", "/api/v1/maintenance-work-orders"),
        ("POST", "/api/v1/andons"),
        ("GET", "/api/v1/andons"),
        ("POST", "/api/v1/andons/{andonId}/close"),
        # 物料
        ("POST", "/api/v1/material/reservations"),
        ("POST", "/api/v1/material/consumptions"),
        ("GET", "/api/v1/material/allocations/suggest"),
        # 追溯
        ("GET", "/api/v1/trace/units/{serialNumber}"),
        ("POST", "/api/v1/trace/impact-query"),
        # 集成
        ("POST", "/api/v1/integration/inbox"),
        ("GET", "/api/v1/integration/messages"),
        ("GET", "/api/v1/integration/outbox"),
        ("POST", "/api/v1/integration/outbox/{outbox_id}/replay"),
        # 计划 / 工单
        ("POST", "/api/v1/production-plans/import"),
        ("POST", "/api/v1/work-orders"),
        ("GET", "/api/v1/work-orders"),
        ("GET", "/api/v1/work-orders/{work_order_number}"),
        ("POST", "/api/v1/work-orders/{work_order_number}/state"),
        ("POST", "/api/v1/work-orders/{work_order_number}/dispatch"),
        ("POST", "/api/v1/work-orders/{work_order_id}/split"),
        ("POST", "/api/v1/work-orders/{work_order_id}/merge"),
        # 执行
        ("GET", "/api/v1/execution-context"),
        ("POST", "/api/v1/stations/{station_code}/sessions"),
        ("POST", "/api/v1/executions/start"),
        ("POST", "/api/v1/executions/complete"),
        ("POST", "/api/v1/executions/rework"),
        ("POST", "/api/v1/executions/scrap"),
        # 批次
        ("POST", "/api/v1/batches"),
        ("POST", "/api/v1"),
        ("GET", "/api/v1/batches"),
        ("GET", "/api/v1/batches/{batch_id}"),
        ("POST", "/api/v1/batches/{batch_id}/state"),
        ("POST", "/api/v1/batches/{batch_id}/charges"),
        ("POST", "/api/v1/batches/{batch_id}/parameters"),
        ("POST", "/api/v1/batches/{batch_id}/quality-disposition"),
        ("GET", "/api/v1/batches/{batch_id}/ebr"),
        # 质量
        ("POST", "/api/v1/quality/inspection-lots"),
        ("POST", "/api/v1/quality/inspections"),
        ("POST", "/api/v1/quality/nonconformances"),
        ("POST", "/api/v1/quality/capas"),
        ("GET", "/api/v1/quality/spc/charts"),
        # 看板
        ("GET", "/api/v1/dashboard"),
    }
)

# 路由总数下限（防止大规模删除；实测基线约 55）。
_MIN_ROUTE_COUNT = 52

_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def _runtime_routes() -> set[tuple[str, str]]:
    """从 FastAPI 应用对象直接读取路由，不触发网络请求或数据库连接。"""
    app = create_app(Settings(database_url="sqlite+aiosqlite:///:memory:"))
    found: set[tuple[str, str]] = set()
    for route in app.routes:
        path = getattr(route, "path", "")
        if not (path.startswith("/api/v1") or path in {"/health", "/ready", "/metrics"}):
            continue
        for method in getattr(route, "methods", set()):
            if method in _METHODS:
                found.add((method, path))
    return found


def test_contract_routes_preserved() -> None:
    """所有既有契约路由必须存在。"""
    actual = _runtime_routes()
    missing = sorted(_EXPECTED_ROUTES - actual)
    assert not missing, f"契约被破坏，缺失路由: {missing}"


def test_contract_route_count_floor() -> None:
    """路由总数不得低于下限，防止批量删除。"""
    actual = _runtime_routes()
    assert len(actual) >= _MIN_ROUTE_COUNT, (
        f"路由数量异常减少: {len(actual)} < {_MIN_ROUTE_COUNT}"
    )
