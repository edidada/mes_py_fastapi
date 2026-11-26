# 6 条关键技术债务 · 设计方案

| 项 | 内容 |
|---|---|
| 版本 | v1.0（2026-11-26） |
| 来源 | `docs/evolution-roadmap.md` §2.3 关键技术债务表 C1–C6 |
| 执行方式 | 先出设计 → 逐条功能独立 `git commit` → **本地不编译、不跑测试** → 推送由 GitHub Actions 编译+测试验证 |
| 硬约束 | ① 不改既有 URL / 字段 / 错误码（`docs/http-api.md` 契约）；② 不引入新第三方依赖（CI 用 `poetry install` + `poetry.lock`，改依赖需锁文件同步）；③ 每条债务一个独立提交，便于 CI 定位 |

---

## 总览：债务、方案与提交映射

| 编号 | 债务 | 设计要点 | 风险 | 提交 |
|---|---|---|---|---|
| C1 | 契约以 C++ 为准，不可破坏 | 建立**契约快照测试**：枚举全部 v1 路径+方法，锁定为基线，任何增删改都会被 CI 拦截 | 低 | `test(c1): ...` |
| C2 | aiosqlite 单文件单写者 | 抽象 `DialectAdapter`：SQLite 保留原行为，PG 方言走 `CREATE VIEW OR REPLACE` + 无 PRAGMA；默认仍 SQLite | 中 | `refactor(c2): ...` |
| C3 | 角色来自明文 Header | 新增可选 JWT 认证层（`auth_mode=jwt`），header 模式为默认完全兼容；角色/操作人优先取 JWT claims | 中 | `feat(c3): ...` |
| C4 | `reseed_on_start=True` | **澄清**：现为幂等播种（仅缺 PLANT-A 时插入），非重置；补显式 `seed_db()` API + 测试隔离用 `reseed=False` | 低 | `refactor(c4): ...` |
| C5 | 报表汇总 UTC 当天口径 | 抽出 `utc_date()`/`utc_day()` 单一原语，替换 8 处 `now[:10]`；增加时区配置（默认 UTC，兼容契约） | 低 | `refactor(c5): ...` |
| C6 | 逻辑分散在 45 个 router | 新建 `app/domain/` 骨架，先沉淀可复用原语（时间、状态机），router 保持转发；给出渐进下沉路径 | 低 | `refactor(c6): ...` |

> **关于本地不编译**：Python 无编译步骤，此处理解为「本地不执行 pytest、不做语法/类型检查」，把验证完全交给 CI。因此每条债务的实现必须**保守**：默认行为不变、只增不改、纯标准库。CI 一旦失败，按失败提交逐个修复。

---

## C1 · 契约兼容守护

### 现状（精确）
- `app/main.py` 注册了 45 个 `include_router`，v1 路径集合构成对外契约；`docs/http-api.md` 是权威文档。
- 目前无任何机制阻止误删/改路径：修改 router 前缀或删除路由，CI 仍能全绿（只要测试不覆盖该路径）。

### 目标
建立**契约快照测试**，把所有 URL+HTTP 方法枚举锁定为基线。任何路径增删改都会导致 CI 失败，从而强制走「改契约 → 同步改测试 → 显式提交」流程。

### 设计
1. 新增 `tests/test_contract_snapshot.py`：
   - 用 `TestClient(create_app(Settings(database_url=<tmp sqlite>)))` 获取 `app.routes`；
   - 过滤出 `path.startswith("/api/v1")` 及 `/health`、`/ready`、`/metrics`，构造 `{(method, path)}` 集合；
   - 与文件中的 `_EXPECTED_ROUTES` 冻结集合做 **相等** 断言（不是包含，防止新增未登记接口）。
2. `_EXPECTED_ROUTES` 从当前 `app.routes` 实测生成后固化到文件（设计阶段由 CI 首跑校验；生成本地不跑）。
3. 测试还断言：每个路径返回信封含 `data` / `meta`（抽样健康检查即可，避免大量请求拖慢 CI）。

### 兼容策略
- 纯新增测试文件，不改任何生产代码、不改既有测试。

### 验收标准
- CI `310 passed` 变为 `311 passed`（新增 1 个测试）。

### 风险与兜底
- 若冻结集合与实际不符导致 CI 失败 → 以 CI 日志打印的实际路由集合为准更新 `_EXPECTED_ROUTES`，单独修复提交。

---

## C2 · 数据库方言抽象（PostgreSQL 就绪）

### 现状（精确）
- `app/database.py:create_db_engine` 对**所有** URL 无条件执行 `PRAGMA foreign_keys=ON`（SQLite 专有，PG 会报错）。
- `app/database.py:_VIEWS` 用 `CREATE VIEW IF NOT EXISTS` 与 `strftime('%s','now')`（SQLite 语法），PG 不兼容。
- `app/config.py` 默认 `sqlite+aiosqlite:///./mes.db`。

