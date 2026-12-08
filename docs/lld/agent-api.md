# LLD: agent-api

- **Status:** rascunho (em construção, issue a issue da Fase 3; fechamento na #35)
- **Data:** 2026-12-07
- **Bounded context:** Conversa (BC-02; ver [contextos-delimitados.md](../dominio/contextos-delimitados.md))
- **Requisitos atendidos até agora:** memória curta no Redis atrás da porta `ShortMemory`, vínculo `thread_id ↔ user_id`, estado da guarda A1, rascunho do simulado por `(user_id, mock_exam_id)` e política fail-closed (`DS-03`) (issue #29; RF-17 parcial, RF-29 parcial, RNF-11 parcial, RNF-21, RNF-22, RNF-24, D-27, D-34, D-44, D-48, INV-44, INV-59, INV-65); memória longa com Mem0 OSS + `pgvector` atrás da porta `LongMemory`, filtro anti-gabarito (`FN-02`), inicialização preguiçosa, degradação graciosa (`RNF-08`) e procedimento de manutenção/exclusão (`D-46`, `RNF-30`) (issue #30; RF-18 parcial, RNF-08, RNF-30, D-21, Q-05, INV-45).

## 1. Responsabilidade do serviço

Orquestrar o Tutor AWS (LangGraph + LLM + cliente MCP + memórias curta e longa) na porta **8000**, sem acessar o banco de dados da `study-api` diretamente. O que o aluno conquistou mora exclusivamente no PostgreSQL da `study-api`; o Redis guarda apenas estado descartável de conversa e o rascunho do simulado em andamento (`ADR-0003`, `ADR-0014`).

## 2. Componentes e camadas (D-38, ADR-0008)

```mermaid
flowchart TB
    subgraph AgentAPI["agent-api (:8000)"]
        Config["config.py<br/>Settings (REDIS_URL redis/rediss, janela, TTLs, limites)"]
        Log["logging.py<br/>JSON + correlation_id (sem URL/senha)"]

        subgraph Domain["domain/ (só stdlib)"]
            Mem["memory.py<br/>ChatMessage, ConversationState, MockExamDraft,<br/>trim_messages, calculate_draft_ttl_seconds, allowed_tools_for_state"]
            LongDomain["long_memory.py<br/>filtro anti-gabarito (FN-02), prompt de extração, extract_fact_texts"]
        end

        subgraph App["application/ (só stdlib e domain)"]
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
    FakeMem --> Mem
    Ports --> Mem
```

## 3. Memória curta, guarda A1 e rascunho do simulado (issue #29)

- **Namespaces de chaves no Redis:**
  - `tutor:short_memory:messages:{thread_id}`: lista JSON de `ChatMessage` (`human`/`ai`), mantida na janela `SHORT_MEMORY_WINDOW` (padrão 10) com `RPUSH` + `LTRIM` + `EXPIRE SHORT_MEMORY_TTL` (padrão 24h).
  - `tutor:short_memory:owner:{thread_id}`: `user_id` dono da conversa (`D-44`, `INV-65`).
  - `tutor:short_memory:state:{thread_id}`: JSON `{pending_question_id, active_mock_exam_id}` usado por `allowed_tools_for_state` (guarda **A1**, `ADR-0013` + `ADR-0017`).
  - `tutor:short_memory:mock_draft:{user_id}:{mock_exam_id}`: hash com o cabeçalho (`user_id`, `mock_exam_id`, `kind`, `deadline_at`) e um campo `answer:{question_id}` por resposta, isolado por `(user_id, mock_exam_id)` (`INV-59`).
- **Limites de tamanho:** `MAX_MESSAGE_CHARS` = **2000** para a mensagem do aluno (`P-04`); `MAX_AI_MESSAGE_CHARS` = 4000 para a resposta do Tutor. O segundo é **premissa** da #29: a resposta (enunciado, alternativas, explicação) não é entrada do usuário e passa de 2000 com frequência. A memória curta apenas trunca; rejeitar a mensagem acima do limite (`RNF-04`) é da #34.
- **Vínculo da conversa (`INV-65`):**
  - Só `bind_thread_owner` cria dono (`SET NX EX`, uma única vez); repetido pelo próprio dono, responde `"ok"` e renova o TTL. `verify_thread_owner(thread_id, user_id | None)` **apenas lê**, sem gravar nem renovar TTL.
  - `save` renova no mesmo `MULTI` o histórico, o dono e o estado; `set_state` estende o dono. O dono nunca expira antes do que protege.
  - **Contrato para a #34** (`thread_id` recebido do cliente passa por `verify_thread_owner`):

    | Retorno | Com `user_id` | Sem `user_id` (cadastro, `D-01`) |
    |---|---|---|
    | `"ok"` | segue | não ocorre |
    | `"unowned"` (sem dono, inexistente ou expirado) | `404` | segue |
    | `"mismatch"` | `404` | `404` (a thread tem dono) |
    | `"unavailable"` | falha fechada (`DS-03`): sem histórico | idem |

  - `bind_thread_owner` só é chamado para `thread_id` recém-gerado pelo servidor ou, no cadastro, logo após `create_user`.
- **TTL do estado e do dono:** `SHORT_MEMORY_TTL`; com `active_mock_exam_id`, o maior entre ele, o TTL do rascunho de domínio e 6300s, para `submit_mock_exam` não sair da lista com o rascunho vivo. Os prolongamentos usam `EXPIRE ... GT` (nunca encurtam), o que **exige Redis 7.0 ou superior** (vale para o Compose e o ElastiCache).
- **Rascunho do simulado (`ADR-0014`, `D-48`):**
  - TTL do completo = `deadline_at + 900 - agora` (prazo obrigatório e com fuso); passado esse instante, a escrita é recusada. Domínio: `MOCK_EXAM_DOMAIN_DRAFT_TTL_SECONDS` (7 dias).
  - `save_mock_draft` cria o rascunho no início do simulado; cada resposta usa `save_answer`, que grava só o campo da questão (`HSET`), sem perder as demais.
  - `load_mock_draft`: `(True, None)` é "não existe"; `(False, None)` é Redis fora **ou** rascunho ilegível ou com ids divergentes (log sem conteúdo). Nos dois casos de `False`, não enviar o simulado.
- **Política de falha (`DS-03`, `Q-03`, `RNF-11`):**
  - Timeout curto (`REDIS_SOCKET_TIMEOUT_SECONDS=1.0`), `retry_on_timeout=False`.
  - `RedisError`, `OSError`, `UnicodeDecodeError` e `RecursionError` viram "indisponível", com log só do tipo do erro (`RNF-03`); nada propaga. Erro de configuração não imprime o valor recebido (`hide_input_in_errors`).
  - Em indisponibilidade (`available=False`): `allowed_tools_for_state` remove `next_questions`, `submit_answer` e `submit_mock_exam` (*fail-closed*), preservando conversa geral e ferramentas de leitura/perfil.
- **TLS na AWS (`D-34`):** `Settings.redis_url` aceita `redis://` e `rediss://` e recusa outros esquemas.

### 3.1 Pendências para as próximas issues

| Pendência | Onde resolver |
|---|---|
| `REDIS_UNAVAILABLE_MOCK_NOTICE` está definido e ainda não é mostrado ao aluno: exibir quando `load_mock_draft` devolver `available=False` (`D-48`). | #33 (resposta do Tutor) e #34 (envio) |
| A porta não lista rascunhos completos com prazo vencido, necessário à tarefa de 30 s do `ADR-0014` (por exemplo, um índice `ZSET` por `deadline_at`). O rascunho expira 15 min após o prazo. | #34 |
| Chamar `bind`/`verify` conforme a tabela do contrato do vínculo acima. | #34 |
| Redis 7.0 ou superior: imagem `redis:7+` no Compose (#44) e ElastiCache 7.x ou Valkey na AWS (#65); a suíte não detectaria um Redis 6. | #44, #65 |
| Redis real (atomicidade, expiração, `OOM`/`READONLY`) e handshake TLS válido não verificados. | Fase 6 |

## 4. Memória longa com Mem0 OSS + `pgvector` (issue #30, `ADR-0004`, `D-21`, `D-46`, `RNF-08`)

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

## 5. Decisões relacionadas

- [ADR-0003](../adr/0003-redis-para-memoria-curta.md): Redis para memória curta e política de falha `DS-03`.
- [ADR-0004](../adr/0004-mem0-e-pgvector-para-memoria-longa.md): Mem0 OSS + `pgvector` + `fastembed` com degradação graciosa (`RNF-08`) e fonte da verdade na `study-api` (`D-15`).
- [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) e `D-38`: Clean/Hexagonal em 4 pastas verificadas por AST (`tests/architecture/test_dependencies.py`).
- [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) e [ADR-0017](../adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md): guarda A1 por estado.
- [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md): rascunho do simulado no Redis com TTL por tipo.
