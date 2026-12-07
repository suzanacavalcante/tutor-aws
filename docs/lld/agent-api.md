# LLD: agent-api

- **Status:** rascunho (em construção, issue a issue da Fase 3; fechamento na #35)
- **Data:** 2026-12-07
- **Bounded context:** Conversa (BC-02; ver [contextos-delimitados.md](../dominio/contextos-delimitados.md))
- **Requisitos atendidos até agora:** memória curta no Redis atrás da porta `ShortMemory`, vínculo `thread_id ↔ user_id`, estado da guarda A1, rascunho do simulado por `(user_id, mock_exam_id)` e política fail-closed (`DS-03`) (issue #29; RF-17 parcial, RF-29 parcial, RNF-11 parcial, RNF-21, RNF-22, RNF-24, D-27, D-34, D-44, D-48, INV-44, INV-59, INV-65).

## 1. Responsabilidade do serviço

Orquestrar o Tutor AWS (LangGraph + LLM + cliente MCP + memórias curta e longa) na porta **8003**, sem acessar o banco de dados da `study-api` diretamente. O que o aluno conquistou mora exclusivamente no PostgreSQL da `study-api`; o Redis guarda apenas estado descartável de conversa e o rascunho do simulado em andamento (`ADR-0003`, `ADR-0014`).

## 2. Componentes e camadas (D-38, ADR-0008)

```mermaid
flowchart TB
    subgraph AgentAPI["agent-api (:8003)"]
        Config["config.py<br/>Settings (REDIS_URL redis/rediss, janela, TTLs)"]
        Log["logging.py<br/>JSON + correlation_id (sem URL/senha)"]

        subgraph Domain["domain/ (só stdlib)"]
            Mem["memory.py<br/>ChatMessage, ConversationState, MockExamDraft,<br/>trim_messages, calculate_draft_ttl_seconds, allowed_tools_for_state"]
        end

        subgraph App["application/ (sem redis/fastapi)"]
            Ports["ports.py<br/>Protocol Clock, ShortMemory"]
        end

        subgraph Infra["infrastructure/ (única camada com redis)"]
            RedisMem["redis_short_memory.py<br/>RedisShortMemory (redis:// e rediss://)"]
            FakeMem["in_memory_short_memory.py<br/>InMemoryShortMemory (fake com Clock)"]
        end
    end

    RedisMem -.implementa.-> Ports
    FakeMem -.implementa.-> Ports
    RedisMem --> Mem
    RedisMem --> Config
    RedisMem --> Log
```

## 3. Memória curta, guarda A1 e rascunho do simulado (issue #29)

- **Namespaces de chaves no Redis:**
  - `tutor:short_memory:messages:{thread_id}`: lista JSON de `ChatMessage` (`human`/`ai`), truncada na janela `SHORT_MEMORY_WINDOW` (padrão 10) com `RPUSH` + `LTRIM` + `EXPIRE SHORT_MEMORY_TTL` (padrão 24h) e limite `MAX_MESSAGE_CHARS` (4000).
  - `tutor:short_memory:owner:{thread_id}`: `user_id` dono da conversa (`SET NX EX`, `D-44`, `INV-65`). Vínculo único no modo cadastro; combinação divergente retorna `"mismatch"` (para `404` em `/chat` na `#34`).
  - `tutor:short_memory:state:{thread_id}`: JSON `{pending_question_id, active_mock_exam_id}` usado por `allowed_tools_for_state` (guarda **A1**, `ADR-0013` + `ADR-0017`).
  - `tutor:short_memory:mock_draft:{user_id}:{mock_exam_id}`: rascunho de respostas parciais isolado por `(user_id, mock_exam_id)` (`INV-59`: mesma `question_id` em completo e domínio abertos não colide) com TTL próprio (`ADR-0014`, `D-48`): **completo = 6300s (90 min + 15 min)**; **domínio = 604800s (7 dias)**.
- **Política de falha (`DS-03`, `Q-03`, `RNF-11`):**
  - Timeout curto (`REDIS_SOCKET_TIMEOUT_SECONDS=1.0`), `retry_on_timeout=False`.
  - Qualquer `RedisError`/`OSError` gera log estruturado **sem URL nem senha** (`RNF-03`) e nunca propaga exceção.
  - Em indisponibilidade (`available=False`): `allowed_tools_for_state` remove `next_questions`, `submit_answer` e `submit_mock_exam` (*fail-closed*), preservando conversa geral e ferramentas de leitura/perfil.
- **TLS na AWS (`D-34`):** `Settings.redis_url` aceita `redis://` e `rediss://` e recusa outros esquemas.

## 4. Decisões relacionadas

- [ADR-0003](../adr/0003-redis-para-memoria-curta.md): Redis para memória curta e política de falha `DS-03`.
- [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) e `D-38`: Clean/Hexagonal em 4 pastas verificadas por AST (`tests/architecture/test_dependencies.py`).
- [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) e [ADR-0017](../adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md): guarda A1 por estado.
- [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md): rascunho do simulado no Redis com TTL por tipo.