### 目标
抽象方言层：SQLite 行为完全不变；PG 方言可执行（连接不报错、视图可用）。默认仍 SQLite，CI 不受影响。

### 设计
1. 新增 `app/dialect.py`：
   - `is_sqlite(database_url) -> bool`：URL 以 `sqlite` 开头。
   - `view_ddl(ddl: str, dialect_is_sqlite: bool) -> str`：对 PG 把 `CREATE VIEW IF NOT EXISTS name AS` → `CREATE OR REPLACE VIEW name AS`，并把 `strftime('%s', <col>)` → `EXTRACT(EPOCH FROM <col>::timestamp)`。
   - `configure_connection(dbapi_connection, dialect_is_sqlite)`：仅 SQLite 执行 PRAGMA。
2. `app/database.py`：
   - `create_db_engine` 调用 `configure_connection`（删除内联 PRAGMA 监听）。
   - `init_db` 建视图时用 `view_ddl(ddl, is_sqlite(url))` —— 需要 `init_db` 拿到 URL；用 `engine.url.get_backend_name()` 判断，不改函数签名。
3. 依赖：SQLAlchemy 已含 PG 方言；`asyncpg` 驱动**不加入**默认依赖（避免改 lock），PG 部署时在部署镜像单独安装。文档注明。

### 兼容策略
- SQLite 分支输出 DDL 与原字符串**逐字相同**，行为零变化。
- 不改任何测试、不改配置默认值。

### 验收标准
- CI 全绿；新增 `tests/test_dialect.py` 用纯字符串断言 SQLite/PG 两种 DDL 转换结果（不连真实 PG）。

### 风险与兜底
- PG 视图转换只覆盖现有 10 个视图用到的语法；复杂视图留待 P0 实机验证。
- 若字符串替换对某视图失效，CI 的 DDL 断言会暴露，单独修。

---

## C3 · 认证与授权（JWT 可选层）

### 现状（精确）
- `app/auth.py`：`get_actor` / `get_role` 从 `X-Actor-Id` / `X-Actor-Role` Header 明文读取，默认 `system` / `MES_OPERATOR`；`require_role` 做角色集合校验。
- 约 20 个 router 调用 `require_role` / `get_actor`。

### 目标
增加**可选** JWT 认证：生产可用签名令牌，开发/测试保持 Header 兼容。默认 `auth_mode=header`，现有 310 测试零改动。

### 设计
1. `app/config.py` 增加字段（均有默认值，向后兼容）：
   - `auth_mode: str = "header"`（`header` | `jwt`）
   - `jwt_secret: str = ""`（`jwt` 模式必填，缺失时启动 fail-fast）
   - `jwt_issuer: str = ""`、`jwt_audience: str = ""`（可选校验）
2. 新增 `app/security.py`（**仅标准库** `hmac` / `hashlib` / `base64` / `json`）：
   - `decode_jwt(token, secret, issuer="", audience="") -> dict`：校验 HS256 签名、exp/nbf、iss/aud，失败抛 `MESError(401, ...)`。
   - 手动实现 JWT 三段解析与 `hmac.compare_digest` 常量时间比较。
3. `app/auth.py`：
   - `get_actor` / `get_role` 增加可选 `request.state.jwt_claims`：若 `auth_mode=jwt` 且 claims 存在，优先取 `sub` / `role`（或 `roles` 首项），否则回落 Header。
   - `require_role` 不变。
4. `app/main.py`：新增中间件（仅 `auth_mode=jwt` 生效）从 `Authorization: Bearer <token>` 解析 claims 写入 `request.state.jwt_claims`；`header` 模式中间件直接放行（零开销、零行为变化）。

### 兼容策略
- 默认 `header` 模式：新代码路径不执行，所有既有行为与测试不变。
- 不引入 PyJWT（避免改 lock），用标准库实现，覆盖 HS256 足够生产使用。

### 验收标准
- CI 全绿；新增 `tests/test_security.py`：
  - 自造 HS256 token 验证正常解析；
  - 篡改签名/过期 token 抛 401；
  - `header` 模式下 actor/role 仍来自 Header（回归）。

### 风险与兜底
- 手写 JWT 需仔细处理 base64url 填充与时间戳；用测试覆盖。
- 不实现 RS256（如需非对称，后续在 P0 单独引入依赖）。

---

## C4 · 种子初始化语义澄清与显式 API

### 现状（精确·修正）
- `app/database.py:init_db` 中 `reseed_on_start=True` 时，先 `SELECT 1 FROM master_plants WHERE plant_code='PLANT-A'`，**仅当不存在才插入**。
- 即当前实现是**幂等播种**，不是「每次启动重置」。规划文档中的描述偏严重，本设计如实修正。
- 真正债务：`init_db` 把「建表 + 建视图 + 播种」三件事耦合，无法单独播种或关闭播种用于生产。

### 目标
解耦播种为显式 API，保持默认行为不变，提供生产关闭路径。

