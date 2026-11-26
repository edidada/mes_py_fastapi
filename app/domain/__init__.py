"""领域层（C6）——可复用的纯领域原语。

演进方向（见 docs/technical-debt-design.md §C6）：
- 阶段一（本次）：时间与 ID 原语，从 ``app.contract`` 迁入，单向依赖。
- 阶段二：状态机（工单 / 批次 / 检验批）→ ``state_machines.py``。
- 阶段三：合规规则（质量门禁、配方合规）→ ``compliance.py``。
- 阶段四：router 逐条改为调用领域服务。

约束：本包不依赖 ``app.contract`` 或其它上层模块（单向依赖，避免循环导入）。
"""

from app.domain.ids import correlation_id, gen_id, gen_uuid_short
from app.domain.time import utc_date, utc_now

__all__ = [
    "utc_now",
    "utc_date",
    "correlation_id",
    "gen_id",
    "gen_uuid_short",
]
