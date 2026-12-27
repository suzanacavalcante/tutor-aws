# HLD: visão de alto nível

Propósito: dar a um leitor novo, só com este documento, o entendimento do Tutor AWS: quem o usa, de que é feito, como os contêineres conversam, por onde passa o fluxo principal, onde cada dado mora e o que ainda é risco ou dúvida. Responde à issue #6 (F0.5-06). Diagramas em Mermaid (`flowchart`; o C4 nativo do Mermaid é experimental, convenção em [README.md](README.md)).

Termos usados: **MCP** (Model Context Protocol): protocolo pelo qual a `agent-api` descobre e chama as funções, as **tools**, do `mcp-server` (RC-01, RF-14). **Mem0**: biblioteca de memória longa (fatos do aluno), dentro da `agent-api`. **pgvector**: extensão do PostgreSQL para guardar vetores. **Leitner**: sistema de caixas de revisão espaçada (ver o [glossário](dominio/glossario.md)). **seed**: carga inicial das questões. **`thread_id`**: identificador da conversa.

O HLD **resume e liga**; cada fato mora em um documento só: contextos e fronteiras em [contextos-delimitados.md](dominio/contextos-delimitados.md), requisitos em [requisitos.md](requisitos.md), comportamento sob carga e falha em [system-design.md](arquitetura/system-design.md), estrutura interna em [estilo-arquitetural.md](arquitetura/estilo-arquitetural.md), nuvem em [cloud-aws.md](arquitetura/cloud-aws.md).

