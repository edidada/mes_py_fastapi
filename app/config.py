"""应用配置：从环境变量（MES_ 前缀）/ .env / 默认值加载。"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MES_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite+aiosqlite:///./mes.db"
    reseed_on_start: bool = True
    # 认证模式（C3）：默认 header 保持既有行为完全兼容；jwt 为可选增强。
    auth_mode: str = "header"
    jwt_secret: str = ""
    jwt_issuer: str = ""
    jwt_audience: str = ""
