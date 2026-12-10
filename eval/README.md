# Eval E2E com BDD (`eval/`)

Suíte de avaliação comportamental do **Tutor AWS** (Fase 4).

## Artefatos da Issue #36 (`F4-01`)
- `dataset.json`: 17 cenários declarativos com turnos (`message`, `expect_tools`, `forbid_tools`, `expect_terms`, `forbid_terms` e pré-condições em `setup`).
- `schema.py` e `dataset.schema.json`: schema Pydantic v2 / JSON Schema que valida tipos, catálogo das 11 tools oficiais do `mcp-server`, ausência de conflito entre `expect_tools` e `forbid_tools` e paridade 1:1 com os arquivos Gherkin.
- `features/*.feature`: 17 especificações BDD em Gherkin pt-BR (`# language: pt`), uma por cenário do `dataset.json`.

## Pontuação pura (`#37`, `F4-02`)
- `scoring.py`: funções puras `normalize_text`, `score_turn` e `score_scenario` com normalização Unicode (`NFKD` sem acento + `casefold`), suporte a `expect_tools`, `forbid_tools` (`D-41`), `expect_terms`, `forbid_terms`, fidelidade de enunciado/alternativas como substring do retorno da tool (`RNF-02`, requisitos 9.3), conferência da alternativa enviada (`expect_submitted_choice`) e `expect_user_id_created`.

## Ambiente para `RF-31` (`14_simulado_recusado_banco_insuficiente`)
O cenário `14_simulado_recusado_banco_insuficiente` declara `"environment_profile": "reduced_bank"` no campo `setup`:
- Para executá-lo no runner E2E (`#38`), a `study-api` de avaliação deve subir com um banco de teste isolado contendo menos de 65 questões ativas (ou um domínio abaixo do mínimo da especificação CLF-C02), forçando o retorno real `bank_too_small` ou `domain_short` em `start_mock_exam` (`INV-71`, sem `questions_locked`).

## Como validar o dataset localmente
```bash
cd eval
pytest -v
ruff check .
ruff format --check .
bandit -c pyproject.toml -r schema.py
```