Estado: **rascunho para aprovação de quem responde pelo projeto**. O system design e o cloud AWS são **propostas**; as guardas de ação foram aceitas por delegação e aprovadas por quem responde pelo projeto em 2026-11-25 ([ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)); os ADRs estão aceitos (o 0012 a 0014 por delegação, aprovados em 2026-11-25; o 0009 por quem responde pelo projeto em 2026-11-25, depois da revisão da issue #73). Decisões de 2026-11-25: "Decidido pelo Tech Lead por delegação em 2026-11-25 e aprovado por quem responde pelo projeto em 2026-11-25." **A infraestrutura AWS não foi implantada.** O que está em aberto aponta para [duvidas-em-aberto.md](dominio/duvidas-em-aberto.md) (D-xx). **Implementação (2026-12-02):** só a `study-api` existe em código (Fase 1, fechamento pendente de aprovação; ver [LLD](lld/study-api.md) e o [README da study-api](../study-api/README.md)); `mcp-server`, `agent-api` e `frontend` seguem como desenho.

## 1. O sistema em uma frase

O Tutor AWS é um tutor conversacional para o exame AWS Certified Cloud Practitioner (CLF-C02). O **Aluno** conversa em português; um LLM conduz a conversa, mas **nunca decide questão, correção nem nota** (RC-04): quem faz isso é uma API determinística, a fonte única da verdade sobre o estudo. Todas as questões são originais e citam a documentação oficial da AWS (`source_ref`, RC-02). A nota de simulado é sempre uma estimativa (RC-03).

## 2. C4 nível 1: Contexto

```mermaid
flowchart TB
    classDef ator fill:#FFF176,stroke:#F9A825,color:#000
    classDef sistema fill:#BBDEFB,stroke:#0D47A1,color:#000
    classDef externo fill:#F8BBD0,stroke:#AD1457,color:#000

    Aluno(["Aluno<br/>estuda para o CLF-C02"]):::ator
    Tutor["Tutor AWS<br/>conversa, questões, correção,<br/>simulados e progresso"]:::sistema
    LLM["Provedor de LLM (EX-01)<br/>direção atual: Ollama no desenvolvimento;<br/>proposta: Amazon Bedrock na AWS<br/>(D-25, D-34)"]:::externo
    LF["Langfuse (EX-02)<br/>traces das conversas, self-hosted"]:::externo
    DOC["Documentação oficial da AWS (EX-03)<br/>referência source_ref das questões"]:::externo

    Aluno -->|"conversa e consulta o progresso<br/>HTTP, navegador"| Tutor
    Tutor -->|"prompt, histórico e tools<br/>HTTP"| LLM
    Tutor -.->|"traces, opcional<br/>SDK Langfuse, HTTP"| LF
    Tutor -.->|"só como link citado, sem chamada<br/>(curadoria humana do seed)"| DOC
```

| Sistema externo | Papel | Observações |
|---|---|---|
| Provedor de LLM (EX-01) | Gera o texto do Tutor e propõe chamadas de tool | **Componente não confiável**: nunca recebe campos proibidos antes da resposta (RNF-01) e nunca decide correção (RC-04). Ver a nota abaixo. |
| Langfuse (EX-02) | Recebe os traces por conversa | Opcional: sem ele, o chat segue (RNF-08). Roda no compose do projeto (v2, D-32). |
| Documentação oficial da AWS (EX-03) | Fonte das questões e do `source_ref` | Consultada por pessoas na curadoria do seed; o sistema **não a chama em tempo de execução**. A ferramenta de rascunhos de questão, fora do sistema e só de quem mantém o banco, também a lê ([ADR-0015](adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md), aceito). |

**Nota sobre o LLM (divergência com a issue #6, que cita "Anthropic (LLM)").** O diagrama traz um "Provedor de LLM" genérico porque a direção atual do [system design](arquitetura/system-design.md#1-decisões-do-responsável-e-escopo) é LLM local via Ollama (candidato `qwen3:8b`) atrás da porta `LLMProvider`, e Amazon Bedrock como alvo na AWS ([cloud-aws.md, seção 7](arquitetura/cloud-aws.md#7-llm-bedrock-ollama-em-ec2-com-gpu-ou-api-do-claude), [ADR-0011](adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md), aceito). A API direta da Anthropic é a alternativa **não recomendada** na proposta do cloud-aws.md. Por delegação (2026-11-25): RNF-03, RNF-12, RL-05 e EX-01 passaram a dizer "provedor do LLM" ([D-25](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)); o RC-01 ainda fixa `langchain-anthropic`, e o adaptador Bedrock (`langchain-aws`) terá ADR quando for implementado ([D-34](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)).

## 3. C4 nível 2: Contêineres

Os nomes são os **serviços do docker-compose** e os contextos delimitados de [contextos-delimitados.md](dominio/contextos-delimitados.md#8-mapeamento-dos-serviços-do-docker-compose): `frontend`, `agent-api`, `mcp-server`, `study-api` (portas 3000, 8000, 8002, 8001, RC-06), mais `postgres`, `redis` e `langfuse`.

```mermaid
flowchart TB
    classDef ator fill:#FFF176,stroke:#F9A825,color:#000
    classDef bc fill:#BBDEFB,stroke:#0D47A1,color:#000
    classDef acl fill:#C8E6C9,stroke:#1B5E20,color:#000
    classDef dados fill:#ECEFF1,stroke:#455A64,color:#000
    classDef externo fill:#F8BBD0,stroke:#AD1457,color:#000

    Aluno(["Aluno"]):::ator
    LLM["Provedor de LLM<br/>NÃO CONFIÁVEL<br/>Ollama (direção atual) ou<br/>Amazon Bedrock (proposta)"]:::externo

    subgraph compose["docker-compose (desenvolvimento)"]
        FE["frontend, porta 3000<br/>Next.js, TypeScript<br/>BC-04 Apresentação"]:::bc
        AG["agent-api, porta 8000<br/>FastAPI, LangGraph, Mem0<br/>BC-02 Conversa"]:::bc
        MC["mcp-server, porta 8002<br/>FastMCP, 11 tools<br/>BC-03 Integração, ACL"]:::acl
        RD[("redis<br/>memória curta e estado da conversa")]:::dados
        LF["langfuse<br/>v2, self-hosted"]:::externo

        subgraph confiavel["Fronteira de confiança: antes da resposta do aluno, os campos proibidos só existem aqui"]
            ST["study-api, porta 8001<br/>FastAPI, SQLAlchemy 2<br/>BC-01 Estudo"]:::bc
            PG[("postgres com pgvector<br/>banco da aplicação, vetores do Mem0<br/>e banco separado do Langfuse")]:::dados
        end
    end

    Aluno -->|"HTTP, navegador"| FE
    FE -->|"HTTP/JSON<br/>POST /chat, GET /progress (api/chat, api/progress)"| AG
    AG -->|"MCP streamable-http"| MC
    MC -->|"HTTP/JSON, timeout 1,5 s"| ST
    ST -->|"SQL"| PG
    AG -->|"Redis"| RD
    AG -.->|"SQL, pgvector (Mem0)<br/>banco e usuário próprios: D-21"| PG
    AG -->|"HTTP, porta LLMProvider"| LLM
    AG -.->|"HTTP, SDK Langfuse, opcional"| LF
    LF -->|"SQL"| PG
```

Como ler: a seta vai de quem **chama** para quem **responde**; tracejada é opcional. O `mcp-server` é a camada anticorrupção (ACL) entre a conversa e o estudo: traduz protocolo, identidade e erros, e não tem estado nem regra de domínio (PD-15; as regras técnicas de erro, repetição e identidade são dele). Não há seta direta de `agent-api` para `study-api`: o `GET /progress` usa a tool `get_progress` por um cliente MCP, fora do laço do LLM, e o progresso passa pelo `mcp-server` (RL-02, RL-03; D-20, decidida em 2026-11-23, [ADR-0012](adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md), aceito por delegação em 2026-11-25). O `postgres` do desenho abriga o banco da aplicação, o dos vetores do Mem0 e o do Langfuse; ele fica dentro da fronteira de confiança porque guarda os campos proibidos, em bancos e usuários separados por serviço ([D-21](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)).

| Contêiner | Contexto | Responsabilidade em uma linha | Estilo interno |
|---|---|---|---|
| `frontend` | BC-04 Apresentação | Chat e painel de progresso; só alcança a `agent-api` pelas rotas de proxy `api/chat` e `api/progress` (RNF-07) | Next.js, App Router, com as quatro pastas adaptadas (D-38, confirmada em 2026-11-25) |
| `agent-api` | BC-02 Conversa | O Tutor: grafo `recall`, `agent`, `remember`; memória curta e longa; orquestra o LLM e as tools | Clean/Hexagonal nas quatro pastas; portas `ShortMemory`, `LongMemory` e `LLMProvider` (D-27); nó de guarda (ADR-0013) |
| `mcp-server` | BC-03 Integração | Expõe as 11 tools por MCP (a 11ª, `report_question`, registra o reporte de questão: RF-35, D-61, [ADR-0017](adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md)) e chama a `study-api` com timeout e retry só em leitura (P-03); a escrita do reporte não tem retry | Clean/Hexagonal nas quatro pastas; só `infrastructure` usa `httpx` |
| `study-api` | BC-01 Estudo | Regras de estudo e **fonte única da verdade**: seleção, correção, Leitner, simulados, progresso | Clean/Hexagonal ([ADR-0008](adr/0008-estilo-interno-clean-hexagonal.md), aceito) |
| `postgres` | Suporte | Bancos separados, cada um com usuário próprio: `study`, `memory` (`pgvector`) e `langfuse` (D-21) | `pgvector/pgvector:pg16` (RC-01); criados por `infra/postgres-init/` ([ADR-0020](adr/0020-init-do-postgres-por-script-shell-idempotente.md)) |
| `redis` | Suporte | Memória curta por `thread_id`, a questão entregue e ainda não respondida (a "questão pendente" do system design; [seção 2](arquitetura/system-design.md#2-serviços-e-convenções-dos-diagramas)) e o rascunho do simulado (ADR-0014) | Atrás da porta `ShortMemory` |
| `langfuse` | Suporte (EX-02) | Traces das conversas; opcional | v2, self-hosted (RC-01, D-32) |

O estilo interno de cada serviço, a comparação entre Hexagonal, Onion, Clean e Vertical Slice e a escolha (resumo: Clean/Hexagonal em todos os serviços, decisão de quem responde pelo projeto de 2026-11-23, aceitando camadas vazias; as camadas por serviço foram decididas por delegação na D-38 e confirmadas por quem responde pelo projeto em 2026-11-25) estão em [estilo-arquitetural.md](arquitetura/estilo-arquitetural.md) e no [ADR-0008](adr/0008-estilo-interno-clean-hexagonal.md) (issue #5).

### 3.1 Fronteira de confiança

- **Os campos proibidos** (`correct_keys`, `explanation`, `why_wrong`) existem só na `study-api` e no `postgres`. Antes de o aluno responder, as saídas da `study-api` não os têm (`QuestionPublic`); depois, saem juntos no `AnswerResult` (FN-01, INV-10, INV-11). O **marcador de questão não pontuada** do simulado completo (RN-10) segue o mesmo regime: só a `study-api` o conhece antes da submissão, e o resultado o revela (INV-69; fluxo na [seção 3.4 do system design](arquitetura/system-design.md#34-criar-e-submeter-simulado)).
- **O LLM é não confiável**: pode errar, ser induzido por texto do aluno e "chutar" uma resposta. Por isso propõe, e código determinístico decide: a correção vem só da função pura `grade` na `study-api` (FN-03, INV-14). O texto do aluno, das tools e da memória longa é **dado, não instrução** (FN-09; para a memória longa, [system-design, seção 11.3](arquitetura/system-design.md#113-entrada-ligada-ao-threat-model-9), E3).
- **Guardas de ação, aceitas por delegação em 2026-11-25** ([ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md); [system-design, seção 11](arquitetura/system-design.md#11-guardrails)): na `agent-api`, as tools de escrita só são expostas conforme o estado (A1) e um nó de guarda valida `submit_answer` (A2); `submit_mock_exam` é montado pelo código a partir do rascunho; na `study-api`, só se aceita resposta avulsa de questão servida a esse aluno e ainda aberta (A3, [D-26](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)). O filtro S2 só registra. Risco residual: o modelo pode afirmar em texto uma resposta que "conhece".
- **Sem autenticação no MVP** (RC-07): o `user_id` vem do campo da tela e não prova quem é o aluno (FN-04, D-10). Decidido em 2026-11-23: o `submit` do simulado leva o `user_id` na rota e a Study API responde 404 se o simulado não for do aluno, o que evita simulado alheio por erro ou pelo LLM, mas não impede quem digita o id de outro aluno; e o `POST /chat` aceita `user_id` ausente (modo cadastro), com o código devolvendo o id lido do resultado da tool (D-01).
- **Ameaças:** o [threat model v1](seguranca/threat-model.md) (issue #9) detalha as fronteiras de confiança, as ameaças por STRIDE e OWASP e os riscos aceitos; lá as guardas entram como aceitas (ADR-0013).

## 4. Fluxo principal

Pedir uma questão, receber a questão pública e responder. A tool `next_questions` entrega só a questão pública; `submit_answer` devolve a correção e a explicação. Detalhes (guardas, falhas, orçamento de latência) em [system-design, seções 3.2 e 3.3](arquitetura/system-design.md#32-pedir-questão); aqui, o essencial, com os mesmos contêineres e protocolos do nível 2.

```mermaid
sequenceDiagram
    autonumber
    actor Aluno
    participant FE as frontend
    participant AG as agent-api
    participant RD as redis
    participant LL as Provedor de LLM
    participant MC as mcp-server
    participant ST as study-api
    participant PG as postgres
    Aluno->>FE: quero uma questão de segurança
    FE->>AG: HTTP/JSON POST /chat (user_id opcional, message, thread_id)
    AG->>RD: Redis, lê o histórico da conversa
    AG->>LL: HTTP, prompt, histórico e tools
    LL-->>AG: chama a tool next_questions
    AG->>MC: MCP streamable-http, next_questions (user_id vem do código)
    MC->>ST: HTTP/JSON POST /users/{id}/questions/next
    ST->>PG: SQL, seleciona a questão (regra pura)
    Note over ST,PG: campos proibidos existem só aqui
    ST-->>MC: QuestionPublic, sem campos proibidos
    MC-->>AG: dict da tool
    AG->>RD: Redis, registra a questão entregue (feito pelo código)
    AG->>LL: resultado da tool
    LL-->>AG: apresenta enunciado e alternativas como vieram
    AG-->>FE: thread_id, reply e tools_used
    FE-->>Aluno: questão, sem campos proibidos
    Aluno->>FE: B
    FE->>AG: HTTP/JSON POST /chat
    AG->>RD: Redis, lê a questão entregue
    AG->>LL: HTTP, mensagem e tools
    LL-->>AG: propõe a tool submit_answer (question_id, selected)
    Note over AG: guardas A1 e A2 (ADR-0013)
    AG->>MC: MCP streamable-http, submit_answer
    MC->>ST: HTTP/JSON POST /users/{id}/answers (sem retry)
    ST->>PG: SQL, transação única: Attempt e ReviewState
    Note over ST,PG: correct vem só da função pura grade
    ST-->>MC: AnswerResult com correct, correct_keys, explanation e why_wrong
    MC-->>AG: dict da tool
    AG->>RD: Redis, limpa a questão entregue
    AG->>LL: resultado da tool
    LL-->>AG: explica com o texto que veio da tool
    AG-->>FE: reply e tools_used
    FE-->>Aluno: correção e explicação
```

Omitido por brevidade (ver system design): `recall` e `remember` da memória longa, o envio de traces ao `langfuse`, o `submit_answer` recusado quando o Redis está fora (DS-03) e os simulados (seção 3.4 do system design, com o marcador oculto das questões não pontuadas).

### 4.1 Simulado completo e banco que cresce com qualidade (#80)

- **Simulado completo sempre aplicável:** questões em simulados de domínio em andamento não impedem o completo (exceção da INV-59, decisão de quem responde pelo projeto de 2026-11-25); o 409 fica só para banco insuficiente (RF-31). Fluxo na [seção 3.4 do system design](arquitetura/system-design.md#34-criar-e-submeter-simulado).
- **Aviso de questões repetidas:** o resultado do completo diz quantas das 50 pontuadas o aluno já tinha respondido, contagem feita pela `study-api` na submissão, com o rótulo de estimativa menos confiável a partir do limiar (a partir de 10 das 50, RF-32, D-59).
- **Rascunho de questão até o banco:** um LLM escreve rascunhos fora do produto; uma pessoa confere e aprova por PR; o Tutor não cria nem altera questões (RN-12, [ADR-0015](adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md), aceito). Fluxo na [seção 3.5 do system design](arquitetura/system-design.md#35-rascunho-de-questão-até-o-banco).

## 5. Visão de dados

| Dado | Dono | Onde mora | Perdível sem dano? |
|---|---|---|---|
| `User`, `Question`, `Attempt`, `ReviewState`, `MockExam` e o reporte de questão (RF-35, D-61) | `study-api` (BC-01) | `postgres`, banco da aplicação, em volume | **Não** (tentativas e simulados são insubstituíveis; as questões se recriam do seed) |
| Histórico recente da conversa (memória curta) e a questão entregue e ainda não respondida | `agent-api` (BC-02) | `redis`, por `thread_id`, janela e TTL | Sim: a conversa recomeça |
| Rascunho do simulado em andamento (D-03) | `agent-api` (BC-02; D-48, ADR-0014) | `redis`, com TTL próprio: prazo mais 15 minutos no completo, 7 dias no de domínio | Em parte: perder o rascunho perde respostas ainda não enviadas, nunca tentativas gravadas |
| Fatos do aluno (memória longa, Mem0) | `agent-api` (BC-02) | `pgvector` no banco `memory` do `postgres`, com usuário próprio ([D-21](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)) | Sim: menos personalização |
| Traces das conversas | `langfuse` (EX-02) | Banco separado do Langfuse, no compose | Sim: só perde diagnóstico |
| `user_id` e `thread_id` | `frontend` (BC-04) | Estado de interface no navegador | Sim |
| Valores do exame (`exam_spec`) e prompt do Tutor | `study-api` e `agent-api` | Código no Git | Não, mas versionados |

Regra: o que o aluno **conquistou** está só no `postgres` da `study-api`; tudo o que a Conversa guarda é reconstruível ou descartável, com a exceção do rascunho do simulado (D-03; D-48, ADR-0014). Nenhum contexto lê o banco de outro (FN-06, PD-14), e cada serviço tem só a credencial do seu banco ([D-21](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)). Detalhes de dono, backup e retenção em [system-design, seção 7](arquitetura/system-design.md#7-dados-e-estado); o modelo lógico e físico é de F1-03 (#13) e do trabalho de dados.

## 6. Comportamento sob carga e falha

Resumo; os números, as tabelas e as premissas estão em [system-design.md](arquitetura/system-design.md) (proposta). O princípio é **falhar fechado nas escritas e degradar nas leituras e no que é opcional** ([seção 5](arquitetura/system-design.md#5-falhas-e-degradação)):

- Perder `langfuse`, Mem0 ou `redis` não perde dado de estudo; sem `redis`, o chat segue sem histórico e `submit_answer` é recusado (DS-03).
- Perder `postgres` ou `study-api` impede estudar, mas o Tutor segue conversando e dizendo isso, sem inventar questão (RNF-02, RNF-09).
- Só leituras são repetidas (P-03): pelo `mcp-server` e, uma vez, pela `agent-api`, apenas em falha de transporte até o `mcp-server`; a gravação de uma resposta é uma transação única (RNF-06).
- O gargalo é o LLM local: 1 a 3 alunos simultâneos (DS-01); a meta de p95 de 10 s vale por turno, sem fila, e o cenário de 3 alunos é medido na Fase 3 sem ser critério de aceite (DS-02, D-25, D-28).

## 7. Implantação na nuvem

O desenvolvimento roda no Docker Compose (RNF-20). Para a AWS há uma **proposta** de mapa de serviços (com alternativas), segurança, região (`sa-east-1`), LLM (Amazon Bedrock, proposta) e custo por ambiente, em [cloud-aws.md](arquitetura/cloud-aws.md) e no [ADR-0011](adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) (aceito, issue #64). **Nada foi implantado.** Os contêineres do nível 2 mantêm os mesmos nomes e papéis; o que muda é onde rodam (o C4 de implantação é a issue #67).

## 8. Premissas, restrições e riscos

**Premissas** (cada uma tem origem; as de modelagem, PD-NN, foram confirmadas ou ajustadas por delegação e aprovadas por quem responde pelo projeto em 2026-11-25, exceto a PD-17, revista na D-47):

- Escala-alvo de 1 a 3 alunos simultâneos, para demonstração e portfólio (DS-01); sem alta disponibilidade (RNF-26).
- Equipe de uma pessoa; os contextos são desenhados como se tivessem donos distintos (PD-16).
- Os quatro contextos e seus nomes foram confirmados na issue #4 e aprovados por quem responde pelo projeto em 2026-11-23 (PD-07, D-17). Cada contexto acessa só os seus dados e nenhum código de domínio é compartilhado (PD-14).
- Com o Redis fora, o chat segue sem histórico e `submit_answer` é recusado (DS-03, Q-03).

**Restrições:**

| Restrição | Origem |
|---|---|
| Stack fixada (Python 3.12, FastAPI, LangGraph, MCP, Redis, Mem0, Langfuse v2, Next.js, Docker Compose); trocar um item exige ADR; o RC-01 inclui `langchain-anthropic` (Claude), em revisão pela D-25 e D-34 | RC-01 |
| Questões originais, sem dumps de prova | RC-02 |
| Nota de simulado é estimativa | RC-03 |
| Correção, seleção e nota fora do LLM | RC-04 |
| Portas fixas 8000, 8001, 8002 e 3000 | RC-06 |
| Sem autenticação no MVP | RC-07 |
| Documentação em português, em Mermaid | RC-08 |

**Riscos de alto nível** (`HR-NN`, rótulo deste documento):

| ID | Risco | Resposta atual | Onde está |
|---|---|---|---|
| HR-01 | O LLM chama `submit_answer` sem o aluno ter respondido, ou vaza os campos proibidos em texto | Garantia estrutural contra vazamento pelo sistema (guarda S1 do system design); guardas de ação A1 a A3 aceitas por delegação ([ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)); S2 só registra | [system-design, seção 11](arquitetura/system-design.md#11-guardrails); D-26, D-27; ameaças AM-05, AM-06, AM-12, AM-14 do [threat model](seguranca/threat-model.md#4-tabela-de-ameaças) |
| HR-02 | Latência do LLM local acima da meta com 3 alunos simultâneos | p95 de 10 s por turno, sem fila; a fila com 3 alunos é aceita na demonstração, com `OLLAMA_KEEP_ALIVE=-1`, e medida na Fase 3 (D-28) | D-25, D-28; ameaça AM-25 do [threat model](seguranca/threat-model.md#4-tabela-de-ameaças) |
| HR-03 | Provedor de LLM em aberto e requisitos divergentes | Porta `LLMProvider`; Ollama (direção atual) no desenvolvimento, Bedrock proposto na AWS, com Haiku 5.5 como candidato e escolha pelo eval (D-30) e só com dados de teste (D-31); requisitos alinhados (D-25) | D-25, D-34, D-30, D-31 |
| HR-04 | O `user_id` não prova quem é o aluno (sem autenticação) | Risco aceito no MVP; extensão EXT-04 (#55) | RC-07, D-10; ameaças AM-01, AM-02 e RA-01 do [threat model](seguranca/threat-model.md#4-tabela-de-ameaças) |
| HR-05 | Isolamento dos campos proibidos entre Estudo e Conversa só por convenção se o banco e as credenciais forem compartilhados | Decidido por delegação (D-21): bancos e usuários separados; cada serviço recebe só a sua credencial | D-21; ameaça AM-19 do [threat model](seguranca/threat-model.md#4-tabela-de-ameaças) |
| HR-06 | Langfuse v2 sem correções de segurança, com texto de conversas | **Decidido por quem responde pelo projeto em 2026-11-23** (ADR-0007, alternativa A): v2 só para uso local ou demonstração, sem exposição nem conversas reais de terceiros, opcional (RNF-08). **Gatilho:** antes de exposição, de alunos reais ou de aplicação na AWS, migrar para a v4 e superar o ADR; débito registrado em [debito-tecnico.md](debito-tecnico.md) | [ADR-0007](adr/0007-observabilidade-com-langfuse.md); D-32; ameaça AM-29 do [threat model](seguranca/threat-model.md#4-tabela-de-ameaças) |
| HR-07 | Dados pessoais (nome, nível, data da prova, mensagens, fatos) sem política de retenção | RNF-30 (D-43): lista no README e procedimento de exclusão; sem retenção automática nem alunos reais no MVP | RNF-30, D-31; ameaça AM-17 do [threat model](seguranca/threat-model.md#4-tabela-de-ameaças) |
| HR-08 | A memória longa pode divergir do Estudo (por exemplo, a data da prova) | **Decidido (D-15, 2026-11-23):** o Estudo prevalece; o Tutor consulta `get_user_profile` e trata a memória só como pista (FN-10, RF-16) | D-15; risco tratado |
| HR-09 | Os documentos de arquitetura ainda são propostas, e as dúvidas D-xx mudam o desenho (guardas, D-21) | Aprovação da Fase 0.5 por quem responde pelo projeto (issue #10) | D-18 |
| HR-10 | O rascunho do simulado vive no Redis e o simulado completo é enviado sozinho ao fim dos 90 minutos: dono do rascunho, TTL, queda do Redis ou do serviço e como o rascunho chega ao Estudo (que não lê o Redis) | Decidido por delegação: a `agent-api` grava o rascunho e o envia pelo cliente MCP; com Redis ou `agent-api` fora no prazo, o simulado vira abandonado | D-48, D-49, D-50; [ADR-0014](adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md) (exceção ao ADR-0003) |
| HR-11 | O banco é finito: o aluno reencontra questões nos simulados completos e a nota estimada sobe sem aprendizado; um banco que cresce rápido demais pode trazer gabarito errado | Aviso de questões repetidas (RF-32); rascunhos de questão por LLM só com aprovação humana por PR e critério escrito (RN-11, RN-12); sinais de banco gasto, números de uso, reporte e revisão das fontes (RF-33 a RF-36) | [ADR-0015](adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) (aceito); D-59 a D-64 (decididas em 2026-11-26); ameaças AM-33 a AM-36 do [threat model](seguranca/threat-model.md#4-tabela-de-ameaças) |

## 9. Decisões relacionadas (links para ADRs)

Status: aceitos; o ADR-0009 foi revisado pela issue #73 e aceito por quem responde pelo projeto em 2026-11-25; o 0012, o 0013 e o 0014 foram **aceitos por delegação em 2026-11-25 e aprovados por quem responde pelo projeto em 2026-11-25**. O 0008 é da issue #5, o 0011 da #64, o 0012 da D-20, o 0013 da D-27 e da D-40, o 0014 da D-48 e da D-49, e os demais da #7. O 0015, da #80, foi **aceito por quem responde pelo projeto em 2026-11-26**. Trechos defasados de ADRs aceitos: [docs/README.md](README.md#defasagens-conhecidas-de-documentos-aceitos).

| ADR | Decisão | Status | Onde este HLD a usa |
|---|---|---|---|
| [ADR-0001](adr/0001-correcao-e-gabarito-fora-do-llm.md) | Correção, seleção, nota e gabarito fora do LLM (as guardas de ação estão no ADR-0013) | aceito | Regra de ouro, HR-01 |
| [ADR-0002](adr/0002-mcp-como-camada-de-tools.md) | MCP como camada de tools (`mcp-server`) | aceito | Nível 2 |
| [ADR-0003](adr/0003-redis-para-memoria-curta.md) | Redis para a memória curta | aceito | Seções 5 e 6 |
| [ADR-0004](adr/0004-mem0-e-pgvector-para-memoria-longa.md) | Mem0 e pgvector para a memória longa | aceito | Seção 5, HR-08 |
| [ADR-0005](adr/0005-servicos-separados-com-contextos-delimitados.md) | Serviços separados, um por contexto (contra monólito modular; análise em [contextos-delimitados.md, seção 9](dominio/contextos-delimitados.md#9-justificativa-serviços-separados-e-quando-um-monólito-modular-bastaria)) | aceito | Nível 2 |
| [ADR-0006](adr/0006-langgraph-com-grafo-de-3-nos.md) | LangGraph com grafo de três nós (o nó de guarda está no ADR-0013) | aceito | Fluxo principal |
| [ADR-0007](adr/0007-observabilidade-com-langfuse.md) | Observabilidade com Langfuse v2 self-hosted, só para uso local, com gatilho de migração para a v4 (D-32, decidida pelo responsável) | aceito | HR-06 |
| [ADR-0008](adr/0008-estilo-interno-clean-hexagonal.md) | Estilo interno Clean/Hexagonal em todos os serviços | aceito | Nível 2 |
| [ADR-0009](adr/0009-nota-do-simulado-como-estimativa-linear.md) | Nota do simulado como estimativa linear | aceito (2026-11-25, depois da revisão da #73) | RC-03, RN-10 |
| [ADR-0010](adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md) | Banco de questões curado e original, com `source_ref` (meta de pelo menos 130 questões) | aceito | RC-02 |
| [ADR-0011](adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) | AWS como cloud-alvo, Terraform, não aplicada por padrão e Docker Compose no desenvolvimento | aceito | Seção 7 |
| [ADR-0012](adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md) | O `GET /progress` da agent-api usa a tool `get_progress` pelo cliente MCP, sem HTTP direto à study-api | aceito por delegação e aprovado | Nível 2 (sem seta direta ao Estudo) |
| [ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) | Guardas de ação A1 a A3, S2 só em modo de registro, envio do simulado montado pelo código | aceito por delegação e aprovado | Seção 3.1, fluxo principal, HR-01 |
| [ADR-0014](adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md) | Rascunho do simulado no Redis e envio automático pela agent-api | aceito por delegação e aprovado | Seção 5, HR-10 |
| [ADR-0015](adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) | Rascunhos de questões gerados por LLM, com revisão humana obrigatória | aceito (2026-11-26) | Seção 4.1, HR-11 |
| [ADR-0016](adr/0016-consistencia-e-concorrencia-na-study-api.md) | Consistência e concorrência na study-api | aceito (2026-12-02), pendente de conferência por quem responde pelo projeto na aprovação do fechamento da Fase 1 | study-api (LLD, seções 5.7 e 5.8) |

**RFC relacionada:** [RFC-0001](rfc/0001-llm-como-componente-nao-confiavel.md), LLM como componente não confiável (issue #8; aceita por delegação em 2026-11-25 e aprovada por quem responde pelo projeto em 2026-11-25). Documenta o raciocínio do ADR-0001, escrita depois dele, e propôs as guardas de ação do HR-01, aceitas no ADR-0013.
