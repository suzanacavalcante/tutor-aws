# LLD: mcp-server

- **Status:** rascunho (em construção, issue a issue da Fase 2; o fechamento é da #28)
- **Data:** 2026-12-02
- **Bounded context:** Integração / Camada Anticorrupção entre Conversa e Estudo ([ADR-0002](../adr/0002-mcp-como-camada-de-tools.md))
- **Requisitos atendidos até agora:** cliente HTTP resiliente, configuração, tradução de erros sem vazamento e propagação de `X-Request-ID` (issue #26; RF-14 parcial, RNF-09 parcial, P-03, Q-02, D-10, D-26, D-38, D-47).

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
        end

        subgraph App["application/ (sem httpx)"]
            Ports["ports.py<br/>Protocol StudyApiClient"]
            UC["use_cases.py<br/>StudyApiGateway"]
        end

        subgraph Infra["infrastructure/ (único módulo com httpx)"]
            Client["study_api_client.py<br/>HttpxStudyApiClient"]
        end
    end

    UC --> Ports
    Client -.implementa.-> Ports
    Client --> Err
    Client --> Config
    Client --> Log
```

## 3. Política de resiliência e tradução de erros (P-03, Q-02, RNF-09)

- **Timeout por tentativa:** `1.5 s` (`STUDY_API_TIMEOUT_SECONDS`).
- **Retry com backoff (`STUDY_API_MAX_RETRIES = 1`, `STUDY_API_RETRY_BACKOFF_SECONDS = 0.2`):**
  - **Permitido** apenas em erros transitórios (`5xx`, `TimeoutException`, `ConnectError`/`NetworkError`) para métodos `GET` e para a exceção explícita `POST /users/{id}/questions/next` (desde a `D-26`, repetir apenas renova `served_at` em `served_questions`).
  - **Proibido** em `POST /users`, `PATCH /users/{id}`, `POST /users/{id}/answers`, `POST /users/{id}/mock-exams`, `POST /users/{id}/mock-exams/{mid}/submit` e em qualquer erro `4xx` (`404`, `409`, `422`).
- **Formato padronizado de erro:** `{"ok": False, "error": "<tipo>", "message": "<mensagem em pt-BR>", "status": <http ou null>}` (no `409` do `RF-31`, preserva `reason` e `shortages`).
- **Anti-vazamento operacional:** `sanitize_message` bloqueia URLs internas (`http://`, `https://`), headers e tracebacks antes de devolver a mensagem ao LLM.
- **Observabilidade:** `X-Request-ID` propagado a partir do `ContextVar` (`correlation_id_ctx`) ou gerado por UUID, registrado em log JSON estruturado.

## 4. Decisões relacionadas

- [ADR-0002](../adr/0002-mcp-como-camada-de-tools.md): MCP como camada de tools e camada anticorrupção.
- [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) e D-38: organização em camadas com `httpx` isolado em `infrastructure/`.
- D-10 (rota `submit` com `user_id`), D-26 (idempotência de `questions/next`), D-47 (`PATCH /users/{id}`), P-03 / Q-02 (timeout 1,5 s e 1 retry em leitura).
