# LLD: agent-api

- **Status:** Fase 3 implementada (issue #35), aguardando aprovação de quem responde pelo projeto; as premissas das seções 7.4 e 8.4 não estão aprovadas.
- **Data:** 2026-12-08
- **Bounded context:** Conversa (BC-02; ver [contextos-delimitados.md](../dominio/contextos-delimitados.md))
- **Requisitos atendidos até agora:** memória curta no Redis atrás da porta `ShortMemory`, vínculo `thread_id ↔ user_id`, estado da guarda A1, rascunho do simulado por `(user_id, mock_exam_id)` e política fail-closed (`DS-03`) (issue #29; RF-17 parcial, RF-29 parcial, RNF-11 parcial, RNF-21, RNF-22, RNF-24, D-27, D-34, D-44, D-48, INV-44, INV-59, INV-65); memória longa com Mem0 OSS + `pgvector` atrás da porta `LongMemory`, filtro anti-gabarito (`FN-02`), inicialização preguiçosa, degradação graciosa (`RNF-08`) e procedimento de manutenção/exclusão (`D-46`, `RNF-30`) (issue #30; RF-18 parcial, RNF-08, RNF-30, D-21, Q-05, INV-45); observabilidade opcional com Langfuse v2 (`langfuse==2.60.10`, `<3`), handler nulo sem chaves, um trace por turno, eventos `guard_blocked` e `S2` (modo registro) no trace e no log, mascaramento do que sai pela rede e `flush`/`shutdown` com prazo (issue #31; RNF-08, RNF-18 parcial, ADR-0007, ADR-0013); carga não bloqueante das tools MCP via `langchain-mcp-adapters` (`streamable_http`) com retry/backoff, `tools_loaded` no `/health`, `503` em `/chat` e `GET /progress/{user_id}` enquanto não carregado, chamada direta fora do laço do LLM (`get_progress`, `submit_mock_exam`) e recarga *single-flight* no primeiro uso com falha de transporte, repetindo só leituras (issue #32; RNF-10 parcial, RNF-19 parcial, D-20, ADR-0012, ADR-0014); grafo LangGraph `StateGraph` de 3 nós (`recall → agent → remember`), porta `LLMProvider` com adaptador Ollama local sem thinking (`DS-02`, `D-25`), guardas A1/A2/S2 (`ADR-0013`, `ADR-0017`), envio de simulado montado pelo código (`ADR-0014`), modo cadastro (`D-01`, `INV-58`) e system prompt versionado em pt-BR (`v1.2.0`) (issue #33; RF-15 parcial, RF-16 parcial, RF-31/RF-32/RF-35/RN-10 no prompt, RNF-02/RNF-05 parciais, INV-45/46/47/49/58); endpoints HTTP (`/chat`, `/history/{thread_id}`, `/progress/{user_id}`, `/health`), vínculo único do `thread_id` no modo cadastro (`INV-65`), `remember` em segundo plano, tarefa periódica de 30 s (`ZSET` + `Clock` injetável) enviando simulados completos vencidos (`ADR-0014`, `D-49`), CORS explícito e erros padronizados `404`/`422`/`502`/`503` (issue #34; RF-15, RF-17, RF-20 parcial, RF-29 parcial, RNF-04, RNF-12 parcial, RNF-19 parcial, INV-48/58/65).

## 1. Responsabilidade do serviço

Orquestrar o Tutor AWS (LangGraph + LLM + cliente MCP + memórias curta e longa) na porta **8000**, sem acessar o banco de dados da `study-api` diretamente. O que o aluno conquistou mora exclusivamente no PostgreSQL da `study-api`; o Redis guarda apenas estado descartável de conversa e o rascunho do simulado em andamento (`ADR-0003`, `ADR-0014`).

## 2. Componentes e camadas (D-38, ADR-0008)

```mermaid
flowchart TB
    subgraph AgentAPI["agent-api (:8000)"]
        Config["config.py<br/>Settings (REDIS_URL redis/rediss, janela, TTLs, limites, Langfuse)"]
        Log["logging.py<br/>JSON + correlation_id (sem URL/senha)"]

        subgraph Domain["domain/ (só stdlib)"]
            Mem["memory.py<br/>ChatMessage, ConversationState, MockExamDraft,<br/>trim_messages, calculate_draft_ttl_seconds, allowed_tools_for_state"]
            LongDomain["long_memory.py<br/>filtro anti-gabarito (FN-02), prompt de extração, extract_fact_texts"]
            ObsDomain["observability.py<br/>TraceContext, motivos fechados, campos dos eventos, mascaramento"]
            Rules["guards.py, mock_flow.py, prompt.py, text.py<br/>guardas, simulado e system prompt"]
            McpDomain["mcp.py<br/>MCPServerStatus, exceções MCP, backoff exponencial, parse_mcp_tool_result"]
        end

        subgraph App["application/ (só stdlib e domain)"]
            Ports["ports.py<br/>Protocol Clock, ShortMemory, LongMemory, Observability, MCPToolProvider, LLMProvider"]
            Graph["tutor_graph.py<br/>TutorGraph (recall, agent, remember)"]
            Auto["autosubmit.py<br/>worker de 30 s e acerto do estado do chat"]
            Locks["keyed_locks.py<br/>trava por thread_id"]
        end

        subgraph Infra["infrastructure/ (única camada com redis/mem0/langfuse/mcp)"]
            RedisMem["redis_short_memory.py<br/>RedisShortMemory (redis:// e rediss://)"]
            FakeMem["in_memory_short_memory.py<br/>InMemoryShortMemory (fake com Clock)"]
            Mem0Adp["mem0_long_memory.py<br/>Mem0LongMemory (pgvector + fastembed + Ollama)"]
            FakeLong["in_memory_long_memory.py<br/>InMemoryLongMemory (fake por user_id)"]
            Obs["langfuse_observability.py<br/>NoOpObservability, LangfuseObservability"]
            ObsHttp["langfuse_transport.py<br/>saneia a ingestão"]
            McpAdp["mcp_client.py<br/>MCPToolManager (langchain-mcp-adapters streamable_http)"]
            Llm["ollama_llm.py<br/>OllamaLLMProvider"]
            Clk["clock.py<br/>SystemClock"]
            Guard["dependency_guard.py<br/>bloqueia funções do LangChain e LangGraph com aviso"]
        end

        subgraph Api["api/ (FastAPI)"]
            ApiApp["app.py<br/>lifespan, /chat, /history, /progress, /health"]
            Schemas["schemas.py<br/>validação da entrada"]
            Errors["errors.py<br/>422 padronizado"]
            Middleware["middleware.py<br/>X-Request-ID"]
        end

        Main["main.py<br/>entrypoint create_asgi_app"]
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
    Obs -.implementa.-> Ports
    Obs --> ObsDomain
    Obs --> ObsHttp
    ObsHttp --> ObsDomain
    Obs --> Config
    Ports --> ObsDomain
    McpAdp -.implementa.-> Ports
    McpAdp --> McpDomain
    McpAdp --> Config
    Ports --> McpDomain
    ApiApp --> Ports
    ApiApp --> McpAdp
    Main --> ApiApp
    ApiApp --> Schemas
    ApiApp --> Errors
    ApiApp --> Middleware
    Middleware --> Log
    ApiApp --> Graph
    ApiApp --> Auto
    ApiApp --> Locks
    Graph --> Ports
    Graph --> Rules
    Auto --> Ports
    Auto --> Rules
    Llm -.implementa.-> Ports
    Clk -.implementa.-> Ports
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
  - **Contrato do vínculo**, aplicado no `/chat` (8.2): o `thread_id` recebido do cliente passa por `verify_thread_owner`.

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
| Redis 7.0 ou superior: imagem `redis:7+` no Compose (#44) e ElastiCache 7.x ou Valkey na AWS (#65); a suíte não detectaria um Redis 6. | #44, #65 |
| Redis real (atomicidade, expiração, `OOM`/`READONLY`) e handshake TLS válido não verificados. | Fase 6 |

## 4. Memória longa com Mem0 OSS + `pgvector` (issue #30, `ADR-0004`, `D-21`, `D-46`, `RNF-08`)

- **Isolamento de banco (`D-21`, `AM-19`):** a `agent-api` recebe **somente** `MEMORY_DATABASE_URL`, do banco `memory` com o usuário `memory_app` (extensão `vector`), sem credencial para o banco `study`. A URL é entregue inteira ao `pgvector` (`connection_string`): senha com `%XX` e `?sslmode=require` (`D-34`) chegam ao libpq como escritos.
- **Isolamento por aluno (`INV-45`):** as operações por usuário só aceitam `user_id` no formato `[A-Za-z0-9][A-Za-z0-9_-]{0,127}` (os ids da `study-api` são UUID). Isso recusa `*`, que no Mem0 é curinga e leria ou apagaria todos os alunos.

### 4.1 Dependências e provedores

O `mem0ai` não declara os provedores usados; sem eles `Memory.from_config` falha com `ImportError`, a degradação engole o erro e a memória nunca inicializa. Fixados no `pyproject.toml`: `mem0ai==2.2.1`, `fastembed==0.9.1`, `psycopg[binary,pool]==3.3.9`, `psycopg-pool==3.3.3`, `ollama==0.6.5`. Um teste de smoke executa o `from_config` real com os três provedores.

| Papel | Provedor | Configuração |
|---|---|---|
| `vector_store` | `pgvector` | `embedding_model_dims=384` |
| `embedder` | `fastembed` | `BAAI/bge-small-en-v1.5` (384); baixado do Hugging Face na 1ª inicialização (cache em `FASTEMBED_CACHE_PATH`) |
| `llm` | `ollama` | `DS-02`/`D-25`, `OLLAMA_BASE_URL`. `aws_bedrock` existe no Mem0, mas **exige `boto3`, que não está nas dependências**, e não recebe o timeout abaixo |

### 4.2 Privacidade (`RNF-03`, `RNF-30`, `D-43`)

- **Telemetria desligada:** o adaptador força `MEM0_TELEMETRY=False` antes do `import mem0` (o padrão envia eventos ao PostHog e cria a coleção `mem0migrations`).
- **Histórico em memória:** `history_db_path=":memory:"`. O padrão `~/.mem0/history.db` guarda falas e fatos que o `delete_all` não apaga. O que fica em RAM (histórico de operações e até 10 falas por aluno, usadas como contexto da próxima extração) **só some quando o processo reinicia**: a exclusão de um aluno segue a ordem da seção 4.5, que começa reiniciando a `agent-api`.
- **O que sai para o LLM extrator:** só as falas do aluno aprovadas pelo filtro (cortadas em 2000 caracteres), até 10 falas anteriores dele e os fatos já gravados parecidos. Com Ollama fica na máquina; com Bedrock, **sai da máquina** (provedor de nuvem, `D-31`).
- **Logs:** o adaptador registra só `operation` e `error_type`; os loggers `mem0` e `psycopg` (inclusive `psycopg.pool`) ficam silenciados, porque registram a mensagem da exceção e às vezes texto do aluno.

### 4.3 Filtro anti-gabarito (`RF-18`, `FN-02`, melhor esforço)

1. **Só mensagens `human`** seguem para o `add`; respostas do Tutor nunca são enviadas.
2. `contains_question_or_answer_key` normaliza o texto (NFKC, sem acento, markdown e aspas) e descarta blocos de alternativas (duas ou mais, nos formatos `A)`, `(A)`, `A.`, `A:`, `A -`), JSON de questão e marcadores (`correct_keys`/`correctKeys`, `why_wrong`/`whyWrong`, gabarito, resposta, alternativa ou opção (no plural e com "correta"/"certa") seguidos de letra, "a correta é a B", "resposta correta é", gabarito numerado como "1-B, 2-C"). Vale também para os fatos devolvidos pelo `recall`.
3. `custom_instructions` (configuração) e `prompt=` (no `add`) instruem o extrator a não gravar questões nem gabaritos.

É heurística: um gabarito escrito em prosa livre pelo aluno passa.

### 4.4 Inicialização, prazos e degradação (`RNF-08`, `RNF-11`)

- O cliente é criado sob demanda, com lock (chamadas concorrentes esperam o init em andamento, dentro do prazo). Se falhar, há nova tentativa após `LONG_MEMORY_INIT_RETRY_SECONDS`.
- Cada operação roda em thread daemon com prazo; falha ou estouro devolve `[]` / `False`. Em `list_memories`, devolve `None` (não confirmado: também sem vaga, memória desligada ou `user_id` inválido); `[]` é só vazio confirmado.

| Variável | Padrão | Vale para |
|---|---|---|
| `LONG_MEMORY_TIMEOUT_SECONDS` | 3 | `recall`, `list_memories` |
| `LONG_MEMORY_WRITE_TIMEOUT_SECONDS` | 10 | `remember`, `delete_memory`, `delete_all_memories` |
| `LONG_MEMORY_LLM_TIMEOUT_SECONDS` | 30 | cliente HTTP do Ollama |
| `LONG_MEMORY_INIT_RETRY_SECONDS` | 30 | intervalo entre tentativas de init |

- No máximo **4 leituras e 2 escritas** em andamento por instância; acima disso a chamada degrada na hora, sem fila, para não acumular threads penduradas.
- `False` por prazo significa **não confirmado**: a thread continua e a escrita ainda pode ser concluída. Num `delete`, conferir com `list_memories` e repetir.
- A thread é daemon: se o processo terminar (o script de manutenção é um processo próprio), a escrita em andamento é interrompida e um `delete_all` pode ficar parcial.
- A 1ª chamada pode estourar o prazo enquanto o modelo é baixado e carregado; o init continua e as seguintes o aproveitam.
- Um Postgres que para de responder libera a vaga pelo timeout do pool (30 s). Uma conexão já aberta que trava na rede pode segurar a vaga até o timeout do TCP.

### 4.5 Manutenção e exclusão (`D-46`, `AM-08`, `RNF-30`)

- Assinaturas conferidas em `mem0.Memory` (`mem0ai==2.2.1`):
  - `get_all(*, filters={"user_id": ...}, top_k=...)`: o padrão do Mem0 é 20; o adaptador pede `top_k=10000` para que nenhum fato contaminado fique invisível;
  - `delete(memory_id)`: remove um fato; **não confere o dono**;
  - `delete_all(user_id=...)`: apaga a memória longa do aluno.
- Quem opera executa um script, que é **um processo próprio**, não a `agent-api` (`delete_memory` **não é exposto por HTTP**). A `agent-api` em execução pode ter um `remember` em andamento, que regravaria fatos depois da exclusão. Ordem para excluir um aluno:
  1. Reiniciar a `agent-api` sem tráfego do aluno e mantê-lo sem tráfego até o fim (encerra escritas em andamento e apaga o histórico em RAM).
  2. Rodar o script abaixo com `LONG_MEMORY_WRITE_TIMEOUT_SECONDS=120`.
  3. Exigir `True` do `delete_all_memories`: com `False`, o processo não pode terminar como sucesso, porque a exclusão pode estar parcial.
  4. Conferir lista vazia **confirmada** (`== []`; `None` não confirma nada).
  5. Se o passo 3 ou o 4 falhar, repetir o script.

  ```python
  # LONG_MEMORY_WRITE_TIMEOUT_SECONDS=120 python excluir_aluno.py
  from app.config import get_settings
  from app.infrastructure.mem0_long_memory import Mem0LongMemory

  mem = Mem0LongMemory(get_settings())
  if not mem.delete_all_memories("user-id"):    # exclusão completa do aluno (RNF-30)
      raise SystemExit("exclusão não confirmada: repetir")
  if mem.list_memories("user-id") != []:        # None = não confirmado
      raise SystemExit("lista vazia não confirmada: repetir")
  ```

- Para um fato contaminado (`D-46`): `list_memories` devolve id e texto, e `delete_memory("memory-id")` apaga só ele. Num processo novo a 1ª chamada inclui a inicialização: com `None`, repetir ou aumentar `LONG_MEMORY_TIMEOUT_SECONDS` (máximo 30).

### 4.6 Pendências e validação manual

| Pendência | Onde resolver |
|---|---|
| Nunca expor `delete_memory` por HTTP (não confere o dono). | Regra permanente; nenhuma rota o expõe |
| Medir o recall em pt-BR (`Q-05`): com Postgres (`memory` + `vector`) e Ollama ativos, `remember` de "Confundo S3 com EBS" e "Minha prova é dia 20"; em conversa nova (outro `thread_id`, mesmo `user_id`), `recall(user_id, "armazenamento S3 EBS e data da prova")` (`RNF-28`). | validação manual |
| Postgres/pgvector e extração real pelo Ollama não verificados; conferir que `memory_app` encontra a extensão `vector` já criada. | #44, Fase 6 |

## 5. Observabilidade opcional com Langfuse v2 (issue #31, `ADR-0007`, `ADR-0013`, `RNF-08`, `RNF-18`)

O grafo (7) usa os callbacks e registra os eventos de guarda; a aplicação cria o adaptador na subida, informa `enabled` no `/health` e chama `shutdown()` no encerramento.

### 5.1 Dependências e ativação

- `langfuse==2.60.10` (`<3`, `ADR-0007`, `D-32`) e `langchain==0.3.30`: o `langfuse.callback` do SDK v2 importa o pacote `langchain`; sem ele (ou com a 1.x) o import falha e nenhuma conversa gera trace. **Isso prende a #33 à linha 0.3** de `langchain`/`langchain-core` e às versões compatíveis de LangGraph e integrações. `httpx==0.29.0` é fixado porque o adaptador o importa. Os avisos de vulnerabilidade dessa linha estão em 5.7.
- Liga só com `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (`SecretStr`) e `LANGFUSE_HOST` preenchidos. Sem eles, `create_observability()` devolve `NoOpObservability`: `enabled=False`, callbacks `[]`, nada sai pela rede; os eventos de guarda continuam no log.

| Variável | Padrão | Vale para |
|---|---|---|
| `LANGFUSE_TIMEOUT_SECONDS` | 3 | cada requisição de envio (1 tentativa) |
| `LANGFUSE_SHUTDOWN_TIMEOUT_SECONDS` | 3 | espera de `flush()` e de `shutdown()` |
| `LANGFUSE_MAX_QUEUE_SIZE` | 1000 | eventos na fila de envio; cheia, o SDK descarta |
| `APP_ENV`, `LLM_MODEL` | `local`, `qwen3:8b` | tags `env:` e `model:` |

### 5.2 Um cliente, um trace por turno, eventos de guarda

- Um único `Langfuse`, criado no `__init__` do adaptador. Se a criação falhar, `enabled=False` e o chat segue.
- Quem chama cria **um `TraceContext` por turno** (`thread_id`, `user_id`, `trace_id` gerado) e o usa em `build_langchain_callbacks` e nos eventos: tudo cai no mesmo trace, com `session_id = thread_id`, `user_id` e tags. O handler vem de `client.trace(...).get_langchain_handler(update_parent=True)`; o nome do trace passa a ser o do runnable raiz.
- Eventos, com **lista fechada de campos** (não há metadata livre):

| Evento | Campos | `reason` |
|---|---|---|
| `guard_blocked` | `tool_name`, `reason`, `question_id` (opcional) | `choice_not_in_last_message`, `question_not_pending`, `user_not_from_session`, `repeated_call` (os 4 testes da A2) |
| `s2_answer_leak_suspected` | `reason`, `mode="log_only"`, `question_id` (opcional) | `answer_key_asserted` |

- `reason` fora da lista vira `unknown`; `tool_name` fora do formato vira `invalid`; `question_id` fora do formato de id, ou com cara de segredo, é omitido.
- Os dois adaptadores registram os eventos no log JSON (`agent_api.observability`, nível `WARNING`) com os mesmos campos mais `thread_id` e `trace_id`, sem `user_id` (system design, seção 10).

### 5.3 Higiene dos dados (`AM-16`, `RNF-03`, `FN-01`)

- O texto das conversas **vai** ao Langfuse. O que se mascara: credencial em URL (inclusive `redis://:senha@`), `Bearer`, `Authorization: Basic`, chaves `sk-`/`pk-lf-`/`AKIA`/`ASIA`, JWT, `password=`/`token=` e afins; valores de chaves sensíveis (`secret`, `password`, `authorization`, `*token` no singular, `correct_keys`, `why_wrong` e variações), também dentro de JSON em texto (texto que não é JSON e traz `correct_keys` ou `why_wrong` como campo é mascarado inteiro). `input_tokens` e `total_tokens` são preservados.
- Dois pontos aplicam a mesma função: `mask=` do cliente (o SDK só o aplica a `input` e `output`) e o transporte HTTP (`langfuse_transport.py`), que reescreve o corpo da ingestão, incluindo `metadata`, `statusMessage` (texto de exceções) e `tags`; `metadata` e `statusMessage` são cortados em 500 caracteres. Se o saneamento falhar, o lote é descartado.
- Os logs do próprio SDK são trocados por uma linha `langfuse sdk warning` sem mensagem, e não propagam: eles citam o payload (com `LANGFUSE_DEBUG`) e a resposta do servidor.
- **É heurística:** segredo em formato não listado, ou gabarito escrito em prosa (inclusive a explicação dada depois da resposta), vai para o trace.

### 5.4 Prazos e degradação (`RNF-08`, `RNF-11`)

- Nenhum método da porta propaga exceção; o envio é em segundo plano, em threads do SDK.
- `True` em `record_*` significa entregue ao SDK, não recebido pelo servidor (fila cheia ou servidor fora descartam). `True` em `flush()` significa fila esvaziada, não aceita pelo servidor.
- `flush()` e `shutdown()` rodam em thread daemon com prazo e devolvem `False` no estouro. Sem `shutdown()` explícito, o adaptador o chama no `atexit`, também com prazo; o `atexit` sem prazo do SDK é removido.
- O SDK não expõe o tamanho da fila nem a remoção do `atexit`: o adaptador usa internos da 2.60.10. Ao atualizar o SDK, os testes com o SDK real precisam passar.
- O cliente HTTP do envio ignora `HTTP_PROXY`/`HTTPS_PROXY` (o servidor é local).

### 5.5 Pendências

| Pendência | Onde resolver |
|---|---|
| Validar na UI do servidor v2 (`2.95.11`): a compatibilidade SDK v2 e servidor v2 não está confirmada (`ADR-0007`); API de exclusão (`RNF-30`). | Fase 6, #44 |
| ~~Desligar a telemetria do **servidor** Langfuse no Compose~~ **Feito na #44** (`TELEMETRY_ENABLED=false` no serviço `langfuse` 2.95.11; o `/api/public/health` responde `OK`). O nome da variável foi aceito pela imagem, mas não conferi o efeito (nenhum tráfego de saída foi medido). | #44 |
| Python 3.12 não testado (os testes rodaram em 3.13). | Fase 6 |

### 5.6 Como conferir os traces na UI (validação manual, Fase 6)

1. Subir a stack com `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST=http://langfuse:3000` no `.env` local (serviço não exposto fora da máquina, `ADR-0007`).
2. Abrir a UI local (`http://127.0.0.1:3000`), em **Sessions** (pelo `thread_id`) ou **Users** (pelo `user_id`).
3. Abrir o trace de um turno e conferir spans (tools MCP, latência por nó), tokens de entrada e saída, tags e, nos cenários de guarda, os eventos `guard_blocked` e `s2_answer_leak_suspected` no mesmo trace.
4. **Exclusão (`RNF-30`, `D-43`):** filtrar pelo `user_id` na UI ou API local e remover os traces.

### 5.7 Funções do LangChain bloqueadas

A linha 0.3 tem 4 avisos no `pip-audit`, aceitos por quem responde pelo projeto em 2026-12-08 ([débito técnico](../debito-tecnico.md)), com as funções afetadas bloqueadas:

| Aviso | Bloqueado em execução (`dependency_guard.py`) | O que o aviso e o código instalado mostram |
|---|---|---|
| `PYSEC-2026-77` | `HTMLHeaderTextSplitter.split_text_from_url` | Busca a URL seguindo redirecionamentos (SSRF). |
| `PYSEC-2026-2193` | `load_prompt`, `load_prompt_from_config` e os leitores de arquivo de `langchain_core.prompts.loading` | A 0.3.86 já recusa por padrão caminho absoluto e `..`; o bloqueio vale mesmo assim. |
| `PYSEC-2026-2192` | `load_chain`, `load_chain_from_config`, `load_agent`, `load_agent_from_config` | O aviso não nomeia funções. A correção publicada mexe em middlewares que não existem aqui (`langchain.agents.middleware`, da 1.x, e `langchain_anthropic.middleware`); os carregadores foram bloqueados porque o texto do aviso os cita. |
| `PYSEC-2026-2562` | `BaseChatOpenAI.get_num_tokens_from_messages` e `_url_to_size` | Baixa a URL de imagem para contar tokens (SSRF). `langchain-openai` não é dependência; o bloqueio vale se for instalado. |

- O bloqueio é instalado por `app/__init__.py`. Não importa o LangChain: ajusta cada módulo quando ele é carregado (ou se já estiver). Pacote ausente não é erro.
- `tests/architecture/test_blocked_apis.py` falha se `app/` importar ou chamar essas funções, `langchain_openai` ou os middlewares acima.
- Os limites estão no débito técnico: é defesa contra uso acidental, não sandbox.

## 6. Carga das tools MCP com retry no startup e chamadas fora do laço do LLM (issue #32, `ADR-0012`, `ADR-0014`, `RNF-10`)

### 6.1 Viabilidade verificada com `langchain-mcp-adapters`
A incerteza registrada nos ADRs 0012 e 0014 foi verificada empiricamente com `langchain-mcp-adapters==0.1.14` + `mcp==1.30.0` (compatíveis com a linha `langchain==0.3.30` / `langchain-core==0.3.86` fixada pela #31):
- `MultiServerMCPClient` com transporte `streamable_http` conecta ao `MCP_SERVER_URL` e devolve `StructuredTool`s cuja execução abre uma sessão `ClientSession` nova por chamada.
- Por isso, a **mesma** abstração (`MCPToolManager`, atrás da porta `MCPToolProvider`) atende os dois caminhos sem cliente HTTP paralelo:
  1. **Dentro do laço do LLM:** `get_tools()` entrega a lista de tools ao grafo LangGraph (#33).
  2. **Fora do laço do LLM:** `call_tool(tool_name, arguments)` chama `await tool.ainvoke(arguments)` diretamente e converte o JSON retornado em `dict` (`parse_mcp_tool_result`), atendendo `GET /progress/{user_id}` (`get_progress`, `ADR-0012`; o dicionário, inclusive o `study_plan` da #133 / `ADR-0018`, é repassado sem alteração) e o envio manual/automático de simulado (`submit_mock_exam`, `ADR-0014`).

### 6.2 Startup não bloqueante, backoff e prontidão (`tools_loaded`)
- O `lifespan` do FastAPI chama `mcp_tools.start()`, que agenda uma `asyncio.Task` em segundo plano e libera a API imediatamente. No encerramento, `await mcp_tools.stop()` cancela a tarefa sem deixar corrotinas pendentes.
- Falhas na carga aplicam **backoff exponencial com teto** (`MCP_STARTUP_INITIAL_BACKOFF_SECONDS=2.0`, `MCP_STARTUP_MAX_BACKOFF_SECONDS=30.0`) e registram no log JSON (`agent_api.mcp`) o número da tentativa, `error_type` (desembrulhando `ExceptionGroup` do AnyIO, sem URL/credenciais) e o próximo intervalo.
- `GET /health` nunca bloqueia e expõe `tools_loaded` (`true`/`false`) e `tools_count`.
- **Limitação do `/health`:** ele não sonda o `mcp-server`; devolve o estado da última carga. Se o MCP cair depois de carregado, segue `ok` até uma chamada direta (`call_tool`) falhar por transporte. Falhas de tools executadas pelo grafo (`get_tools()`) não atualizam esse estado.
- `MCP_SERVER_URL` com usuário ou senha é recusada na subida, porque o `httpx` registra a URL no log.
- Enquanto `tools_loaded` for `False`, `POST /chat` e `GET /progress/{user_id}` retornam **503 Service Unavailable** com mensagem clara (`D-20`, `RNF-10`).

### 6.3 Reconexão / recarga se o `mcp-server` reiniciar
- Como cada chamada de tool abre uma sessão `streamable_http` nova, um restart rápido do `mcp-server` entre chamadas já é absorvido automaticamente.
- **Falha de transporte ou timeout** em `call_tool` (conexão, HTTP 5xx, prazo) dispara uma recarga. Chamadas concorrentes aguardam a mesma recarga em andamento (*single-flight*).
  - Se a recarga falhar, o gerenciador marca `tools_loaded = False`, limpa o cache de tools, reativa o retry em segundo plano (após o backoff) e levanta `MCPToolCallError` (`503` na borda HTTP).
  - Se a recarga funcionar, **só as leituras** `get_progress`, `get_review_queue`, `get_user_profile` e `list_topics` (`READ_ONLY_TOOLS`) são repetidas, uma vez.
  - As demais tools são tratadas como escrita e **não são repetidas** (`P-03`): o servidor pode ter executado a chamada e a resposta se perdido. `call_tool` levanta `MCPToolCallError` com o resultado incerto; quem chama não deve presumir que nada foi gravado.
- **Erro devolvido pela própria tool** (`isError`, argumento fora do schema) vira `MCPToolCallError` sem recarga e sem repetição.
- A repetição de leituras na `agent-api` soma-se à do `mcp-server`; o ADR-0002 e o HLD diziam que só o `mcp-server` repete; a `agent-api` também repete uma vez as leituras, apenas em falha de transporte até o `mcp-server`.
- Os testes usam o `create_mcp_server` real do `mcp-server` com gateway fake. Contrato de `submit_mock_exam`: `answers` é `{question_id: [letras]}` e `finish_mode` é `manual` ou `automatic`.

### 6.4 Pendências e validação manual

| Pendência | Onde resolver |
|---|---|
| Validar subida real fora de ordem (`agent-api` subindo antes do `mcp-server`) e restart de container no Docker Compose (`QA-04`). | #44, Fase 6 |

## 7. Grafo LangGraph (`recall → agent → remember`), Guardas e System Prompt (issue #33, `ADR-0006`, `ADR-0013`)

### 7.1 Estrutura e exceção arquitetural (`D-38`)
- **`app/domain/guards.py` (só stdlib):** parser conservador de alternativas explícitas (`parse_explicit_choices`: a mensagem inteira precisa ser a resposta), avaliação determinística do nó de guarda (`evaluate_tool_call` cobrindo A1, sobrescrita única de `user_id`, `n=1` em `next_questions`, A2 de 4 testes em `submit_answer` e montagem de `submit_mock_exam` a partir do rascunho no Redis) e detector S2 em modo `log_only` (`detect_s2_answer_leak`).
- **Questões não pontuadas (#124):** com simulado em andamento, o prompt ganha um lembrete para começar a resposta com "Não sei quais questões não valem nota". É instrução ao modelo, não garantia do código.
- **Modelo local e `keep_alive` (#124):** `LLM_MODEL` e `MEMORY_LLM_MODEL` têm padrão `qwen3:8b`. `OLLAMA_KEEP_ALIVE` só com dígitos (ex.: `-1`, `300`) vai ao Ollama como inteiro (segundos; `-1` mantém o modelo carregado), porque ele recusa a string `"-1"` com HTTP 400; com unidade (`-1m`, `5m`) segue como texto; vazio não é enviado.
- **`app/domain/prompt.py` (só stdlib):** system prompt versionado (`SYSTEM_PROMPT_VERSION = "1.2.0"`) em pt-BR; cada fato da memória longa passa por `redact_text` (`AM-16`), é achatado numa linha e truncado, para não forjar seção do prompt (`AM-08`).
- **`app/domain/mock_flow.py` e `text.py` (só stdlib):** navegação no simulado (D-03), contagem de questões em branco e apresentação da questão pelo código.
- **`app/application/tutor_graph.py`:** `StateGraph` de 3 nós (`recall → agent → remember`). Exceção documentada em `tests/architecture/test_dependencies.py`: apenas este arquivo em `app/application/` pode importar `langgraph` e `langchain_core`.
- **`app/infrastructure/ollama_llm.py`:** adaptador `OllamaLLMProvider` implementando `LLMProvider` com `ChatOllama(..., reasoning=False)` por padrão (`DS-02`, `D-25`).

### 7.2 Regras garantidas em código pelo nó de guarda
1. **Sobrescrita única do `user_id` (`RNF-05`, `AM-06`):** toda tool que usa `user_id` recebe o `user_id` da sessão, ignorando qualquer valor sugerido pelo LLM.
2. **Modo cadastro (`D-01`, `INV-58`):** sem `user_id`, apenas `create_user` é exposta ao LLM; o id recém-criado é extraído pelo código do retorno estruturado da tool (nunca do texto livre do LLM), e `create_user` sai da lista na iteração seguinte.
3. **Guarda A2 em `submit_answer`:** valida `user_id` da sessão, `question_id` igual a `pending_question_id`, chamada não repetida no turno, questão já pendente antes da mensagem (a letra não responde uma questão servida neste turno) e alternativas **iguais** às explícitas na última mensagem, na quantidade que o `multi_select` pede; reprovando, descarta a chamada, não contabiliza em `tools_used` e emite `guard_blocked` via `Observability`.
4. **`submit_mock_exam` montado pelo código (`ADR-0014`):** ignora `answers` e `mock_exam_id` emitidos pelo LLM e envia `answers = {question_id: [letras]}` a partir do `MockExamDraft` salvo no Redis. Só envia a pedido explícito do aluno; havendo questões em branco, avisa quantas faltam e só envia se o turno seguinte confirmar (D-03). Resposta 404/409 encerra o simulado na conversa e mantém o rascunho (o envio automático ainda precisa dele). Se o rascunho estiver indisponível, bloqueia com `REDIS_UNAVAILABLE_MOCK_NOTICE`.
5. **Limites do turno:** `AGENT_MAX_ITERATIONS=6`, `AGENT_MAX_TOOL_CALLS=6` e um **prazo único** `AGENT_TURN_TIMEOUT_SECONDS=30` para recall, LLM e tools (o `remember` fica fora). Erro do LLM sem nada gravado sobe para a borda (QA-08); com escrita já feita, o turno termina com aviso e devolve `user_id` e estado. `tools_used` derivado exclusivamente dos `ToolMessage` realmente executados.
6. **Detector S2 (`mode="log_only"`):** se o texto do LLM afirmar gabarito com questão avulsa ou de simulado em aberto, registra `s2_answer_leak_suspected` sem bloquear a resposta.
7. **Escrita incerta (`P-03`):** tool fora de `READ_ONLY_TOOLS` que levantar exceção ou devolver `timeout`, `unavailable`, `upstream_error` ou `unexpected_error` não é chamada de novo no turno.

### 7.3 Simulado no chat: quem mostra e quem grava
- A questão avulsa (`pending_question_id`) e a do simulado (`mock_question_id`) são campos separados do `ConversationState`; `submit_answer` só vale para a avulsa.
- O rascunho guarda também as questões (texto, alternativas e `multi_select`). O LLM recebe só um resumo do `start_mock_exam` e a questão atual no prompt; o **código** anexa à resposta a confirmação do registro e a questão atual, então a letra seguinte vai para a questão que o aluno viu.
- A resposta é gravada pelo código antes do LLM; depois avança para a próxima em branco. Sem questão na tela, nada é gravado. Pedir uma avulsa pausa o simulado até "voltar ao simulado".

### 7.4 Premissas da #33, **não aprovadas**
| Premissa | Valor adotado |
|---|---|
| Teto de chamadas de tool por turno (`AGENT_MAX_TOOL_CALLS`) | 6 |
| Alcance do prazo de 30 s | recall, LLM e tools; `remember` fora |
| Tamanho de cada fato da memória longa no prompt | 300 caracteres |
| Formas de resposta aceitas | a mensagem inteira: letras (`B`, `A e C`), com `letra`/`alternativa`/`opção`, ou prefixos `é`, `resposta:`, `escolho`, `marco`, `vou de`, `fico com`. "acho que é B", `é` sozinho, `a e` e `e a B` (sem acento) pedem confirmação |
| Pedido de entrega e confirmação | verbos `entregar`/`enviar`/`finalizar`/`encerrar`/`terminar` (com "o simulado"); depois do aviso ("Quer entregar assim mesmo?"), também só `sim`; `pode`, `isso` e `ok` não enviam e `voltar` retorna à prova |
| Navegação | `voltar`, `anterior`, `próxima`, `pular`, `questão N`, `voltar ao simulado` |
| Avulsa no meio do simulado | pausa o simulado |

### 7.5 Pendências e validação manual

| Pendência | Onde resolver |
|---|---|
| Avaliar comportamento real do system prompt e guardas com Ollama (`qwen3:8b`) nos cenários BDD (pressão, injeção, simulado recusado, não pontuadas, reporte). | #36 a #38 |
| Aprovar ou ajustar as premissas da seção 7.4. | Quem responde pelo projeto |
| `num_ctx` do Ollama não é configurado; medir se o contexto padrão comporta o prompt e o histórico. | #36 a #38 |

### 7.6 Funções do LangGraph bloqueadas

Os 6 avisos de `langgraph==0.6.11`, `langgraph-checkpoint==3.0.1` e `langgraph-sdk==0.2.15` foram aceitos por quem responde pelo projeto em 2026-12-08 ([débito técnico](../debito-tecnico.md)), com os caminhos afetados bloqueados. O grafo do tutor não usa nenhum deles.

| Aviso | Caminho afetado | Bloqueado em execução (`dependency_guard.py`) |
|---|---|---|
| `PYSEC-2026-83`, `PYSEC-2026-2573` | Desserialização de checkpoint alterado no armazenamento (execução de código) | Grafo com `checkpointer` e `JsonPlusSerializer.loads_typed` |
| `PYSEC-2026-2574` | `pickle` ao ler o cache de nós | Grafo com `cache` e `JsonPlusSerializer.loads_typed` |
| `PYSEC-2026-2194`, `PYSEC-2026-2575` | Identificadores sem escape na URL dos clientes HTTP do SDK | `LangGraphClient` e `SyncLangGraphClient` (inclui `get_client` e `get_sync_client`) |
| `PYSEC-2026-4240` | `actions=` ignorado nos decoradores de `Auth` do SDK | `Auth` |

- A recusa do grafo fica no construtor de `Pregel`, por onde passam `StateGraph.compile`, `entrypoint` e `copy`; `checkpointer=False` ou ausente segue permitido.
- O `langgraph` importa internamente `langgraph.checkpoint` e `langgraph.cache`, então esses módulos não são bloqueados na importação.
- `tests/architecture/test_blocked_apis.py` falha se `app/` importar `langgraph_sdk`, `langgraph.checkpoint`, `langgraph.cache` ou `langgraph.pregel.remote`, ou usar `checkpointer`, `cache` na montagem de grafo ou `CachePolicy`.
- Os limites estão no débito técnico: é defesa contra uso acidental, não sandbox.

## 8. Endpoints HTTP e Tarefa Periódica de Simulados (issue #34, `D-01`, `D-22`, `D-44`, `D-49`, `ADR-0012`, `ADR-0014`)

### 8.1 Contratos HTTP (`app/api/`)

- **`POST /chat`**: recebe `{user_id?, message, thread_id?}` e devolve `{thread_id, reply, tools_used, user_id?}`. `message` não vazia e `<= MAX_MESSAGE_CHARS`; falha do LLM é `502` sem detalhes internos; `tools_loaded=False` é `503`.
- **Campos aditivos para o eval** (#38; mudança de contrato **aprovada por quem responde pelo projeto em 2026-12-09**, só para estes três campos no PR #123): com `CHAT_EVAL_FIELDS_ENABLED=true` (padrão `false`), o `/chat` devolve também:

  | Campo | Conteúdo |
  |---|---|
  | `tool_calls` | Chamadas pedidas pelo LLM no turno, na ordem: `{name, status, args, result}`. `status`: `ok`, `refused` (recusa de negócio da Study API), `failed` (infraestrutura) ou `blocked` (guarda ou limite). Lista permitida em `domain/tool_trace.py`: `args` só leva `selected` (letras de A a E) de `submit_answer` não bloqueada; `result` só leva `text` e `options` de `next_questions` com `ok`, o que o aluno vê. Nunca saem gabarito, explicação, `why_wrong`, `scored` nem `user_id`; nome fora das 11 tools do `mcp-server` vira `invalid`; `options` com valor que não seja texto zera o `result`. |
  | `fallback` | `true` quando a resposta é o texto de fallback (prazo do turno, erro do modelo depois de escrita ou limite de iterações). |
  | `trace_id` | Trace do turno no Langfuse; `null` com o Langfuse desligado. |

  Com a flag desligada, os três campos não aparecem e o contrato anterior não muda. A flag expõe o enunciado e a alternativa enviada a quem chamar o `/chat`: ligar só no ambiente de avaliação.
- **`GET /history/{thread_id}`** (`D-22`): exige `user_id` (query ou `X-User-Id`); outro dono é `404`; Redis fora é `503`. Uso de eval e diagnóstico, sem proxy no navegador.
- **`GET /progress/{user_id}`** (`ADR-0012`): chama `get_progress` fora do laço do LLM e repassa o payload da Study API (`due_reviews_preview`, `mock_history`, `active_mock_exam.deadline_at`, `server_time`); erros viram `404`, `422` ou `503`.
- **`GET /health`**: `status`, `tools_loaded`, `tools_count` e estado informativo de `redis`, `long_memory` e `langfuse`.
- **Entrada**: `thread_id` é UUID v4 na forma canônica (`D-44`); `user_id` tem até 128 caracteres imprimíveis, sem `/` nem barra invertida (mesmo teto do `mcp-server`); surrogates soltos são recusados. Todo erro é `{"detail": "texto"}`, e o `422` não ecoa a entrada.
- **Borda**: CORS com lista vazia por padrão (`CORS_ALLOWED_ORIGINS`), `X-Request-ID` propagado ou gerado e gravado no log, sem limitador de taxa no MVP (`D-45`, `RA-04`; #55). Entrypoint: `uvicorn --factory app.main:create_asgi_app` (liga os logs JSON).
- **Redis fora do event loop**: handlers e worker usam `asyncio.to_thread`.

### 8.2 Posse e gravação da conversa (`INV-65`)

- `thread_id` novo é vinculado ao `user_id` da requisição; no cadastro, ao `user_id` de `create_user`, uma única vez (`SET NX EX`).
- `thread_id` de outro dono, ou sem dono quando há `user_id`, é `404`.
- **Posse não confirmada** (Redis falhou no `verify` ou no `bind`, ou o `bind` do cadastro foi recusado): o thread não é lido nem gravado. O turno segue sem histórico e sem as tools que dependem do Redis (`DS-03`).
- **Falha na leitura** com posse confirmada: as mensagens são acrescentadas, mas o `ConversationState` não é sobrescrito.
- Uma trava por `thread_id` (`KeyedLocks`) cobre ler, rodar o grafo e gravar. Vale em um processo; o MVP tem uma réplica (`DS-01`).
- Limite conhecido: se o Redis falhar justo no `bind` do cadastro, o thread fica sem dono e a mensagem seguinte com o `user_id` novo recebe `404`; o cliente precisa abrir outra conversa.

### 8.3 Tarefa periódica de envio automático (`app/application/autosubmit.py`)

- Roda a cada 30 s (`MOCK_EXAM_AUTOSUBMIT_INTERVAL_SECONDS`) e lê os completos vencidos do índice `ZSET` `tutor:short_memory:mock_draft_deadlines`. Rascunho corrompido é pulado, e a falha em um não impede os outros.
- **Antes de todo envio** chama `get_progress` (`P-03`): só envia se o Estudo mostrar o simulado em andamento; se já encerrou, apaga o rascunho sem enviar; sem resposta conclusiva, espera o próximo ciclo.
- O envio usa `answers = {question_id: [letras]}` e `finish_mode="automatic"`.

| Resultado do envio | O que acontece |
|---|---|
| Sucesso ou `not_found` | Apaga o rascunho. |
| `conflict` (`409`) | Nada muda: a Study API também o devolve por conflito transitório, com o simulado em andamento. O ciclo seguinte consulta o Estudo: apaga se encerrou, reenvia se não. |
| `validation_error` ou `request_rejected` | Sai da fila sem reenvio; o rascunho fica até o TTL. |
| Incerto (`timeout`, `unavailable`, `upstream_error`, `unexpected_error`, resposta perdida) ou `rate_limited` | Nada muda; o ciclo seguinte consulta o Estudo e só reenvia se ainda estiver em andamento. |

- **Estado do chat**: quando o rascunho do simulado ativo não existe mais e o Estudo confirma o encerramento, o `/chat` limpa `active_mock_exam_id` e começa a resposta com um aviso. Se o Estudo mostrar outro simulado ativo e o antigo não estiver no histórico, o estado fica como está.

### 8.4 Premissas da #34, **não aprovadas**

1. Um envio de resultado incerto é repetido, dentro da tolerância do Estudo, se `get_progress` ainda mostrar o simulado em andamento (`P-03` proíbe o retry cego do `submit`).
2. Textos do aviso de simulado encerrado.
3. Com a posse não confirmada, o chat responde sem histórico em vez de devolver `503`.
4. `user_id` limitado a 128 caracteres.

### 8.5 Pendências e validação manual

| Pendência | Onde resolver |
|---|---|
| Medir a latência real da Fase 3 com Ollama (`qwen3:8b`, `OLLAMA_KEEP_ALIVE=-1`): meta p95 ≤ 10 s (1 aluno, teto 30 s) e relatório com 3 alunos simultâneos (`D-25`, `D-28`). Não medida na #35. | Proposta: Fase 6 (destino a decidir por quem responde pelo projeto) |
| Redis real (`ZSET`, falhas intermitentes), PostgreSQL e Ollama não exercitados; a imagem foi construída e executada isolada (seção 10), não no Compose. | Fase 6 (#44) |

## 9. Sequência de um turno completo (`POST /chat`)

```mermaid
sequenceDiagram
    participant BFF as Next.js Proxy (BFF)
    participant API as agent-api (FastAPI)
    participant Redis as ShortMemory (Redis)
    participant Graph as TutorGraph (LangGraph)
    participant Mem0 as LongMemory (Mem0)
    participant LLM as LLMProvider (Ollama)
    participant Guard as Nó de Guarda (A1/A2/S2)
    participant MCP as mcp-server (streamable-http)

    BFF->>API: POST /chat {user_id?, message, thread_id?}
    API->>Redis: verify_thread_owner / bind_thread_owner (INV-65)
    API->>Redis: load(thread_id) -> histórico + ConversationState
    API->>Graph: invoke_turn(run_remember=False)
    Graph->>Mem0: recall(user_id, message) (fail-open RNF-08)
    Mem0-->>Graph: pistas (ou [])
    Graph->>LLM: system prompt (v1.2.0) + tools filtradas pela A1
    LLM-->>Graph: AIMessage (tool_calls)
    Graph->>Guard: evaluate_tool_call (sobrescreve user_id, valida A2 / monta simulado)
    Guard->>MCP: ainvoke(sanitized_args)
    MCP-->>Graph: ToolMessage (entra em tools_used)
    Graph->>LLM: continuação com ToolMessage
    LLM-->>Graph: AIMessage (resposta final)
    Graph->>Guard: detect_s2_answer_leak (mode=log_only)
    Graph-->>API: TutorTurnResult (reply, tools_used, state, created_user_id?)
    API->>Redis: bind_thread_owner (se cadastro) + save(human, ai) + set_state
    API--)Mem0: remember(user_id, [human]) em background
    API-->>BFF: 200 OK {thread_id, reply, tools_used, user_id?}
```

## 10. Containerização (`Dockerfile`) e itens não testados (validação manual)

- **Imagem (`agent-api/Dockerfile`):** baseada em `python:3.12.16-slim`, usuário não-root (`appuser`, UID/GID `10001`), código pertencente ao `root` (somente leitura/execução), `HEALTHCHECK` em `GET /health` e entrypoint ASGI `uvicorn --factory app.main:create_asgi_app --host 0.0.0.0 --port 8000 --no-access-log`. As dependências transitivas seguem `agent-api/constraints.txt` (sem hashes) e o `pip` é removido depois da instalação.
- **Verificado na imagem (Docker no WSL, sem as dependências no ar):** `.env` e `.pyc` colocados em subpastas do contexto ficam fora; processo como `appuser` sem escrita em `/app`; `HEALTHCHECK` `healthy`; `/health` `200` `degraded`; `docker stop` com saída 0.
- **Para o Compose (#44):** o modelo do `fastembed` é baixado em execução; prever volume ou cache.
- **O que NÃO foi testado contra infraestrutura real na Fase 3 (validar manualmente na Fase 4 / Fase 6):**
  1. **LLM real (Ollama `qwen3:8b`):** todos os testes da Fase 3 rodaram com LLM fake (`RNF-17`). Validar com Ollama ativo (`OLLAMA_KEEP_ALIVE=-1`) nos cenários BDD da Fase 4 (#36 a #38) e medir a latência real (`D-25`/`D-28`: meta p95 ≤ 10 s com 1 aluno, teto 30 s; reportar 3 alunos simultâneos).
  2. **Mem0 + PostgreSQL/`pgvector` reais:** validar recall em pt-BR (`Q-05`), persistência da coleção `tutor_aws_memories` no banco `memory` com usuário `memory_app` e exclusão completa (`RNF-30`).
  3. **Langfuse v2 real (`2.95.11`):** validar traces, spans, tokens, tags e eventos `guard_blocked`/`s2_answer_leak_suspected` na UI local (`http://127.0.0.1:3000`, seção 5.6).
  4. **Redis 7 real (`EXPIRE ... GT`, `ZSET`, `rediss://` TLS):** validar persistência real, atomicidade e tarefa periódica de 30 s contra Redis 7 no Compose (#44).
  5. **Subida fora de ordem no Compose (`QA-04`, #44):** subir antes do `mcp-server` e confirmar `GET /health` transitar de `tools_loaded: false` para `true`.

## 11. Decisões relacionadas

- [ADR-0003](../adr/0003-redis-para-memoria-curta.md): Redis para memória curta e política de falha `DS-03`.
- [ADR-0004](../adr/0004-mem0-e-pgvector-para-memoria-longa.md): Mem0 OSS + `pgvector` + `fastembed` com degradação graciosa (`RNF-08`) e fonte da verdade na `study-api` (`D-15`).
- [ADR-0007](../adr/0007-observabilidade-com-langfuse.md): Langfuse v2 self-hosted (uso local/demo; gatilho obrigatório para v4 antes de exposição/AWS).
- [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) e `D-38`: Clean/Hexagonal em 4 pastas verificadas por AST (`tests/architecture/test_dependencies.py`).
- [ADR-0012](../adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md): `GET /progress` via tool `get_progress` fora do laço do LLM, sem HTTP direto à `study-api`.
- [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) e [ADR-0017](../adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md): guarda A1 por estado.
- [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md): rascunho do simulado no Redis com TTL por tipo.
