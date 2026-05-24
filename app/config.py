from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

PlatformId = Literal[
    "br1", "eun1", "euw1", "jp1", "kr", "la1", "la2", "me1", "na1",
    "oc1", "ph2", "ru", "sg2", "th2", "tr1", "tw2", "vn2",
]


class Settings(BaseSettings):
    """Process-wide configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    riot_api_key: SecretStr = Field(..., alias="RIOT_API_KEY")
    default_platform: PlatformId = Field("euw1", alias="DEFAULT_PLATFORM")

    postgres_user: str = Field("riot", alias="POSTGRES_USER")
    postgres_password: SecretStr = Field("riot", alias="POSTGRES_PASSWORD")
    postgres_db: str = Field("riot", alias="POSTGRES_DB")
    postgres_host: str = Field("postgres", alias="POSTGRES_HOST")
    postgres_port: int = Field(5432, alias="POSTGRES_PORT")

    log_level: str = Field("INFO", alias="LOG_LEVEL")

    match_history_depth: int = Field(20, ge=1, le=100, alias="MATCH_HISTORY_DEPTH")

    riot_limit_per_second: int = Field(20, ge=1, alias="RIOT_LIMIT_PER_SECOND")
    riot_limit_per_two_minutes: int = Field(100, ge=1, alias="RIOT_LIMIT_PER_TWO_MINUTES")
    riot_http_timeout: float = Field(10.0, gt=0, alias="RIOT_HTTP_TIMEOUT")

    @computed_field  # type: ignore[misc]
    @property
    def database_url(self) -> str:
        password = self.postgres_password.get_secret_value()
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
