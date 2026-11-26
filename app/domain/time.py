"""时间原语（领域层）——UTC 时间与日期口径的单一来源（C5/C6）。"""

from datetime import datetime, timezone


def utc_now() -> str:
    """UTC RFC 3339，精度到秒。"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_date(now: str | None = None) -> str:
    """返回 UTC 日期 ``YYYY-MM-DD``，作为报表汇总分桶的单一口径。

    ``now`` 为可选的 RFC 3339 时间戳；省略时取当前 UTC 时间。
    """
    return (now or utc_now())[:10]
