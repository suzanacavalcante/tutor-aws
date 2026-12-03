"""Configuração por ambiente do mcp-server (P-03, Q-02, RC-06, RNF-21)."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parâmetros de rede, resiliência e porta do mcp-server."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    study_api_url: str = Field(default="http://localhost:8001")
    study_api_timeout_seconds: float = Field(default=1.5, gt=0.0)
    study_api_max_retries: int = Field(default=1, ge=0, le=5)
    study_api_retry_backoff_seconds: float = Field(default=0.2, ge=0.0)
    port: int = Field(default=8002, ge=1, le=65535)
    log_level: str = Field(default="INFO")

    @field_validator("study_api_url")
    @classmethod
    def check_study_api_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("STUDY_API_URL deve começar com http:// ou https://.")
        return cleaned


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna a configuração carregada do ambiente."""
    return Settings()
