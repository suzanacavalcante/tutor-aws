# LLD: agent-api

- **Status:** rascunho (em construção, issue a issue da Fase 3; fechamento na #35)
- **Data:** 2026-12-07
- **Bounded context:** Conversa (BC-02; ver [contextos-delimitados.md](../dominio/contextos-delimitados.md))
- **Requisitos atendidos até agora:** memória curta no Redis atrás da porta `ShortMemory`, vínculo `thread_id ↔ user_id`, estado da guarda A1, rascunho do simulado por `(user_id, mock_exam_id)` e política fail-closed (`DS-03`) (issue #29; RF-17 parcial, RF-29 parcial, RNF-11 parcial, RNF-21, RNF-22, RNF-24, D-27, D-34, D-44, D-48, INV-44, INV-59, INV-65); memória longa com Mem0 OSS + `pgvector` atrás da porta `LongMemory`, filtro anti-gabarito (`FN-02`), inicialização preguiçosa, degradação graciosa (`RNF-08`) e procedimento de manutenção/exclusão (`D-46`, `RNF-30`) (issue #30; RF-18 parcial, RNF-08, RNF-30, D-21, Q-05, INV-45); observabilidade opcional com Langfuse v2 (`langfuse==2.60.10`, `<3`), handler nulo sem chaves, eventos `guard_blocked` e `S2` (modo registro) e flush no shutdown (issue #31; RNF-08, RNF-18 parcial, ADR-0007, ADR-0013).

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
            LongDomain["long_memory.py<br/>filtro anti-gabarito (FN-02), prompt de extração, extract_fact_texts"]
        end

        subgraph App["application/ (sem redis/mem0/fastapi)"]
            Ports["ports.py<br/>Protocol Clock, ShortMemory, LongMemory"]
        end

        subgraph Infra["infrastructure/ (única camada com redis/mem0)"]
            RedisMem["redis_short_memory.py<br/>RedisShortMemory (redis:// e rediss://)"]
            FakeMem["in_memory_short_memory.py<br/>InMemoryShortMemory (fake com Clock)"]
            Mem0Adp["mem0_long_memory.py<br/>Mem0LongMemory (pgvector + fastembed + Ollama)"]
            FakeLong["in_memory_long_memory.py<br/>InMemoryLongMemory (fake por user_id)"]
        end
    end

    RedisMem -.implementa.-> Ports
    FakeMem -.implementa.-> Ports
    Mem0Adp -.implementa.-> Ports
    FakeLong -.implementa.-> Ports
    RedisMem --> Mem
    Mem0Adp --> LongDomain
    RedisMem --> Config
    Mem0Adp --> Config
    RedisMem --> Log
    Mem0Adp --> Log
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

## 3.1 Memória longa com Mem0 OSS + `pgvector` (issue #30, `ADR-0004`, `D-21`, `D-46`, `RNF-08`)

- **Isolamento de banco (`D-21`, `AM-19`):** a `agent-api` recebe **somente** `MEMORY_DATABASE_URL` apontando para o banco `memory` com o usuário `memory_app` (extensão `vector`), sem credencial para o banco `study`.
- **Provedores conferidos em `mem0ai==2.2.1`:**
  - `vector_store`: `pgvector` (`embedding_model_dims=384`)
  - `embedder`: `fastembed` (`BAAI/bge-small-en-v1.5`, 384 dimensões)
  - `llm`: `ollama` (padrão local, `DS-02`/`D-25`, com `ollama_base_url`; `aws_bedrock` também suportado na versão instalada)
- **Filtro anti-gabarito (`RF-18`, `FN-02`):** dupla camada (melhor esforço): `filter_messages_for_long_memory` descarta blocos de questão/alternativas e marcadores de gabarito antes de `add(...)`, e `CUSTOM_FACT_EXTRACTION_PROMPT` proíbe o extrator de gravar questões ou gabaritos.
- **Inicialização preguiçosa e degradação graciosa (`RNF-08`, `RNF-11`):** o cliente `Memory.from_config(...)` é criado sob demanda na 1ª operação; qualquer falha (download do modelo, timeout, Postgres fora) gera log JSON sem credenciais/URL e devolve `[]` / `False`, mantendo o chat operacional.
- **Procedimento de manutenção e exclusão (`D-46`, `AM-08`, `RNF-30`, conferido em `mem0ai==2.2.1`):**
  - Assinaturas verificadas em `mem0.Memory` (`mem0ai==2.2.1`):
    - `get_all(*, filters={"user_id": "<user_id>"}, top_k=20)` — lista fatos do aluno;
    - `delete(memory_id)` — remove um fato contaminado específico;
    - `delete_all(user_id="<user_id>")` — apaga toda a memória longa do aluno (`RNF-30`).
  - Execução via adaptador `Mem0LongMemory`:
    ```python
    from app.config import get_settings
    from app.infrastructure.mem0_long_memory import Mem0LongMemory

    mem = Mem0LongMemory(get_settings())
    fatos = mem.list_memories("user-id")          # lista com id e texto
    mem.delete_memory("memory-id-contaminado")    # apaga fato específico (D-46)
    mem.delete_all_memories("user-id")            # exclusão completa do aluno (RNF-30)
    ```
- **Validação manual fora dos testes automatizados (`RNF-28`, `Q-05`):**
  1. Com Postgres (`memory` + extensão `vector`) e Ollama ativos, executar `remember` com `"Confundo S3 com EBS"` e `"Minha prova é dia 20"`.
  2. Em conversa nova (outro `thread_id`, mesmo `user_id`), chamar `recall(user_id, "armazenamento S3 EBS e data da prova")` e conferir se os fatos em pt-BR são recuperados com qualidade aceitável (`Q-05`).

## 3.2 Observabilidade opcional com Langfuse v2 (issue #31, `ADR-0007`, `ADR-0013`, `RNF-08`, `RNF-18`)

- **SDK e ativação condicional:** `langfuse==2.60.10` (`<3`, conforme `ADR-0007` e `D-32`). Só ativa quando `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST` estão preenchidos; caso contrário, `create_observability()` retorna `NoOpObservability` (`enabled=False`, `build_langchain_callbacks -> []`).
- **Metadados e eventos de guarda:**
  - `session_id = thread_id`, `user_id = user_id`, `tags = ["model:<modelo>", "env:<ambiente>", ...]`.
  - `record_guard_blocked(...)` emite o evento **`guard_blocked`** quando a Guarda A2 descarta uma chamada de `submit_answer`.
  - `record_s2_event(...)` emite o evento **`s2_answer_leak_suspected`** em modo somente registro (`mode="log_only"`), sem bloquear a resposta.
- **Segurança e shutdown:** `sanitize_trace_metadata` remove chaves sensíveis e mascara padrões de API keys/senhas antes de enviar; qualquer falha do Langfuse vira log curto sem `LANGFUSE_SECRET_KEY` e nunca derruba o chat; `flush()` é chamado no shutdown dentro de `try/except`.
- **Como conferir os traces na UI do Langfuse v2 (validação manual com a stack no ar na Fase 6):**
  1. Subir a stack com `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST=http://langfuse:3000` configurados no `.env` local (serviço não exposto fora da máquina, `ADR-0007`).
  2. Abrir a UI local do Langfuse (`http://127.0.0.1:3000`), ir em **Sessions** (filtrar pelo `thread_id`) ou **Users** (filtrar pelo `user_id`).
  3. Abrir um trace de `/chat` e conferir: árvore de spans (chamadas às tools MCP, latência por nó, tokens de entrada/saída do LLM), tags (`model:...`, `env:...`) e, nos cenários de guarda/pressão, os eventos `guard_blocked` e `s2_answer_leak_suspected`.
  4. **Exclusão de dados (`RNF-30`, `D-43`):** para excluir os traces de um aluno, filtrar pelo `user_id` na UI/API local do Langfuse e remover os traces correspondentes.

## 4. Decisões relacionadas

- [ADR-0003](../adr/0003-redis-para-memoria-curta.md): Redis para memória curta e política de falha `DS-03`.
- [ADR-0004](../adr/0004-mem0-e-pgvector-para-memoria-longa.md): Mem0 OSS + `pgvector` + `fastembed` com degradação graciosa (`RNF-08`) e fonte da verdade na `study-api` (`D-15`).
- [ADR-0007](../adr/0007-observabilidade-com-langfuse.md): Langfuse v2 self-hosted (uso local/demo; gatilho obrigatório para v4 antes de exposição/AWS).
- [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) e `D-38`: Clean/Hexagonal em 4 pastas verificadas por AST (`tests/architecture/test_dependencies.py`).
- [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) e [ADR-0017](../adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md): guarda A1 por estado.
- [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md): rascunho do simulado no Redis com TTL por tipo.