### 设计
1. 新增 `async def seed_db(conn, plant_code="PLANT-A", ...)`：封装现有幂等播种逻辑。
2. `init_db` 继续调用 `seed_db`（当 `reseed_on_start=True`），行为不变。
3. `app/config.py` 保持 `reseed_on_start: bool = True`（测试依赖种子，改成 False 会破坏大量测试，**不改默认值**）。
4. 文档补充：生产环境设 `MES_RESEED_ON_START=false` 后，可通过独立脚本/启动钩子调用 `seed_db()` 显式播种。

### 兼容策略
- 纯重构 + 文档，行为零变化。

### 验收标准
- CI 全绿，测试数量不变。

### 风险与兜底
- 极低。若 CI 失败，必然是重构引入的引用错误，按日志修。

---

## C5 · 统一 UTC 日期口径

### 现状（精确）
- `app/contract.py:utc_now()` 返回 `YYYY-MM-DDTHH:MM:SSZ`（UTC）。
- 8 处 router 直接写 `now[:10]` 作为报表汇总表的 `shift_date` / `summary_date`：
  - `andons_create.py:92`、`andons_close.py:81`、`equipment_events.py:174`、`executions_complete.py:281,423`、`quality_inspections.py:227` 等。
- 2026-10-06 曾因测试写死 `2026-08-22` 导致 5 个用例失败（已修）。

### 目标
提供单一日期原语，杜绝散落的切片与潜在时区歧义。

### 设计
1. `app/contract.py` 新增：
   - `utc_date(now: str | None = None) -> str`：`(now or utc_now())[:10]`，带 docstring 说明契约口径。
2. 逐处把 `now[:10]` 替换为 `utc_date(now)`（**等价替换**，字符串结果相同）。
3. `app/config.py` 增加 `timezone: str = "UTC"`（配置预留，**当前不改变 `utc_now()` 行为**，避免破坏契约；文档说明未来本地化方向）。
4. 测试侧已有 `_utc_today()`（运行时 UTC），保持不动。

### 兼容策略
- 纯等价替换，输出字符串不变，契约不变。

### 验收标准
- CI 全绿；新增 `tests/test_contract_time.py` 断言 `utc_date()` 格式和等价性。

### 风险与兜底
- 低。逐文件替换后用 CI 回归。

---

## C6 · 领域层骨架（渐进式）

### 现状（精确）
- 45 个 `app/routers/*.py` 各含业务规则（状态机、合规检查、汇总更新）；`app/services.py` 只有引擎与健康检查。
- 规则复用困难，例如批次状态机在 `batches.py` 与 `executions_complete.py` 重复。

### 目标
建立 `app/domain/` 骨架，**先不动 router 逻辑**，沉淀可复用原语，给出渐进下沉路径。

### 设计
1. 新增包 `app/domain/`：
   - `__init__.py`
   - `time.py`：从 `app/contract.py` 迁移 `utc_now` / `utc_date` 的**实现**（`app/contract.py` 改为 re-export，保持向后兼容）。
   - `ids.py`：迁移 `gen_id` / `gen_uuid_short` / `correlation_id` 实现（同样 re-export）。
2. 新增 `app/domain/README.md`（或在本设计文档附录）说明下沉顺序：
   - 阶段一：原语（本次）—— 时间、ID、错误码。
   - 阶段二：状态机（工单/批次/检验批）→ `app/domain/state_machines.py`。
   - 阶段三：合规规则（质量门禁、配方合规）→ `app/domain/compliance.py`。
   - 阶段四：router 逐条改为调用领域服务，每次一个提交。
3. 不改任何 router、不改任何测试。

### 兼容策略
- `app/contract.py` 的公开符号通过 re-export 保持完全一致，`from app.contract import utc_now` 等仍可用。

### 验收标准
- CI 全绿；新增 `tests/test_domain_primitives.py` 验证 domain 与 contract 导出的是同一函数对象 / 行为一致。

### 风险与兜底
- re-export 若有循环导入风险：让 `contract.py` 从 `domain` 导入，`domain` 不反向依赖 `contract`，单向依赖。

---

## 执行顺序与门禁

1. 每条债务独立提交，提交信息格式：`refactor(cN): <简述>` / `feat(c3): ...` / `test(c1): ...`。
2. 本地**不跑** pytest、不跑编译；写完即提交。
3. 全部提交后一次性推送（或分批推送），观察 GitHub Actions：
   - 全绿 → 完成；
   - 失败 → 按 `--log-failed` 定位，针对失败提交修复，再次推送。
4. 任何时刻若 CI 暴露契约破坏（C1 快照失败），优先恢复契约而非改快照。

## 明确不做（本次范围外）

- 不引入 PyJWT / asyncpg / Alembic 等新依赖（避免锁文件与 CI 风险）。
- 不改 CI workflow（token 无 `workflow` scope）。
- 不做真实 PostgreSQL 实机验证（需外部服务）。
- 不重构 45 个 router 的业务逻辑（仅 C6 骨架 + 原语迁移）。
- 不改 `docs/http-api.md` 契约。
