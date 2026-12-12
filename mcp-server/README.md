# `mcp-server` — Servidor MCP do Tutor AWS

Camada anticorrupção (porta **8002**) entre a `agent-api` e a `study-api` (porta **8001**), expondo exatamente as **11 tools oficiais** da Fase 2 via **FastMCP** (`streamable-http` em `POST /mcp`) e `GET /health`.

## Arquitetura (D-38, ADR-0002, ADR-0008)

- `app/domain/` — erros padronizados, validadores puros de argumentos e filtro anti-vazamento (`anti_leak.py`), usando **somente biblioteca padrão**.
- `app/application/` — porta `StudyApiClient` (`Protocol`) e fachada `StudyApiGateway` (sem `httpx` nem `mcp`).
- `app/infrastructure/` — cliente HTTP resiliente `HttpxStudyApiClient` (timeout 1,5 s por tentativa, 1 retry com backoff linear só em leituras + `questions/next`, propagação de `X-Request-ID`, sanitização de erros).
- `app/mcp/` — servidor `FastMCP`, descrições para o LLM e endpoint `GET /health` (sem `httpx` nem `infrastructure`).

## As 11 tools expostas (`RF-14`, `D-47`, `PD-23`, `D-61`, `ADR-0017`)

1. `create_user`
2. `update_user`
3. `get_user_profile`
4. `list_topics`
5. `next_questions`
6. `submit_answer`
7. `start_mock_exam`
8. `submit_mock_exam`
9. `get_review_queue`
10. `get_progress`
11. `report_question`

*(Sem `get_mock_exam_result` — PD-23.)*

## Variáveis de ambiente

| Variável | Padrão | Descrição |
|---|---|---|
| `STUDY_API_URL` | `http://127.0.0.1:8001` | URL base da `study-api`. No Windows use `127.0.0.1`: com `localhost` o `POST /users` estoura o timeout |
| `STUDY_API_TIMEOUT_SECONDS` | `1.5` | Timeout por tentativa HTTP (s) |
| `STUDY_API_MAX_RETRIES` | `1` | Retries em leituras transitórias |
| `STUDY_API_RETRY_BACKOFF_SECONDS` | `0.2` | Backoff linear entre retries (s) |
| `HOST` | `127.0.0.1` | Host de bind; vale só para `python -m app.main` (na imagem, `--host` do `uvicorn`) |
| `PORT` | `8002` | Porta HTTP (`POST /mcp` e `GET /health`); só para `python -m app.main` (na imagem, `--port` do `uvicorn`) |

## Execução local

```bash
cd mcp-server
python -m venv .venv
# Windows: .\.venv\Scripts\activate
pip install -e ".[dev]"
uvicorn --factory app.main:create_asgi_app --host 127.0.0.1 --port 8002
```

## Docker

```bash
docker build -t tutor-aws-mcp-server ./mcp-server
docker run --rm -p 8002:8002 -e STUDY_API_URL=http://host.docker.internal:8001 tutor-aws-mcp-server
```

## Testes e análise estática

```bash
pytest --cov=app --cov-report=term-missing -q
ruff check .
ruff format --check .
bandit -c pyproject.toml -r app -q
pip-audit --local
```
