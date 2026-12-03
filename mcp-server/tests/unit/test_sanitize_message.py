"""Testes de `sanitize_message` (lista de bloqueio + teto) e de domínio legítimo da Study API."""

import pytest

from app.domain.errors import sanitize_message

FALLBACK = "mensagem padrão em pt-BR"

HOSTIS = [
    "study-api:8001/users",
    "internal-study:8001",
    "localhost:8001/users",
    "127.0.0.1:8001",
    "[::1]:8001",
    "10.0.0.5",
    "2001:db8::1",
    "C:/Users/x.py",
    "C:\\Users\\S\\x.py",
    "\\\\servidor\\share",
    "/app/app/domain/x.py",
    "X-Request-ID: abc",
    "Bearer eyJhbGciOi...",
    "api_key=abc123",
    "api-key: abc123",
    "ftp://x/y",
    "//internal-study/x",
    "sqlite:///./study.db",
    "postgresql://u:p@db/x",
    "sqlalchemy.exc.OperationalError: (psycopg2.OperationalError) could not connect",
    "psycopg2 falhou",
    "at app.main (main.py:10)",
    "www.internal.com/x",
    "HTTP://X",
    "Traceback (most recent call last):",
    'File "x.py", line 3',
    "Authorization inválido",
    "x" * 100_000,
    "a " * 200,
]

# Textos reais de 404/409/422 dos routers e do domínio da study-api (routers/errors.py).
DOMINIO = [
    "Aluno não encontrado.",
    "Simulado não encontrado para este aluno: 123e4567-e89b-12d3-a456-426614174000",
    "Questão não foi servida a este aluno ou já foi respondida (INV-63).",
    "Banco insuficiente no domínio cloud_concepts: precisa de 65, há 10.",
    "Não há questões livres disponíveis no domínio billing_pricing_support.",
    "Resultado disponível somente para simulados finalizados.",
    "A data da prova deve ser hoje ou uma data futura (America/Sao_Paulo).",
    "Alternativa(s) fora das opções da questão: ['Z'].",
    "Campo `name`: tamanho abaixo do mínimo (1). Campo `level`: valor inválido; valores "
    "aceitos: 'a' ou 'b'.",
    "Nome do aluno deve ter entre 1 e 80 caracteres.",
    "Simulado de domínio exige `domain`.",
]


@pytest.mark.parametrize("texto", HOSTIS)
def test_bloqueia_vazamento_operacional(texto: str) -> None:
    assert sanitize_message(texto, FALLBACK) == FALLBACK


@pytest.mark.parametrize("texto", DOMINIO)
def test_nao_barra_texto_de_dominio_legitimo(texto: str) -> None:
    assert sanitize_message(texto, FALLBACK) == texto


def test_entradas_invalidas_e_normalizacao_de_espacos() -> None:
    assert sanitize_message(None, FALLBACK) == FALLBACK
    assert sanitize_message(123, FALLBACK) == FALLBACK  # type: ignore[arg-type]
    assert sanitize_message("   ", FALLBACK) == FALLBACK
    assert sanitize_message("  Aluno \n não  encontrado.  ", FALLBACK) == "Aluno não encontrado."
    assert sanitize_message("a" * 300, FALLBACK) == "a" * 300
    assert sanitize_message("a" * 301, FALLBACK) == FALLBACK
