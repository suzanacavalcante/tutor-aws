"""Configuração da agent-api (D-34, RNF-21, P-04, ADR-0003, ADR-0014)."""

from __future__ import annotations

from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parâmetros da memória curta e do Redis carregados via ambiente."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    # D-34: aceita `redis://` (local/Compose) e `rediss://` (TLS na AWS)
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", alias="REDIS_URL")
    # DS-03: timeout curto e sem retry
    redis_socket_timeout_seconds: float = Field(
        default=1.0, gt=0.0, le=10.0, alias="REDIS_SOCKET_TIMEOUT_SECONDS"
    )
    # P-04 / RF-17 / RNF-24: janela e TTL da memória curta
    short_memory_window: int = Field(default=10, ge=1, le=100, alias="SHORT_MEMORY_WINDOW")
    short_memory_ttl: int = Field(default=86_400, ge=60, le=604_800, alias="SHORT_MEMORY_TTL")
    # ADR-0014 / D-48: TTL próprio do rascunho de simulado
    mock_exam_full_draft_ttl_seconds: int = Field(
        default=6_300,  # 90 min (prazo) + 15 min
        ge=60,
        alias="MOCK_EXAM_FULL_DRAFT_TTL_SECONDS",
    )
    mock_exam_domain_draft_ttl_seconds: int = Field(
        default=604_800,  # 7 dias
        ge=60,
        alias="MOCK_EXAM_DOMAIN_DRAFT_TTL_SECONDS",
    )
    max_message_chars: int = Field(default=4_000, ge=100, le=32_000, alias="MAX_MESSAGE_CHARS")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @field_validator("redis_url")
    @classmethod
    def _validate_redis_url(cls, value: str) -> str:
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("redis", "rediss") or not parsed.hostname:
            raise ValueError(
                "REDIS_URL deve usar esquema 'redis://' ou 'rediss://' com host válido (D-34)."
            )
        return cleaned


def get_settings() -> Settings:
    return Settings()
