"""C5 UTC 日期口径测试：验证 utc_date 单一原语格式与等价性。"""

from app.contract import utc_date, utc_now


def test_utc_date_format() -> None:
    value = utc_date()
    assert len(value) == 10
    assert value[4] == "-" and value[7] == "-"
    int(value.replace("-", ""))  # 全部为数字


def test_utc_date_matches_now_slice() -> None:
    now = utc_now()
    assert utc_date(now) == now[:10]


def test_utc_date_explicit_now() -> None:
    assert utc_date("2026-11-26T10:00:00Z") == "2026-11-26"
