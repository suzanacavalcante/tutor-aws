# LLD: mcp-server

- **Status:** fechado com ressalvas — Fase 2 (pronto para aprovação antes da Fase 3; issue #28)
- **Data:** 2026-12-05
- **Bounded context:** Integração / Camada Anticorrupção entre Conversa e Estudo ([ADR-0002](../adr/0002-mcp-como-camada-de-tools.md))
- **Requisitos atendidos:** cliente HTTP resiliente, configuração, tradução de erros sem vazamento e propagação de `X-Request-ID` (issue #26; RF-14, RNF-09 parcial, P-03, Q-02, D-10, D-26, D-38, D-47); servidor FastMCP `streamable-http` na porta 8002 com `/health`, as 11 tools oficiais, descrições orientadas ao LLM e validação local de argumentos (issue #27; RF-01, RF-02, RF-04, RF-07 a RF-11, RF-14, RF-31, RF-32, PD-23); defesa em profundidade anti-vazamento no ACL, matriz completa de contrato das tools, fitness function de imports por `ast` (`D-24`/`D-38`/`RNF-22`), `Dockerfile` não-root, cobertura e análise estática (issue #28; RNF-01, RNF-16, RNF-22, RNF-28, AM-12).

## 1. Responsabilidade do serviço

Camada anticorrupção (porta **8002**) entre a `agent-api` e a `study-api` (porta **8001**). Expõe as tools MCP (na #27) sobre `streamable-http` e garante que nenhuma falha HTTP ou de rede chegue ao LLM como stack trace, URL interna ou exceção não tratada.

## 2. Componentes e camadas (D-38, ADR-0008)

```mermaid
flowchart TB
    subgraph MCPServer["mcp-server (:8002)"]
        Config["config.py<br/>Settings (STUDY_API_URL, timeout 1.5s, retries 1, porta 8002)"]
        Log["logging.py<br/>JSON + correlation_id"]

        subgraph Domain["domain/ (só stdlib)"]
            Err["errors.py<br/>ErrorCode, sanitize_message, make_error_dict"]
            Val["validators.py<br/>validação local de argumentos das 11 tools"]
            AL["anti_leak.py<br/>filtro recursivo de campos proibidos (defesa em profundidade)"]
        end

        subgraph App["application/ (sem httpx)"]
            Ports["ports.py<br/>Protocol StudyApiClient"]
            UC["use_cases.py<br/>StudyApiGateway"]
        end

        subgraph Infra["infrastructure/ (único módulo com httpx)"]
            Client["study_api_client.py<br/>HttpxStudyApiClient"]
        end

        subgraph MCP["mcp/ (adaptador FastMCP)"]
            Desc["descriptions.py<br/>descrições e instruções para o LLM"]
            Srv["server.py<br/>FastMCP streamable-http (:8002), /health e 11 tools"]
        end
    end

    Srv --> UC
    Srv --> Val
    Srv --> Desc
    UC --> Ports
    Client -.implementa.-> Ports
    Client --> Err
    Client --> Config
    Client --> Log
```

## 2.1 Servidor FastMCP e as 11 tools (issue #27, RF-14, PD-23)

- **Transporte e rotas:** `FastMCP(..., streamable_http_path="/mcp", stateless_http=True, json_response=True)` na porta `8002` (`HOST`, `PORT`; `Settings` não usa `env_prefix`; só em `python -m app.main`; na imagem, `uvicorn --factory`, host e porta vêm da linha de comando), expondo `POST /mcp` (protocolo MCP `streamable-http`) e `GET /health` (200 quando a `study-api` responde `ok`, 503 degradado caso contrário).
- **Lista fechada de 11 tools:** `create_user`, `update_user`, `get_user_profile`, `list_topics`, `next_questions`, `submit_answer`, `start_mock_exam`, `submit_mock_exam`, `get_review_queue`, `get_progress` e `report_question` (11ª tool, D-61 / #86 / [ADR-0017](../adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md)). Não inclui `get_mock_exam_result` (PD-23).
- **Contrato das 10 tools originais** (a 11ª, `report_question`, tem contrato próprio abaixo) (`app/mcp/server.py`, `app/domain/validators.py`). Saída de sucesso: o `dict` do client sem alteração (`list[dict]` em `next_questions`). Em falha de validação local, a tool devolve `validation_error` com `status` 422 e **não chama a Study API**. Em seguida, os erros do client (tabela abaixo). Ids (`user_id`, `question_id`, `mock_exam_id`): string de 1 a 128 caracteres, sem `/`, `\`, `.`/`..` nem caracteres de controle.

| Tool | Parâmetros (faixas) | Saída |
| --- | --- | --- |
| `create_user` | `name` (1 a 50 caracteres), `level` (`iniciante`/`intermediario`), `exam_date?` (ISO `YYYY-MM-DD`) | `dict` |
| `update_user` | `user_id`, `name?`, `level?`, `exam_date?`, `clear_exam_date` (bool, padrão `False`; não combina com `exam_date`) | `dict` |
| `get_user_profile` | `user_id` | `dict` |
| `list_topics` | nenhum | `dict` |
| `next_questions` | `user_id`, `n` (inteiro de 1 a 10, padrão 1), `domain?` (4 domínios CLF-C02), `topic?` (19 tópicos; deve pertencer ao `domain`, se ambos) | `list[dict]` |
| `submit_answer` | `user_id`, `question_id`, `selected` (lista não vazia de strings não vazias) | `dict` |
| `start_mock_exam` | `user_id`, `kind` (`full`/`domain`, padrão `full`), `domain` (obrigatório se `domain`; proibido se `full`) | `dict` |
| `submit_mock_exam` | `user_id`, `mock_exam_id`, `answers` (`{question_id: [letras]}`), `finish_mode` (`manual`/`automatic`, padrão `manual`) | `dict` |
| `get_review_queue` | `user_id` | `dict` |
| `get_progress` | `user_id` | `dict` (inclui o `study_plan`, RF-37 / ADR-0018, repassado sem alteração) |

Erros devolvidos como `{"ok": false, "error", "message", "status"}`: `validation_error` (422 local, ou 422 da Study API), `not_found` (404), `conflict` (409), `rate_limited` (429), `request_rejected` (outros 4xx), `upstream_error` (5xx), `timeout`, `unavailable` e `unexpected_error`. No 409 de `start_mock_exam` o `dict` traz também `reason` e `shortages` (RF-31) quando a Study API os envia em formato válido. `list_topics` não tem validação local; só os erros do client se aplicam.

- **Contrato da 11ª tool, `report_question` (issue #86, RF-35, D-61, INV-75, AM-36):**

| Item | Valor |
|---|---|
| Entrada | `user_id` e `question_id` (identificadores válidos, ver validação local) e `category` fechada: `wrong_key`, `ambiguous`, `outdated_source` ou `other`. Sem texto livre |
| Rota na `study-api` | `POST /users/{user_id}/question-reports` |
| Saída | `201` com `id`, `question_id`, `category`, `reported_at` e `message` (confirmação fixa); nunca devolve gabarito nem explicação |
| Erros | `validation_error` local (identificador ou categoria inválida, sem chamar a API) e, da `study-api`, `not_found` (404, aluno ou questão), `validation_error` (422, questão não servida nem respondida, ou de simulado em andamento) e `conflict` (409, reporte repetido) |
| Retry | **Nenhum**: é escrita (`POST`), fora da exceção de `questions/next` |
| Anti-vazamento | A resposta passa por `strip_forbidden_fields`; a descrição orienta o LLM a só confirmar o registro, sem afirmar erro nem citar outro gabarito |

- **Sem bloqueio do event loop:** as chamadas ao `StudyApiGateway` (cliente síncrono da #26) rodam via `anyio.to_thread.run_sync`.
- **Envelope e pass-through fiel:** em sucesso, cada tool devolve o payload exatamente como veio da `study-api` (preservando campos `409 RF-31` e `RF-32`); em erro local de validação, devolve `make_error_dict("validation_error", ..., status=422)` sem acionar a `study-api` e sem levantar exceção não tratada ao LLM.
- **Anti-vazamento (defesa em profundidade no ACL, decisão da #28, RNF-01, INV-10, INV-69, AM-12):** `app/domain/anti_leak.py` (`strip_forbidden_fields`) remove recursivamente `correct_keys`, `explanation`, `why_wrong` e `scored` das respostas de `next_questions`, `start_mock_exam`, `get_review_queue`, `get_progress` e `list_topics` mesmo que a `study-api` (ou um mock) os devolva por engano. `submit_answer` e `submit_mock_exam` preservam integralmente o feedback oficial após a correção.
- **Empacotamento (`Dockerfile`):** imagem `python:3.12.16-slim`, usuário não-root `appuser` (uid/gid `10001`), porta `8002`, `CMD ["uvicorn", "--factory", "app.main:create_asgi_app", "--host", "0.0.0.0", "--port", "8002", "--no-access-log"]`.

## 5. Fechamento da Fase 2: testes, cobertura e análise estática (issue #28)

- **Suíte (`pytest --cov=app --cov-report=term-missing -q`):** **205 passed**, **96% de cobertura total** (100% em `anti_leak.py`, `errors.py`, `study_api_client.py`, `use_cases.py`, `config.py`, `logging.py` e `descriptions.py`).
- **Fitness function de camadas (`tests/architecture/test_dependencies.py`, D-24, D-38, RNF-22):** verifica por `ast` que `domain/` só usa biblioteca padrão + `app.domain`, `application/` não importa `httpx`/`mcp`/`infrastructure`/`mcp`, `infrastructure/` não importa `mcp`/`starlette` e `mcp/` não importa `httpx`/`infrastructure`, com provas negativas por camada. Limite: o teste lê só imports estáticos e não pega imports dinâmicos (`importlib`, `__import__`).
- **Análise estática e dependências:** `ruff check .` (0 erros), `ruff format --check .` (26 arquivos formatados), `bandit -c pyproject.toml -r app -q` (0 alertas), `pip-audit --local` (`No known vulnerabilities found`).
- **ADRs:** [ADR-0017](../adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md) revê a A1 do [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) para a 11ª tool `report_question` (`D-61`, `RF-35`, issue `#86`), preservando [ADR-0001](../adr/0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0002](../adr/0002-mcp-como-camada-de-tools.md) e [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md).
- **Itens fora dos testes automatizados (validação manual / próximas fases):** `docker build` / `docker run` em ambiente com daemon Docker (Fase 6, `docker-compose.yml`), integração real com `study-api` em rede (Fase 6), `HEALTHCHECK` (o `Dockerfile` não tem; fica para o Compose da Fase 6) e escolha das tools por LLM real (Fases 3 e 4).

## 3. Política de resiliência e tradução de erros (P-03, Q-02, RNF-09)

- **Prazo por tentativa (aproximado):** `1.5 s` (`STUDY_API_TIMEOUT_SECONDS`). O timeout do `httpx` vale por fase (um servidor que goteja bytes o contornava: 35 s medidos pelo QA), então o cliente lê o corpo em streaming e confere `time.monotonic` a cada pedaço recebido; passado o prazo, a tentativa vira `timeout`. Corpo acima de 1 MiB ou JSON aninhado demais vira `unexpected_error`. Como o prazo só é conferido quando chega um pedaço, o corpo gotejado pode passar de 1,5 s por tentativa, e cabeçalhos gotejados não têm limite no cliente síncrono (ver pior caso abaixo).
- **Retry com backoff linear (`STUDY_API_MAX_RETRIES = 1`, `STUDY_API_RETRY_BACKOFF_SECONDS = 0.2`; espera = backoff x nº da tentativa):**
  - **Permitido** apenas em erros transitórios (`5xx`, timeout, `ConnectError`/`NetworkError`/`RemoteProtocolError`) para métodos `GET` e para a exceção explícita `POST /users/{id}/questions/next` (desde a `D-26`, repetir apenas renova `served_at` em `served_questions`).
  - **Proibido** em `POST /users`, `PATCH /users/{id}`, `POST /users/{id}/answers`, `POST /users/{id}/question-reports`, `POST /users/{id}/mock-exams`, `POST /users/{id}/mock-exams/{mid}/submit` e em qualquer `4xx`.
  - **Pior caso:** 3,2 s (2 x 1,5 s + 0,2 s de backoff) quando o servidor não responde (timeout por fase). Se o corpo é gotejado, o prazo total só é conferido quando chega cada pedaço, então cada tentativa pode passar de 1,5 s (medido: 3,8 a 5,8 s no total com 1 retry; teórico ~6,2 s). Cabeçalhos gotejados não têm limite no cliente síncrono (medido: dezenas de segundos até 207 s com servidor de teste). O RNF-09 de 3 s por tool não é garantido contra servidor malicioso ou degradado; o prazo total real (cliente assíncrono com `asyncio.timeout`/`anyio.fail_after`) fica para a #27. Observação registrada no [DAS](../das.md#6-riscos-aceitos-e-pendências); requisito inalterado.
- **Formato padronizado de erro:** `{"ok": False, "error": "<tipo>", "message": "<mensagem em pt-BR>", "status": <http ou null>}`; o `409` do `RF-31` preserva `reason` (só `[a-z_]` até 40 caracteres) e `shortages` (só itens com `domain` texto e `missing` inteiro).
- **Códigos:** `404` `not_found`; `409` `conflict`; `422` `validation_error`; `429` `rate_limited`; demais `4xx` (400, 401, 403, 405...) `request_rejected` ("Requisição não aceita pela API de estudo."); `5xx` `upstream_error`; timeout `timeout`; conexão `unavailable`. Viram `unexpected_error`: resposta `2xx` com JSON inválido ou fora do formato, corpo grande demais, `3xx`/`1xx`, e qualquer exceção não prevista do cliente.
- **Anti-vazamento operacional:** `sanitize_message` é uma **lista de bloqueio com teto de 300 caracteres** (não uma lista de permissão): barra qualquer `esquema://`, `//host`, `www.`, host:porta, IPv4/IPv6, caminhos Windows/POSIX e arquivos internos (`.py`, `.db`...), `bearer`, `x-request-id`, `api_key`, nomes de módulo/exceção (`sqlalchemy`, `psycopg`, `app.x`, `X.Error`) e traceback; o resto devolve o fallback pt-BR. Além disso, o `detail` genérico do framework em inglês (ex.: "Not Found") cai no fallback. Texto novo e inesperado fora da lista passa se tiver até 300 caracteres: por isso a lista cresce com os casos do QA.
- **`X-Request-ID`:** o valor do `ContextVar` só vai ao header se casar `^[A-Za-z0-9._-]{1,128}$` (regra da study-api); vazio, longo ou com caractere de controle (por exemplo, quebra de linha) gera `uuid4`.
- **Ids de rota:** `user_id` e `mock_exam_id` são codificados com `quote(safe="")`; vazio, `.` e `..` (que o `httpx` normalizaria para outra rota) são rejeitados localmente, sem chamar a API, com `validation_error` ("Identificador inválido para o serviço de estudo.").
- **Observabilidade:** `X-Request-ID` validado (acima) e registrado em log JSON estruturado, sem corpo, nome, gabarito nem URL base.
- **Pendências para a #27:** `time.sleep` e `httpx.Client` são síncronos e podem bloquear o loop do FastMCP assíncrono (decidir entre `AsyncClient` ou `run_in_threadpool`); o sucesso devolve o corpo da Study API sem `"ok": true` (decidir o envelope na #27); prazo total real contra corpo e cabeçalhos gotejados, com cliente assíncrono (`asyncio.timeout`/`anyio.fail_after`).
- **Testes:** só `httpx.MockTransport`, sem rede; a integração real com a `study-api` fica para a #28.

## 4. Decisões relacionadas

- [ADR-0002](../adr/0002-mcp-como-camada-de-tools.md): MCP como camada de tools e camada anticorrupção.
- [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) e D-38: organização em camadas com `httpx` isolado em `infrastructure/`.
- D-10 (rota `submit` com `user_id`), D-26 (idempotência de `questions/next`), D-47 (`PATCH /users/{id}`), P-03 / Q-02 (timeout 1,5 s e 1 retry em leitura).
