"""Configuração da study-api por variáveis de ambiente (RNF-21, issue #12).

Nenhum segredo fica hardcoded neste módulo. Em produção/Compose, `DATABASE_URL`
aponta para o banco `study` com o usuário `study_app` (D-21), via variável de ambiente.
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Configurações da aplicação carregadas do ambiente."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Obrigatório: sem DATABASE_URL a aplicação não sobe (nada de SQLite em memória por engano).
    database_url: str
    question_lang: str = "en"
    tutor_lang: str = "pt-BR"
    log_level: LogLevel = "INFO"


def get_settings() -> Settings:
    """Instancia as configurações atuais a partir do ambiente."""
    return Settings()
