from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurações lidas exclusivamente do ambiente de execução."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    DATABASE_URL: str = Field(repr=False)
    OPENWEATHER_API_KEY: SecretStr | None = None
    HTTP_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0, le=60)
    HTTP_MAX_ATTEMPTS: int = Field(default=3, ge=1, le=5)


@lru_cache
def get_settings() -> Settings:
    """Retorna a configuração cacheada, sem expor valores secretos."""

    return Settings()
