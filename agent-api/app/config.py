"""Configuração da agent-api (D-34, RNF-21, P-04, ADR-0003, ADR-0014)."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parâmetros da memória curta e do Redis carregados via ambiente."""

    # RNF-03: sem isto, o erro de validação imprime a REDIS_URL com a senha
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", hide_input_in_errors=True)

    # D-34: aceita `redis://` (local/Compose) e `rediss://` (TLS na AWS)
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", alias="REDIS_URL")
    # DS-03: timeout curto e sem retry
    redis_socket_timeout_seconds: float = Field(
        default=1.0, gt=0.0, le=10.0, alias="REDIS_SOCKET_TIMEOUT_SECONDS"
    )
    # P-04 / RF-17 / RNF-24: janela e TTL da memória curta
    short_memory_window: int = Field(default=10, ge=1, le=100, alias="SHORT_MEMORY_WINDOW")
    short_memory_ttl: int = Field(default=86_400, ge=60, le=604_800, alias="SHORT_MEMORY_TTL")
    # ADR-0014 / D-48: o TTL do completo sai do `deadline_at`; só o de domínio é configurável
    mock_exam_domain_draft_ttl_seconds: int = Field(
        default=604_800,  # 7 dias
        ge=60,
        alias="MOCK_EXAM_DOMAIN_DRAFT_TTL_SECONDS",
    )
    # P-04: mensagem do aluno; a resposta da IA tem limite próprio
    max_message_chars: int = Field(default=2_000, ge=100, le=32_000, alias="MAX_MESSAGE_CHARS")
    max_ai_message_chars: int = Field(
        default=4_000, ge=100, le=32_000, alias="MAX_AI_MESSAGE_CHARS"
    )
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Memória longa: Mem0 OSS + pgvector no banco `memory` (usuário `memory_app`, D-21)
    long_memory_enabled: bool = Field(default=True, alias="LONG_MEMORY_ENABLED")
    memory_database_url: str | None = Field(default=None, alias="MEMORY_DATABASE_URL")
    memory_collection_name: str = Field(
        default="tutor_aws_memories", alias="MEMORY_COLLECTION_NAME"
    )
    memory_embedder_model: str = Field(
        default="BAAI/bge-small-en-v1.5", alias="MEMORY_EMBEDDER_MODEL"
    )
    memory_embedding_dims: int = Field(default=384, ge=64, le=2_000, alias="MEMORY_EMBEDDING_DIMS")
    memory_llm_provider: str = Field(default="ollama", alias="MEMORY_LLM_PROVIDER")
    memory_llm_model: str = Field(default="qwen3:8b", alias="MEMORY_LLM_MODEL")
    ollama_base_url: str = Field(default="http://127.0.0.1:11434", alias="OLLAMA_BASE_URL")
    long_memory_recall_limit: int = Field(default=5, ge=1, le=20, alias="LONG_MEMORY_RECALL_LIMIT")
    # RNF-08/RNF-11: prazo que o chamador espera; leitura está no caminho da resposta
    long_memory_timeout_seconds: float = Field(
        default=3.0, gt=0.0, le=30.0, alias="LONG_MEMORY_TIMEOUT_SECONDS"
    )
    long_memory_write_timeout_seconds: float = Field(
        default=10.0, gt=0.0, le=120.0, alias="LONG_MEMORY_WRITE_TIMEOUT_SECONDS"
    )
    # o cliente Ollama vem sem timeout: sem isto a thread da extração nunca é liberada
    long_memory_llm_timeout_seconds: float = Field(
        default=30.0, gt=0.0, le=300.0, alias="LONG_MEMORY_LLM_TIMEOUT_SECONDS"
    )
    long_memory_init_retry_seconds: float = Field(
        default=30.0, ge=1.0, le=3_600.0, alias="LONG_MEMORY_INIT_RETRY_SECONDS"
    )

    # Observabilidade opcional com Langfuse v2 (ADR-0007, D-32, RNF-08)
    langfuse_public_key: str | None = Field(default=None, alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: SecretStr | None = Field(default=None, alias="LANGFUSE_SECRET_KEY")
    langfuse_host: str | None = Field(default=None, alias="LANGFUSE_HOST")
    # RNF-11: prazo por requisição de envio (o SDK só aceita segundos inteiros)
    langfuse_timeout_seconds: int = Field(default=3, ge=1, le=30, alias="LANGFUSE_TIMEOUT_SECONDS")
    langfuse_shutdown_timeout_seconds: float = Field(
        default=3.0, gt=0.0, le=30.0, alias="LANGFUSE_SHUTDOWN_TIMEOUT_SECONDS"
    )
    # com o servidor fora, a fila cheia descarta em vez de crescer (o padrão do SDK é 100.000)
    langfuse_max_queue_size: int = Field(
        default=1_000, ge=10, le=100_000, alias="LANGFUSE_MAX_QUEUE_SIZE"
    )
    app_environment: str = Field(default="local", alias="APP_ENV")
    llm_model: str = Field(default="qwen3:8b", alias="LLM_MODEL")
    llm_temperature: float = Field(default=0.2, ge=0.0, le=2.0, alias="LLM_TEMPERATURE")
    llm_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0, alias="LLM_TIMEOUT_SECONDS")
    # DS-02 / D-25: Ollama local sem thinking por padrão
    llm_reasoning: bool = Field(default=False, alias="LLM_REASONING")
    # número vai como inteiro (segundos; -1 = sempre carregado): o Ollama recusa a string "-1"
    ollama_keep_alive: int | str | None = Field(default=None, alias="OLLAMA_KEEP_ALIVE")
    agent_max_iterations: int = Field(default=6, ge=1, le=20, alias="AGENT_MAX_ITERATIONS")
    # Premissa da #33, não aprovada: os docs limitam iterações, não chamadas de tool
    agent_max_tool_calls: int = Field(default=6, ge=1, le=20, alias="AGENT_MAX_TOOL_CALLS")
    agent_turn_timeout_seconds: float = Field(
        default=30.0, gt=0.0, le=120.0, alias="AGENT_TURN_TIMEOUT_SECONDS"
    )

    # Cliente MCP (streamable-http, ADR-0012, ADR-0014, RNF-10, #32)
    mcp_server_url: str = Field(default="http://127.0.0.1:8002/mcp", alias="MCP_SERVER_URL")
    mcp_startup_initial_backoff_seconds: float = Field(
        default=2.0, gt=0.0, le=60.0, alias="MCP_STARTUP_INITIAL_BACKOFF_SECONDS"
    )
    mcp_startup_max_backoff_seconds: float = Field(
        default=30.0, gt=0.0, le=300.0, alias="MCP_STARTUP_MAX_BACKOFF_SECONDS"
    )
    mcp_request_timeout_seconds: float = Field(
        default=15.0, gt=0.0, le=120.0, alias="MCP_REQUEST_TIMEOUT_SECONDS"
    )
    mcp_sse_read_timeout_seconds: float = Field(
        default=30.0, gt=0.0, le=300.0, alias="MCP_SSE_READ_TIMEOUT_SECONDS"
    )
    # ADR-0014 / D-49: tarefa periódica de envio automático de simulados completos vencidos
    mock_exam_autosubmit_interval_seconds: float = Field(
        default=30.0, gt=0.0, le=300.0, alias="MOCK_EXAM_AUTOSUBMIT_INTERVAL_SECONDS"
    )
    # #38: acrescenta `tool_calls`, `fallback` e `trace_id` ao `/chat`; só para o eval
    chat_eval_fields_enabled: bool = Field(default=False, alias="CHAT_EVAL_FIELDS_ENABLED")
    # CORS explícito: acesso via proxy do Next (vazio por padrão = nenhuma origem externa)
    cors_allowed_origins: str = Field(default="", alias="CORS_ALLOWED_ORIGINS")

    @property
    def langfuse_configured(self) -> bool:
        """Ativa Langfuse apenas quando public_key, secret_key e host estão presentes (RNF-08)."""
        secret = self.langfuse_secret_key
        return all(
            value is not None and bool(value.strip())
            for value in (
                self.langfuse_public_key,
                secret.get_secret_value() if secret is not None else None,
                self.langfuse_host,
            )
        )

    @field_validator("ollama_keep_alive")
    @classmethod
    def _parse_ollama_keep_alive(cls, value: int | str | None) -> int | str | None:
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if re.fullmatch(r"-?[0-9]+", cleaned):
            return int(cleaned)
        return cleaned or None

    @field_validator("memory_database_url")
    @classmethod
    def _validate_memory_database_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("postgresql", "postgres") or not parsed.hostname:
            raise ValueError(
                "MEMORY_DATABASE_URL deve usar esquema 'postgresql://' com host válido (D-21)."
            )
        return cleaned

    @field_validator("mcp_server_url")
    @classmethod
    def _validate_mcp_server_url(cls, value: str) -> str:
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(
                "MCP_SERVER_URL deve usar esquema 'http://' ou 'https://' com host válido."
            )
        # RNF-03: o `httpx` escreve a URL no log
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("MCP_SERVER_URL não pode conter credenciais.")
        return cleaned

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
