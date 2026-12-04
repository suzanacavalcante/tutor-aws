"""Configuração da ferramenta local de rascunhos (D-62, D-64, RNF-03).

Credenciais da AWS nunca entram em arquivo versionado: o cliente Bedrock usa
a cadeia padrão do ambiente/perfil local na máquina de quem mantém o banco (RNF-03).
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from question_drafts.exam_spec import REPO_ROOT

#: Limite máximo de rascunhos por lote/PR (D-62, AM-34).
MAX_DRAFTS_PER_BATCH = 20

#: Diretório padrão de saída dos rascunhos, fora de `seed/` e no `.gitignore` (ADR-0015, INV-74).
DEFAULT_OUTPUT_DIR = REPO_ROOT / "question-drafts"

#: Caminho padrão do seed oficial da `study-api`.
DEFAULT_SEED_PATH = REPO_ROOT / "study-api" / "seed" / "questions.json"


class DraftToolSettings(BaseSettings):
    """Configurações via variáveis de ambiente (`QD_*`)."""

    model_config = SettingsConfigDict(env_prefix="QD_", extra="ignore")

    # Gerador local via Ollama (D-64, opção C)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_generator_model: str = "qwen2.5:14b"
    # Recuo documentado (D-64, opção A): segundo modelo local de família diferente
    ollama_reviewer_model: str = "llama3.1:8b"

    # Revisor no Bedrock (D-64, opção C: Sonnet 5.5). O ID abaixo NÃO foi confirmado na
    # documentação oficial da AWS; se a conta exigir inference profile regional (`us.`/`global.`)
    # ou o ID for outro, sobrescreva com QD_BEDROCK_REVIEWER_MODEL_ID.
    bedrock_region: str = "us-east-1"
    bedrock_reviewer_model_id: str = "anthropic.claude-sonnet-5-5"

    # Limites operacionais e de segurança (AM-33, D-62)
    max_batch_size: int = Field(default=MAX_DRAFTS_PER_BATCH, ge=1, le=MAX_DRAFTS_PER_BATCH)
    http_timeout_seconds: float = Field(default=15.0, gt=0.0, le=120.0)
    llm_timeout_seconds: float = Field(default=120.0, gt=0.0, le=600.0)
    max_source_chars: int = Field(default=24_000, ge=1_000, le=100_000)

    output_dir: Path = DEFAULT_OUTPUT_DIR
    seed_path: Path = DEFAULT_SEED_PATH
