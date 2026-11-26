"""C4 种子幂等性测试：验证 seed_db 可安全重复执行且不重置已有数据。"""

import pytest

from app.database import create_db_engine, seed_db
from sqlalchemy import text


@pytest.mark.asyncio
async def test_seed_db_is_idempotent(tmp_path) -> None:
    engine = await create_db_engine(f"sqlite+aiosqlite:///{tmp_path / 'seed.db'}")
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "CREATE TABLE master_plants ("
                    "plant_code TEXT PRIMARY KEY, plant_name TEXT, "
                    "timezone TEXT, active INTEGER)"
                )
            )
            first = await seed_db(conn)
            assert first is True

            # 手动改名，验证第二次播种不会重置
            await conn.execute(
                text("UPDATE master_plants SET plant_name = 'Renamed' WHERE plant_code = 'PLANT-A'")
            )
            second = await seed_db(conn)
            assert second is False

            row = (
                await conn.execute(
                    text("SELECT plant_name FROM master_plants WHERE plant_code = 'PLANT-A'")
                )
            ).one()
            assert row[0] == "Renamed"
    finally:
        await engine.dispose()
