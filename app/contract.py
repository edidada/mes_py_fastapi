"""响应信封、关联 ID、时间与 ID 生成工具。

C6 起，时间与 ID 原语的实现下沉到 ``app.domain``，本模块 re-export 保持
向后兼容（所有既有 ``from app.contract import ...`` 不变）。
领域层单向依赖：``contract`` → ``domain``，``domain`` 不依赖 ``contract``。
"""

from typing import Any

from app.domain import correlation_id, gen_id, gen_uuid_short, utc_date, utc_now

__all__ = [
    "utc_now",
    "utc_date",
    "correlation_id",
    "gen_id",
    "gen_uuid_short",
    "ok",
    "list_envelope",
]


def ok(data: Any, correlation_id: str) -> dict:
    """标准成功信封。"""
    return {"data": data, "meta": {"correlationId": correlation_id, "generatedAt": utc_now()}}


def list_envelope(
    items: list[Any],
    correlation_id: str,
    page: int = 1,
    page_size: int = 100,
) -> dict:
    """C++ ``listEnvelope``：内层分页信封（又被外层 respondOk 包裹，形成双层）。"""
    return {
        "data": items,
        "meta": {
            "page": page,
            "pageSize": page_size,
            "total": len(items),
            "correlationId": correlation_id,
            "generatedAt": utc_now(),
        },
    }
