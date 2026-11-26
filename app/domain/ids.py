"""ID 与关联 ID 生成原语（领域层，C6）。"""

import random
import string
import uuid
from datetime import datetime, timezone

_CORR_SEQ = 0


def correlation_id(existing: str | None = None) -> str:
    """返回传入的关联 ID；省略或为空时生成 ``corr-...``。"""
    global _CORR_SEQ
    if existing and isinstance(existing, str) and existing.strip():
        return existing
    _CORR_SEQ += 1
    return f"corr-{_CORR_SEQ}"


def gen_id(prefix: str) -> str:
    """生成 ``PREFIX-<时间戳>-<随机后缀>`` 形式的业务 ID。"""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    rand = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"{prefix}-{ts}-{rand}"


def gen_uuid_short() -> str:
    return str(uuid.uuid4())
