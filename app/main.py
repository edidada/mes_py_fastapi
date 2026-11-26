"""FastAPI 应用入口。

路由与 Wireup 集成：路由处理器通过 ``Injected[T]`` 注入容器中的服务。
数据库会话通过 FastAPI 原生依赖（从容器解析会话工厂）按请求注入。
"""

from contextlib import asynccontextmanager
from typing import Annotated, AsyncIterator

import wireup.integration.fastapi
from fastapi import FastAPI, Request
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from wireup import Injected

from app.config import Settings
from app.container import create_container
from app.contract import ok
from app.database import close_db_engine, init_db
from app.errors import register_error_handlers
from app.metrics import install_metrics
from app.routers import andons_close, andons_create, andons_list, batches, batches_create, dashboard, equipment_create, equipment_events, equipment_state, execution_context, executions_complete, executions_rework, executions_scrap, executions_start, integration_inbox, integration_messages, integration_outbox, integration_outbox_replay, master_recipe_versions, master_recipes, maintenance_work_orders, material_allocations_suggest, material_consumptions, material_reservations, materials_create, plants_create, plants_list, production_plans_import, quality_capas, quality_inspection_lots, quality_inspections, quality_nonconformances, quality_spc_charts, routings_create, stations_sessions, trace_impact_query, trace_units, work_orders_create, work_orders_split, work_orders_dispatch, work_orders_get, work_orders_list, work_orders_state, workers_create
from app.services import DatabaseHealthService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    container = create_container(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # 启动阶段：连接池、建表、建视图、装种子；失败则服务不开始监听（fail-fast）
        engine = await container.get(AsyncEngine)
        await init_db(engine, reseed_on_start=settings.reseed_on_start)
        app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        yield
        await close_db_engine(engine)

    app = FastAPI(
        title="MES HTTP API",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.container = container
    app.state.settings = settings

    register_error_handlers(app)
    install_metrics(app)

    @app.middleware("http")
    async def set_correlation_id(request: Request, call_next):
        from fastapi.responses import JSONResponse

        request.state.correlation_id = (
            request.headers.get("X-Correlation-Id") or "no-correlation"
        )

        # C3：JWT 认证（仅 jwt 模式生效）。header 模式下不执行，零行为变化。
        # 注意：中间件内抛出的异常不会被 FastAPI 的 exception_handler 捕获，
        # 因此校验失败时直接构造统一 401 错误响应返回。
        if settings.auth_mode == "jwt":
            from app.errors import MESError
            from app.security import decode_jwt

            auth_header = request.headers.get("Authorization", "")
            token = auth_header[7:].strip() if auth_header.startswith("Bearer ") else ""
            try:
                claims = decode_jwt(
                    token,
                    settings.jwt_secret,
                    issuer=settings.jwt_issuer,
                    audience=settings.jwt_audience,
                )
            except MESError as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={
                        "error": {"code": exc.code, "message": exc.message},
                        "meta": {"correlationId": request.state.correlation_id},
                    },
                )
            request.state.jwt_claims = claims

        response = await call_next(request)
        return response

    @app.get("/health")
    async def health(db: Injected[DatabaseHealthService]) -> dict:
        db_ok = await db.is_ready()
        return ok(
            {"status": "UP", "db": "OK" if db_ok else "DOWN", "version": "1.0.0"},
            "health",
        )

    @app.get("/ready")
    async def ready(db: Injected[DatabaseHealthService]) -> dict:
        return ok({"ready": await db.is_ready()}, "ready")

    app.include_router(plants_create.router, prefix="/api/v1/master/plants")
    app.include_router(plants_list.router, prefix="/api/v1/master/plants")
    app.include_router(materials_create.router, prefix="/api/v1/master/materials")
    app.include_router(routings_create.router, prefix="/api/v1/master/routings")
    app.include_router(equipment_create.router, prefix="/api/v1/master/equipment")
    app.include_router(equipment_events.router, prefix="/api/v1/equipment")
    app.include_router(equipment_state.router, prefix="/api/v1/equipment")
    app.include_router(maintenance_work_orders.router, prefix="/api/v1/maintenance-work-orders")
    app.include_router(andons_create.router, prefix="/api/v1/andons")
    app.include_router(andons_list.router, prefix="/api/v1/andons")
    app.include_router(andons_close.router, prefix="/api/v1/andons")
    app.include_router(material_reservations.router, prefix="/api/v1/material")
    app.include_router(material_consumptions.router, prefix="/api/v1/material")
    app.include_router(material_allocations_suggest.router, prefix="/api/v1/material")
    app.include_router(trace_units.router, prefix="/api/v1/trace")
    app.include_router(trace_impact_query.router, prefix="/api/v1/trace")
    app.include_router(integration_inbox.router, prefix="/api/v1/integration")
    app.include_router(integration_messages.router, prefix="/api/v1/integration")
    app.include_router(integration_outbox.router, prefix="/api/v1/integration")
    app.include_router(integration_outbox_replay.router, prefix="/api/v1/integration")
    app.include_router(dashboard.router, prefix="/api/v1/dashboard")
    app.include_router(master_recipes.router, prefix="/api/v1/master/recipes")
    app.include_router(master_recipe_versions.router, prefix="/api/v1/master/recipes")
    app.include_router(batches_create.router, prefix="/api/v1/batches")
    app.include_router(workers_create.router, prefix="/api/v1/master/workers")
    app.include_router(stations_sessions.router, prefix="/api/v1/stations")
    app.include_router(execution_context.router, prefix="/api/v1/execution-context")
    app.include_router(executions_start.router, prefix="/api/v1/executions")
    app.include_router(executions_complete.router, prefix="/api/v1/executions")
    app.include_router(executions_rework.router, prefix="/api/v1/executions")
    app.include_router(executions_scrap.router, prefix="/api/v1/executions")
    app.include_router(quality_inspection_lots.router, prefix="/api/v1/quality")
    app.include_router(quality_inspections.router, prefix="/api/v1/quality")
    app.include_router(quality_nonconformances.router, prefix="/api/v1/quality")
    app.include_router(quality_capas.router, prefix="/api/v1/quality")
    app.include_router(quality_spc_charts.router, prefix="/api/v1/quality")
    app.include_router(production_plans_import.router, prefix="/api/v1/production-plans")
    app.include_router(work_orders_create.router, prefix="/api/v1/work-orders")
    app.include_router(work_orders_dispatch.router, prefix="/api/v1/work-orders")
    app.include_router(work_orders_get.router, prefix="/api/v1/work-orders")
    app.include_router(work_orders_state.router, prefix="/api/v1/work-orders")
    app.include_router(work_orders_list.router, prefix="/api/v1/work-orders")
    app.include_router(work_orders_split.router, prefix="/api/v1/work-orders")
    app.include_router(batches_create.router, prefix="/api/v1")
    app.include_router(batches.router, prefix="/api/v1")

    # 路由注册完成后初始化 Wireup 集成
    wireup.integration.fastapi.setup(container, app)
    return app


app = create_app()
