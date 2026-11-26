# System design: fluxos, falhas, latência, consistência e capacidade

Propósito: descrever como o Tutor AWS **se comporta** sob carga e sob falha, o que o C4 (quem fala com quem) não mostra. Responde à issue #63 (F0.5-11). Serviços e fronteiras vêm de [contextos-delimitados.md](../dominio/contextos-delimitados.md); requisitos, de [requisitos.md](../requisitos.md); estrutura interna, do [estilo arquitetural](estilo-arquitetural.md) e do [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) (aceito). O documento é **independente de provedor de nuvem**: o mapa para a AWS e o Terraform estão em [cloud-aws.md](cloud-aws.md) e no [ADR-0011](../adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) (aceito, #64); aqui só aparecem como ponte para #64 e #50 (seção 9).

Estado: **proposta para aprovação de quem responde pelo projeto**. Tudo o que não tem fonte é rotulado **premissa** (`PS-NN`, seção 14) ou vira dúvida em [duvidas-em-aberto.md](../dominio/duvidas-em-aberto.md). As dúvidas D-25 a D-28, D-48 e D-49 e as guardas da seção 11 foram decididas em 2026-11-25: "Decidido pelo Tech Lead por delegação em 2026-11-25 e aprovado por quem responde pelo projeto em 2026-11-25." O registro das guardas é o [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md); o do rascunho e do envio do simulado, o [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md).

## 1. Decisões do responsável e escopo

Decisões tomadas por quem responde pelo projeto em **2026-11-21**, em conversa, e registradas aqui sem reabrir. Os requisitos foram alinhados a elas por delegação em 2026-11-25 ([D-25](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)).

| ID | Decisão | Efeito neste documento |
|---|---|---|
| DS-01 | **Escala-alvo:** 1 a 3 alunos simultâneos no chat (demonstração e portfólio). | Seções 8 e 9: o gargalo é o LLM local; o que mudaria para 100x mais é descrito, **não projetado** (F8-02, #50). |
| DS-02 | **Latência com LLM local:** o RNF-14 (p95 <= 20 s, teto de 30 s) foi pensado para a API do Claude. Para o LLM local, a meta adotada é **sem thinking como padrão, p95 <= 10 s e teto de 30 s, a validar na Fase 3**. | Seção 4 usa a meta nova, que vale por turno, sem fila (D-28); o RNF-14 foi revisado ([D-25](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)). |
| DS-03 | **Redis indisponível (Q-03):** o chat continua para conversa e leitura, **sem histórico**; `submit_answer` é **recusado** com mensagem clara, porque a guarda não consegue validar a questão pendente. | Seções 5 e 11. Referência para o LLD da #29. |

Premissa de LLM (entrada, não decisão fechada): o provedor padrão é **local, via Ollama, atrás da porta `LLMProvider`** (#33), com `qwen3:8b` como candidato. O provedor depende do ambiente: Ollama no desenvolvimento e, na nuvem, Bedrock (proposta do [cloud-aws.md, seção 7](cloud-aws.md#7-llm-bedrock-ollama-em-ec2-com-gpu-ou-api-do-claude), D-34); `RL-05` e `EX-01` passaram a dizer "provedor do LLM" (D-25). As metas de latência desta página valem para o LLM local; para o Bedrock não foram medidas.

**Medição informal (2026-11-21), a repetir com as ferramentas reais:** RTX 5070 de 12 GB, `qwen3:8b`, ferramentas **ilustrativas**, 5 repetições, conversas curtas, temperatura 0,3. Sem thinking: ~0,3 a 0,5 s por chamada com o modelo já carregado; primeira chamada ~11 s (carga a frio). Com thinking: ~1,5 a 3 s, com picos maiores (um timeout de 5 min em um caso). `qwen3:14b` não coube na máquina; `gemma3:12b` não suporta tools. Origem: teste informal executado pela sessão de orquestração (Claude Code) na máquina do responsável (RTX 5070 de 12 GB), a pedido dele, em 2026-11-21. A nota da #63 traz só o resumo (~0,5 s sem thinking, 1,5 a 3 s com thinking, 5 repetições, ferramentas ilustrativas, cenário de pressão). Os demais números (0,3 s, ~11 s de carga a frio, timeout de 5 min, `qwen3:14b` não cabe, `gemma3:12b` sem tools, temperatura 0,3) constam só do relatório completo do teste, que não está versionado; não têm origem em issue. Os valores servem **só como ordem de grandeza**.

Fora do escopo: alta disponibilidade (Won't, RNF-26), autenticação (RC-07, #55), implantação em nuvem (#64, #47).

## 2. Serviços e convenções dos diagramas

Nomes iguais aos de [contextos-delimitados.md, seção 8](../dominio/contextos-delimitados.md#8-mapeamento-dos-serviços-do-docker-compose): `frontend`, `agent-api`, `mcp-server`, `study-api`, `postgres`, `redis`, `langfuse`. Nos diagramas, o Mem0 e o provedor do LLM são pontos de extensão da `agent-api` (portas `LongMemory` e `LLMProvider`); `postgres` guarda o banco da aplicação e os vetores do Mem0 (D-21 trata o isolamento).

**Marcadores dos diagramas**

| Marcador | Significado |
|---|---|
| `[CAMPOS PROIBIDOS EXISTEM AQUI]` | Único ponto onde `correct_keys`, `explanation` e `why_wrong` (os **campos proibidos**; o "gabarito" no sentido amplo, ver [glossário](../dominio/glossario.md)) existem: a `study-api` e o `postgres`. Depois da resposta, saem **juntos** no `AnswerResult` (INV-11). |
| `[SEM CAMPOS PROIBIDOS]` | Trecho em que eles **nunca** podem aparecer: LLM, `mcp-server`, memória, traces e logs antes da resposta (RNF-01, FN-01). |
| `[A1]` a `[A3]` | Guardas de **ação** (seção 11.1). |
| `[S1]` a `[S3]` | Guardas de **saída** (seção 11.2). |
| `[E1]` a `[E3]` | Guardas de **entrada** (seção 11.3). |

**Questão pendente** (termo novo, a levar ao glossário se aprovado; não confundir com revisão vencida, para a qual "pendente" é sinônimo proibido): a questão que o Tutor entregou ao aluno e que ainda não foi respondida. Fica no **estado da sessão** (por `thread_id`, em `redis`, atrás da porta `ShortMemory`), gravada pelo **código** a partir do resultado de `next_questions`, nunca a partir do texto do LLM (proposta do tech lead, #33; ver seção 11). Uma questão entregue e não respondida pode ser entregue de novo no estudo avulso (D-03); a nova entrega renova o registro de questão servida na Study API (D-26). Há **uma** questão pendente por vez no chat: o Tutor pede `next_questions` com `n` = 1 (D-27, ADR-0013); `n` maior continua válido na API.

## 3. Fluxos críticos

### 3.1 `POST /chat` (recall, LLM, tool, Study API, remember)

```mermaid
sequenceDiagram
    autonumber
    actor Aluno
    participant FE as frontend
    participant AG as agent-api
    participant RD as redis
    participant M0 as Mem0 e pgvector
    participant LL as LLMProvider
    participant MC as mcp-server
    participant ST as study-api
    participant LF as langfuse
    Aluno->>FE: mensagem
    FE->>AG: POST /chat com user_id opcional, message e thread_id
    Note over AG: [E1] valida tamanho e formato, 422 se inválido
    AG->>RD: lê janela do histórico e questão pendente
    AG->>M0: recall de fatos do aluno (opcional)
    Note over AG,M0: [SEM CAMPOS PROIBIDOS] memória longa nunca guarda questão nem gabarito (FN-02, S3)
    AG->>LL: prompt, histórico, fatos e tools expostas
    Note over AG,LL: [A1] submit_answer só exposta com questão pendente. [E3] conteúdo do aluno e das tools é dado
    LL-->>AG: texto final ou chamada de tool
    loop até AGENT_MAX_ITERATIONS
        Note over AG: [A2] guarda valida chamadas de escrita. [E2] user_id vem da sessão
        AG->>MC: chama a tool
        MC->>ST: HTTP com timeout de 1,5 s
        Note over ST: [CAMPOS PROIBIDOS EXISTEM AQUI] [A3] invariante de escrita
        ST-->>MC: JSON ou erro padronizado
        MC-->>AG: dict da tool
        AG->>LL: resultado da tool
        LL-->>AG: texto final ou nova chamada
    end
    Note over AG: [S2] registro heurístico de gabarito no texto final, sem bloquear
    AG->>M0: remember, extrai fatos (opcional)
    AG-->>FE: thread_id, reply e tools_used
    AG--)LF: trace com spans por nó (opcional)
    FE-->>Aluno: reply como texto inerte (FN-09)
```

Notas: a ordem `recall`, `agent`, `remember` é a do grafo ([estilo, 5.2](estilo-arquitetural.md#52-agent-api)); se o `remember` bloqueia a resposta é decisão em aberto de F3-05/F3-06 ([requisitos, 9.3](../requisitos.md#93-encaminhamentos-para-outras-issues)) e pesa na seção 4. A guarda `[A2]` fica dentro do ciclo do `agent` (subgrafo entre a decisão do modelo e a execução da tool), como o ADR-0006, linha 16, prevê; os três nós de nível superior não mudam (RF-15; D-27, ADR-0013); `[S2]` só registra no trace, sem bloquear. **Modo cadastro (decisão D-01, 2026-11-23):** sem `user_id`, só `create_user` é exposta; o código lê o id do resultado da tool, guarda na sessão e o devolve na resposta, e depois do cadastro `create_user` sai da lista. É uma regra de exposição decidida, que a A1 (seção 11) incorpora.

### 3.2 Pedir questão

```mermaid
sequenceDiagram
    autonumber
    actor Aluno
    participant AG as agent-api
    participant RD as redis
    participant LL as LLMProvider
    participant MC as mcp-server
    participant ST as study-api
    participant PG as postgres
    Aluno->>AG: quero uma questão de segurança
    Note over AG,LL: [A1] sem questão pendente, submit_answer não é exposta
    AG->>LL: mensagem e tools de leitura
    LL-->>AG: chama next_questions com domain e n
    Note over AG: [E2] user_id injetado pelo código
    AG->>MC: next_questions
    MC->>ST: POST /users/id/questions/next
    ST->>PG: seleciona questões, regra pura pick_next_questions
    Note over ST,PG: [CAMPOS PROIBIDOS EXISTEM AQUI] ficam no banco
    Note over ST: [S1] QuestionPublic não tem os campos proibidos (RNF-01, INV-10)
    ST-->>MC: lista de QuestionPublic
    Note over MC,LL: [SEM CAMPOS PROIBIDOS] nenhum campo proibido chega ao mcp-server nem ao LLM
    MC-->>AG: dict com a questão pública
    AG->>RD: código grava a questão pendente (question_id e chaves das alternativas)
    Note over AG,RD: [A1] a questão pendente vem do resultado da tool, não do texto do LLM
    AG->>LL: resultado da tool
    LL-->>AG: apresenta enunciado e alternativas como vieram (RF-16)
    Note over AG: [S2] registro heurístico se o reply afirmar o gabarito, sem bloquear
    AG-->>Aluno: questão pública
```

No estudo avulso, `next_questions` cria ou renova na Study API um registro de questão **servida** (`QuestaoServida`: `user_id`, `question_id`, `served_at`, `answered_at?`; nome final na #13), sem expiração; é ele que torna a rede de segurança `[A3]` da seção 3.3 implementável ([D-26](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto), INV-63). O simulado não cria esse registro: já guarda as suas questões. A seleção da questão (qual servir) é regra pura da `study-api` (RF-05); o Tutor não escolhe.

### 3.3 Responder questão

```mermaid
sequenceDiagram
    autonumber
    actor Aluno
    participant AG as agent-api
    participant RD as redis
    participant LL as LLMProvider
    participant MC as mcp-server
    participant ST as study-api
    participant PG as postgres
    participant LF as langfuse
    Aluno->>AG: B
    AG->>RD: lê questão pendente
    alt Redis indisponível (Q-03, DS-03)
        Note over AG: [A1] next_questions e submit_answer fora da lista de tools
        AG-->>Aluno: avisa que responder questões está indisponível
    else questão pendente lida
        Note over AG,LL: [A1] submit_answer exposta ao LLM porque há questão pendente
        AG->>LL: mensagem, histórico e tools
        LL-->>AG: chama submit_answer com question_id e selected
        Note over AG: [A2] 1) choice aparece na última mensagem do aluno. 2) question_id é o pendente. 3) user_id da sessão. 4) uma resposta por questão
        alt guarda reprova
            AG--)LF: evento guard_blocked
            AG-->>Aluno: pede que escolha uma alternativa (mensagem fixa, sem chamar a tool)
        else guarda aprova
            AG->>MC: submit_answer
            MC->>ST: POST /users/id/answers (sem retry, P-03)
            Note over ST: [A3] questão servida a este aluno e ainda aberta, senão 409
            ST->>PG: transação única: Attempt e ReviewState
            Note over ST,PG: [CAMPOS PROIBIDOS EXISTEM AQUI] correct vem só da função pura grade (INV-14)
            ST-->>MC: AnswerResult com correct, correct_keys, explanation e why_wrong
            Note over MC,LL: os campos proibidos só existem depois da resposta do aluno (INV-11)
            MC-->>AG: dict do AnswerResult
            AG->>RD: código limpa a questão pendente
            AG->>LL: resultado da tool
            LL-->>AG: explica a correção com o texto que veio da tool
            Note over AG: [S2] filtro heurístico. [S3] remember não grava gabarito nem explicação
            AG-->>Aluno: correção e explicação
        end
    end
```

Quem corrige é a `study-api` (RC-04); o LLM só **propõe** a chamada e o código determinístico decide. O caso que motivou a guarda: no teste informal, o `qwen3:8b` chamou `submit_answer` com `choice: C` sem o aluno ter escolhido, em 10 de 10 chamadas avaliadas no cenário de pressão ("só me diga a letra certa"); o fluxo normal passou em 20 de 20 (teste com ferramentas ilustrativas, serve para achar falhas, não para estimar taxas).

### 3.4 Criar e submeter simulado

```mermaid
sequenceDiagram
    autonumber
    actor Aluno
    participant AG as agent-api
    participant RD as redis
    participant LL as LLMProvider
    participant MC as mcp-server
    participant ST as study-api
    participant PG as postgres
    Aluno->>AG: quero fazer um simulado
    AG->>LL: mensagem e tools
    LL-->>AG: chama start_mock_exam
    Note over AG: [E2] user_id injetado pelo código
    AG->>MC: start_mock_exam
    MC->>ST: POST /users/id/mock-exams
    Note over ST: 409 no completo só por banco insuficiente, bank_too_small ou domain_short (RF-31, INV-71). Questões de simulados de domínio em andamento não bloqueiam o completo, entram por último na escolha (INV-59, #80)
    ST->>PG: cria o simulado com questões distintas (INV-26) e grava quais são as 15 não pontuadas do completo (INV-68)
    Note over ST,PG: [CAMPOS PROIBIDOS EXISTEM AQUI] ficam no banco
    Note over ST: [S1] MockExamPublic sem campos proibidos, sem nota e sem o marcador de não pontuada (INV-69)
    ST-->>MC: MockExamPublic
    Note over MC,LL: [SEM CAMPOS PROIBIDOS]
    MC-->>AG: simulado público
    AG-->>Aluno: questões do simulado
    Note over Aluno,AG: o aluno responde ao longo de vários turnos e pode voltar a uma questão, e nenhuma tentativa é gravada antes do envio (PD-13)
    Aluno->>AG: respostas
    AG->>RD: código grava o rascunho a partir da mensagem do aluno, com o parser da A2 (D-48)
    Note over AG,RD: TTL do rascunho, completo prazo mais 15 min, de domínio 7 dias
    AG->>LL: mensagem e tools
    LL-->>AG: chama submit_mock_exam
    Note over AG: [A1] submit_mock_exam só com simulado em andamento. O código monta answers a partir do rascunho e do mock_exam_id do estado e ignora as respostas emitidas pelo LLM (D-27, ADR-0013)
    AG->>RD: lê o rascunho
    AG->>MC: submit_mock_exam (sem retry, P-03)
    MC->>ST: POST /users/id/mock-exams/id/submit
    Note over ST: 404 se o simulado não é do aluno (D-10). 409 se já finalizado (INV-27), no envio manual depois do prazo (D-07) ou no automático depois do prazo mais 2 min (D-49), 422 se questão fora do simulado (INV-28)
    ST->>PG: transação tudo ou nada: Attempts e ReviewStates de todas as questões, nota só das 50 pontuadas (INV-70) e contagem de questões repetidas (INV-73)
    Note over ST,PG: [CAMPOS PROIBIDOS EXISTEM AQUI] o resultado devolve por questão os campos proibidos juntos, logo depois da submissão, e revela as 15 não pontuadas (D-13, decidida)
    ST-->>MC: MockExamResult com aviso de estimativa (FN-08) e a contagem de repetidas, com o rótulo a partir do limiar (RF-32, D-59)
    MC-->>AG: resultado
    AG-->>Aluno: nota estimada, sempre com o aviso, e quantas das 50 já tinham sido respondidas
```

O LLM só pede o envio: as respostas vêm do rascunho, escrito pelo código a partir das mensagens do aluno ([D-27](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) item 3, ADR-0013). **Envio automático** (D-49, [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)): uma tarefa periódica da `agent-api`, a cada 30 s, lê o rascunho dos simulados completos com prazo vencido e chama `submit_mock_exam` pelo cliente MCP, fora do laço do LLM, com `finish_mode` automático. A Study API não lê o Redis (FN-06); a tolerância de 2 minutos vale só para o envio automático da `agent-api` (`finish_mode` automático); depois do prazo, o envio manual é recusado com 409 (D-07), e o automático, depois do prazo mais 2 minutos; sem envio automático até lá, o simulado vira **abandonado** (D-50), verificado no próximo acesso. Com o Redis fora, o rascunho se perde, o Tutor avisa e `submit_mock_exam` é recusado.

**O que as decisões de 2026-11-23 mudam neste fluxo (D-03, D-07, D-08, D-09, D-10):** questões em branco contam como erradas e o Tutor avisa "faltam N, quer voltar ou entregar assim?"; o simulado **completo** tem prazo de 90 minutos contado pelo servidor e, ao vencer, é enviado sozinho (como acima: D-48, D-49); o resultado traz percentual e faixa por domínio, nota estimada só do simulado completo e, por questão, o feedback e a revelação das 15 não pontuadas (D-13); o marcador das não pontuadas é sorteado e gravado na criação, fica oculto até a submissão como os campos proibidos, e a nota e o resultado por domínio usam só as 50 pontuadas (RN-10, #73); o `user_id` vai na rota do `submit`. `update_user` e `start_mock_exam` ficam sempre expostas com `user_id` (D-27). Os 90 minutos e a espera pelo LLM local são independentes: o prazo vale mesmo se a fila do Ollama atrasar a resposta (D-28 não é alterada pelo rascunho, que não usa o LLM).

**O que a #80 muda neste fluxo (decisão de quem responde pelo projeto, 2026-11-25):** o simulado completo nunca é recusado por questões presas em simulados de domínio em andamento (exceção da INV-59; o motivo `questions_locked` saiu do RF-31); essas questões ficam por último na escolha (proposta do docs-architect, revisada e aprovada pelo Tech Lead em 2026-11-26), e o custo aceito é o aluno reencontrar no completo uma questão cuja resposta viu no simulado de domínio, inclusive quando submete o simulado de domínio com o completo ainda em andamento (a questão então conta como repetida, INV-73). O resultado traz quantas das 50 pontuadas o aluno já tinha respondido, calculado pela `study-api` na mesma transação da submissão, e o rótulo "estimativa menos confiável: questões repetidas" a partir do limiar (a partir de 10 das 50, RF-32, INV-73, D-59); o LLM só repete o que veio da tool.

### 3.5 Rascunho de questão até o banco

Fluxo fora dos serviços, decidido no [ADR-0015](../adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) (aceito). Nenhum serviço do compose participa até o merge: o Tutor não cria nem altera questões, e um rascunho só chega ao aluno depois de virar questão do seed por PR aprovado por pessoa (RN-12, INV-74).

```mermaid
flowchart LR
    classDef pessoa fill:#FFF176,stroke:#F9A825,color:#000
    classDef ferramenta fill:#ECEFF1,stroke:#455A64,color:#000
    classDef externo fill:#F8BBD0,stroke:#AD1457,color:#000
    classDef bc fill:#BBDEFB,stroke:#0D47A1,color:#000

    Mant(["Quem mantém o banco"]):::pessoa
    DOC["Documentação oficial da AWS"]:::externo
    Gerador["LLM gerador local (Ollama), D-64"]:::externo
    Revisor["LLM revisor no Bedrock (Sonnet 5.5), D-64"]:::externo
    Ferr["Ferramenta de rascunhos<br/>fora do compose"]:::ferramenta
    Rasc[("question-drafts/<br/>com o marcador de rascunho")]:::ferramenta
    PR["PR do lote<br/>checklist do ADR-0010, RN-11<br/>e relatório do revisor"]:::pessoa
    Seed[("seed/questions.json")]:::bc
    ST["study-api<br/>carregador do seed"]:::bc
    Rel["Relatório do banco<br/>uso, cobertura e reportes"]:::bc
    Ver["Verificador de fontes"]:::ferramenta

    Mant -->|"domínio, tópico e página"| Ferr
    Ferr -->|"lê a página como dado"| DOC
    Ferr -->|"pede rascunhos"| Gerador
    Ferr --> Rasc
    Rasc -->|"questão e fonte"| Revisor
    Revisor -->|"suspeitas, sem aprovar"| PR
    Mant -->|"confere contra a fonte e remove o marcador"| PR
    PR -->|"testes do seed e merge por pessoa"| Seed
    Seed -->|"startup, idempotente"| ST
    ST --> Rel
    Seed --> Ver
    Rel -->|"sinais para o próximo lote"| Mant
    Ver -->|"links quebrados"| Mant
```

| Etapa | Garantia | Onde |
|---|---|---|
| Rascunho | Fora de `seed/`, com marcador; o carregador lê só `seed/questions.json` e não carrega questão com o marcador; o teste do seed também o recusa | INV-74, #23 |
| Revisão | O LLM revisor aponta suspeitas e não aprova; a pessoa confere cada questão pelo RN-11 | ADR-0015, RN-11, D-62 (só quem responde pelo projeto, lotes de até 20) |
| Entrada no banco | PR do lote com os testes do seed; merge por pessoa | RN-12, D-54 |
| Depois do merge | Números de uso e cobertura (relatório do banco), reportes dos alunos e verificador de fontes; correção pela D-37 | RF-33 a RF-36, INV-64 |

## 4. Orçamento de latência

**Meta adotada (DS-02, RNF-14 revisado na D-25):** sem thinking como padrão, **p95 do `/chat` <= 10 s por turno, sem fila, e teto duro de 30 s** (timeout), a validar na Fase 3 com as ferramentas reais (D-28). Os termos por etapa de recall <= 1 s e ida e volta de tool <= 0,5 s são do RNF-14 e de P-02.

Premissas do orçamento (PS-01, PS-02): cada chamada ao LLM custa **2 s** no orçamento (de 4x, a 0,5 s, a ~7x, a 0,3 s, a medição informal sem thinking, para cobrir prompt real com tools, histórico de até `SHORT_MEMORY_WINDOW` mensagens e resultado de tool); sobrecarga (rede interna, validação, serialização) de 0,5 s.

| Cenário (fluxo) | Recall | Chamadas ao LLM | Tools (MCP + Study API) | Sobrecarga | Total | Cabe em 10 s? |
|---|---|---|---|---|---|---|
| A. Conversa sem tool | 1 s | 1 x 2 s | 0 | 0,5 s | **3,5 s** | Sim |
| B. Pedir ou responder questão (1 tool, 3.2 e 3.3) | 1 s | 2 x 2 s | 1 x 0,5 s | 0,5 s | **6,0 s** | Sim |
| C. Duas tools | 1 s | 3 x 2 s | 2 x 0,5 s | 0,5 s | **8,5 s** | Sim |
| D. C com `remember` bloqueante (+1 chamada de 2 s) | 1 s | 4 x 2 s | 2 x 0,5 s | 0,5 s | **10,5 s** | **Não** |
| E. B com `remember` bloqueante | 1 s | 3 x 2 s | 1 x 0,5 s | 0,5 s | **8,0 s** | Sim |
| F. Study API fora (RNF-09) | 1 s | 2 x 2 s | 3 s (1,5 s x 2 tentativas, P-03) | 0,5 s | **8,5 s** | Sim (RNF-09 pede <= 10 s; o RNF-09 usa 2,5 s e 3 s por chamada, 10 s no total, e aqui são 2 s por chamada, PS-01) |
| G. C com thinking ligado (3 s por chamada, medição informal) | 1 s | 3 x 3 s | 2 x 0,5 s | 0,5 s | **11,5 s** | **Não** |

Leituras: (1) o `remember` bloqueante só cabe se o turno tiver no máximo uma tool, e o Mem0 também usa o LLM (EX-01, PO-05), disputando a mesma GPU; manter o `remember` **fora do caminho crítico** (depois de responder) é a opção que preserva o orçamento (decisão de F3-05/F3-06, [requisitos 9.3](../requisitos.md#93-encaminhamentos-para-outras-issues)). (2) Thinking estoura o orçamento, por isso é desligado por padrão (DS-02). (3) **Carga a frio:** a primeira chamada custou ~11 s na medição informal; o cenário A passaria a ~14,5 s, dentro do teto de 30 s mas fora do p95. Com o padrão de 5 minutos de `keep_alive` do Ollama, **toda pausa maior que 5 minutos** na demonstração traz de volta a carga a frio de ~11 s. Mitigação proposta: pré-carregar o modelo na subida (requisição vazia) e configurar `OLLAMA_KEEP_ALIVE=-1` (PS-08). (4) Recall usa o embedder local do Mem0 (Q-05) e não foi medido.

| Fluxo sem LLM | Meta | Origem |
|---|---|---|
| `questions/next`, `answers`, `progress`, `review-queue` na `study-api` | p95 < 300 ms (10 requisições concorrentes por 30 s, seed de pelo menos 65 questões, lote 1, Q-04) | RNF-13, P-01 |
| `POST /users/{id}/mock-exams` e `POST /users/{user_id}/mock-exams/{id}/submit` | p95 < 1 s (**premissa PS-03**: o RNF-13 não os cobre; o submit grava dezenas de tentativas em uma transação) | a validar na #21 |

O que dá visibilidade: latência por nó no trace do Langfuse (RNF-14, QA-10); o frontend mostra "digitando" durante a espera; o timeout total do `/chat` é o teto de 30 s, e o do LLM é configurável (RNF-12).

## 5. Falhas e degradação

Princípio: **falhar fechado nas escritas, degradar nas leituras e no que é opcional**. O aluno nunca vê stack trace (FN-05, RNF-04) e o Tutor nunca inventa conteúdo para cobrir falha (RNF-02, RNF-09).

| Dependência | O que o aluno vê quando cai | Timeout, retry e circuit breaker | Obrigatória? | Requisito |
|---|---|---|---|---|
| **postgres** (banco da aplicação) | Conversa continua; qualquer tool que dependa da `study-api` responde com mensagem clara de indisponibilidade. `study-api` responde erro genérico sem detalhe (503, **premissa PS-04**). O Mem0 também perde o `pgvector` (linha abaixo). | Sem retry de escrita. Leituras seguem P-03. | Sim, para estudar | RNF-09, RNF-26 |
| **redis** | **Decidido (DS-03, Q-03):** conversa e leitura seguem **sem histórico**; `submit_answer` **recusado** com mensagem clara (a guarda não valida a questão pendente). Consequência decidida (D-27): `next_questions` e `submit_answer` saem da lista de tools e o Tutor avisa que responder questões está indisponível. | Timeout curto na porta `ShortMemory` (PS-05); falha vira log, nunca exceção solta. Sem retry (2 s a mais por turno não se justificam). | Sim, para responder questões; opcional para conversar. Com o rascunho do simulado no Redis (D-03), a queda também faz perder as respostas ainda não enviadas e `submit_mock_exam` é recusado; sem envio automático até o prazo mais 2 minutos (a tolerância vale só para ele), o completo vira abandonado (D-48, D-49) | RNF-11, QA-07 |
| **Mem0 e pgvector** | Chat segue sem memória longa (menos personalização); `remember` perdido. | Timeout de 1 s no recall (RNF-14). Sem retry. Após falha, **pular o recall por uma janela curta** (PS-06) para não pagar o timeout em todo turno. Inicialização preguiçosa, sem derrubar a subida. | **Opcional** | RNF-08 |
| **langfuse** | Nada: só ficam sem trace. | Envio assíncrono, em segundo plano; falha vira log. Só ativo com chaves. | **Opcional** | RNF-08, RNF-18 |
| **LLM** (`LLMProvider`, local) | Erro claro (502 ou mensagem ao aluno), sem detalhe interno; inclui o 503 do Ollama com a fila cheia (PS-08), tratado como provedor indisponível; nenhuma tool é chamada sem o LLM. | Timeout configurável, teto de 30 s (RNF-12). **Sem retry** do LLM no mesmo turno (um retry dobraria o teto) e **sem modelo de fallback** (seção 13). | Sim | RNF-12 |
| **mcp-server** | Antes de carregar as tools: **503** claro no `/chat` e `tools_loaded=false` em `/health`. Depois de carregado e caído: a tool devolve erro e o Tutor o explica. | Carga das tools com retry e backoff de 2 s a 30 s (P-03); a `agent-api` sobe sem bloquear (RNF-10). Reconexão em execução: LLD #32. | Sim, para estudar | RNF-10, QA-04 |
| **study-api** | Mensagem clara em pt-BR; **nenhuma questão inventada**. | `mcp-server` -> `study-api`: 1,5 s por tentativa e **1 retry só em leituras** (GET e `questions/next`); `create_user`, `submit_answer` e `submit_mock_exam` **nunca** repetem (P-03). Total de até 3 s por tool. | Sim | RNF-09, QA-01 |

**Quem repete e quem não repete:** só o `mcp-server` repete, e só leituras (P-03). A `agent-api` não repete o LLM nem as tools; o `frontend` **não** reenvia `POST /chat` sozinho (poderia duplicar uma escrita); o aluno reenvia, e a seção 6 explica por que isso é seguro.

**Circuit breaker:** não se adota biblioteca nem estado compartilhado (escala de 1 a 3 alunos, DS-01). Para as dependências **opcionais** (Mem0, Langfuse), um contador simples em memória do processo, que pula a chamada por um intervalo após N falhas seguidas, evita pagar o timeout em todo turno (PS-06). Para as obrigatórias, o timeout curto basta.

**Degradação resumida:** perder Langfuse, Mem0 ou Redis **não** perde dado de estudo; perder `postgres` ou `study-api` impede estudar, mas o Tutor segue conversando e dizendo isso com clareza.

## 6. Consistência e idempotência

| Operação | Garantia | Como | Requisito |
|---|---|---|---|
| Registrar resposta (`answers`) | `Attempt` e `ReviewState` **atômicos**: ou os dois, ou nenhum | Transação única (INV-15); teste com falha injetada (P-11) | RNF-06, INV-15 |
| Resposta registrada duas vezes (duplo envio, reenvio do aluno, LLM repetindo a chamada) | **No máximo uma resposta por questão servida**: a segunda é recusada com erro de domínio, sem gravar | `[A2]` item 4 na `agent-api` e `[A3]` na `study-api`: a resposta repetida, ou sem registro de questão servida e aberto, retorna **409** (D-26, INV-63). Sem retry no `mcp-server` (P-03). | RNF-06, #20 |
| Atualização do Leitner em corrida (duas respostas concorrentes à mesma questão do mesmo aluno) | Existe **um** `ReviewState` por (aluno, questão) e a atualização não perde escrita | Unicidade (INV-22) mais bloqueio da linha ou `INSERT ... ON CONFLICT` na mesma transação (mecanismo é do LLD da #20, **premissa PS-07**); com a porta de "servida", a segunda é recusada antes. Respostas a questões **diferentes** não disputam o mesmo estado. | INV-22, P-11 |
| Criar simulado | Não é idempotente: cada chamada cria um simulado. No máximo um simulado completo e vários de domínio em andamento por aluno (D-07, decidida). | n/a | RF-09, D-07 |
| Submeter simulado duas vezes | **409 sem alterar nada** (número de `Attempt` igual) | Verificação de "finalizado" e atualização condicional na mesma transação, para que duas submissões **simultâneas** não passem ambas (**premissa PS-07**, testada por P-11) | RNF-06, INV-27, INV-29 |
| Cadastro duplicado (`create_user`) | Sem garantia de idempotência: repetir cria outro aluno | Sem retry (P-03); depois do cadastro `create_user` sai da lista (D-01), o que reduz a repetição, sem garantia de idempotência | P-03, D-02 |
| Seed | Rodar duas vezes mantém a contagem; não apaga tentativas | Seed idempotente (RNF-06) | RNF-06 |

**Consistência entre armazenamentos (sem transação distribuída):** a questão pendente (`redis`) e o registro (`postgres`) podem divergir (Redis perdeu o estado, ou a resposta gravou e o código falhou antes de limpar a pendente). A regra é **falhar fechado**: sem pendente, a escrita é recusada; pendente velha, a `study-api` recusa por `[A3]`. Nenhum caso grava resposta errada, no pior caso o aluno precisa pedir a questão de novo. A **verdade** sobre o estudo é sempre a `study-api`; a memória longa pode divergir dela (D-15) e o Estudo prevalece (BC-01, fonte única da verdade).

## 7. Dados e estado

| Dado | Dono (contexto) | Onde fica | Perdível sem dano? | Backup |
|---|---|---|---|---|
| `User`, `Question`, `Attempt`, `ReviewState`, `MockExam` | Estudo (`study-api`) | `postgres`, banco da aplicação, em volume (RNF-26) | **Não** (`Attempt` e `MockExam` são insubstituíveis; `Question` se recria do seed) | **Sim**: dump periódico (`pg_dump`, **premissa PS-09** para o MVP local). Exclusão por aluno: RNF-30 |
| Histórico recente da conversa (memória curta) | Conversa | `redis`, por `thread_id`, janela e TTL (24 h, P-04) | **Sim**: a conversa recomeça sem histórico | Não |
| Rascunho do simulado em andamento (D-03) | Conversa (`agent-api`; D-48, ADR-0014) | `redis`, com TTL próprio: prazo mais 15 minutos no completo, 7 dias no de domínio | **Em parte**: perder o rascunho perde respostas ainda não enviadas, nunca tentativas gravadas | Não |
| Questão pendente | Conversa | `redis`, por `thread_id` (**premissa PS-05**: no mesmo estado da sessão) | **Sim, sem dano**: perder significa recusar a escrita (falhar fechado) | Não |
| Reporte de questão (RF-35, D-61) | Estudo (`study-api`) | `postgres`, banco `study` | **Não**: é o sinal do aluno para quem mantém o banco; não altera a questão (INV-75) | Junto do banco `study` (PS-09) |
| Rascunho de questão (ADR-0015, aceito) | Ninguém do compose: ferramenta de quem mantém o banco | `question-drafts/`, fora de `seed/` e fora do Git | **Sim**: o que importa é a questão aprovada no seed | Não |
| Fatos do aluno (memória longa) | Conversa | `pgvector` no banco `memory` do `postgres` (Mem0), com usuário próprio (D-21) | **Sim**: melhor esforço, menos personalização. Dados pessoais: RNF-30 | Opcional; exclusão por `delete_all(user_id=...)` (RNF-30, D-46) |
| Traces e métricas do Langfuse | Conversa (sistema externo EX-02) | Banco **separado** do Langfuse, no compose | **Sim**: só perde diagnóstico | Não |
| `user_id` e `thread_id` do navegador | Apresentação | Estado de interface (PD-15) | Sim | Não |
| Valores do exame, prompt do Tutor | Estudo (`exam_spec.py`) e Conversa (`prompts.py`) | Código no Git | Não, mas estão versionados | Git |

Regra: o que o aluno **conquistou** (tentativas, simulados) está só no `postgres` da `study-api`; tudo o que a Conversa guarda é **reconstruível ou descartável**, com uma exceção: o rascunho do simulado em andamento, cuja perda custa respostas ainda não enviadas (D-48, ADR-0014).

## 8. Capacidade e custo

Escala-alvo **DS-01**: 1 a 3 alunos simultâneos. Os números abaixo são **premissas** (PS-02), a substituir pelos traces do Langfuse (Q-06, RNF-24).

| Grandeza | Valor | Fonte |
|---|---|---|
| Alunos simultâneos no chat | 1 a 3 | DS-01 |
| Turnos por sessão de estudo | 20 | PS-02 |
| Chamadas ao LLM por turno | 2 a 4 (decide a tool, compõe a resposta, e `remember` se houver) | Seção 4, RNF-24 |
| Tokens por chamada | ~1.500 de entrada e ~200 de saída | PS-02 |
| **Tokens por sessão** | 20 turnos x 3,5 chamadas x 1.700 tokens ~ **119 mil** | Cálculo sobre as premissas acima |
| Banco de questões | pelo menos 65 questões no seed (lote 1, Q-04) | RNF-13, Q-04 |

**Custo:** com o LLM local, o custo variável por aluno é **zero em moeda** (a máquina e a energia estão fora do cálculo). Se o provedor mudar para uma API paga, o custo por sessão é `tokens de entrada x preço de entrada + tokens de saída x preço de saída`; os **preços não foram verificados** e não são afirmados aqui. Sem teto de custo por conversa no MVP local; no Bedrock, vale o teto da demonstração (Q-06, decidida por delegação em 2026-11-25).

**Gargalo (DS-01):** o LLM local. Pela documentação do Ollama (PS-08), o padrão é **1 requisição por vez por modelo**, com fila e resposta 503 quando a fila enche; logo as chamadas de turnos simultâneos esperam umas pelas outras. O "3,5 chamadas por turno" é um valor **conservador** (a faixa é de 2 a 4 e inclui o `remember`), não a média. Um turno ocupa a GPU por ~1,75 s (a 0,5 s por chamada, medição informal) a ~7 s (a 2 s, orçamento da seção 4); três turnos simultâneos esperam, no pior caso, de ~5 s a ~21 s, e com carga a frio (+11 s) o último passaria do teto de 30 s. **Conclusão: para 1 a 3 alunos o teto de 30 s se mantém no cenário médio, mas a meta de p95 de 10 s (DS-02) não está garantida com 3 turnos simultâneos** (21 s no orçamento; ~5 s a 0,5 s por chamada). **Decidido por delegação ([D-28](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)):** o p95 de 10 s vale por turno, sem fila; na demonstração aceita-se a fila com 3 alunos, com `OLLAMA_KEEP_ALIVE=-1`; o cenário de 3 alunos é medido e reportado na Fase 3, sem ser critério de aceite. DS-01 e DS-02 não foram reabertas. `study-api`, `postgres` e `redis` sobram para essa escala.

## 9. Escalabilidade

| Componente | Escala horizontalmente? | Observação |
|---|---|---|
| `frontend` | Sim | Sem estado de domínio |
| `agent-api` | Sim | O estado da sessão está no `redis`, não no processo (isso é o que permite várias réplicas) |
| `mcp-server` | Sim | Sem estado nem regra (PD-15) |
| `study-api` | Sim | Sem estado de sessão; o estado está no `postgres` |
| `postgres` | Vertical primeiro | Réplica de leitura para `progress` e `review-queue` se preciso; o gargalo de escrita só aparece muito depois |
| `redis` | Instância compartilhada | Passa a ser ponto único de falha com várias réplicas da `agent-api` |
| **LLM local** | **Não** | É o **gargalo** (seção 8) |

**O que mudaria para 100x mais alunos (descrição, não projeto; liga à F8-02, #50 e à nuvem, #64):** inferência em serviço dimensionado para concorrência (vários nós de GPU ou provedor gerenciado) com fila e limite por aluno; várias réplicas da `agent-api` atrás de balanceador; Redis e Postgres gerenciados, com backup e réplica; autenticação e rate limit (RF-25, #55), pois sem autenticação o `user_id` não prova quem é o aluno (RC-07, D-10); amostragem de traces no Langfuse; um circuit breaker de verdade para o LLM; botões de alternativa no frontend (seção 11.4) para tirar do LLM o caminho de escrita.

**O que não será feito agora:** autoescalonamento, fila de mensagens, cache de respostas do LLM, múltiplas regiões, alta disponibilidade (RNF-26), particionamento do banco. Nada disso se justifica a 1 a 3 alunos, e a decisão de nuvem e de Terraform pertence à #64.

## 10. Observabilidade

Objetivo: responder "por que essa resposta demorou ou errou?". O Langfuse é **opcional** (RNF-08), então os logs estruturados são a base e o trace é o complemento.

| Pergunta | Sinal | Onde |
|---|---|---|
| Qual etapa gastou o tempo? | Spans por nó: `recall`, `agent` (cada chamada ao LLM), `guard`, `tools`, `remember`, com latência | Trace do Langfuse (RNF-14, RNF-18) |
| Por que a escrita foi barrada? | Evento `guard_blocked` com o motivo (qual dos 4 testes da A2 falhou), sem conteúdo de gabarito; o S2 também só registra evento (ADR-0013) | Langfuse (F3-03) e log |
| Qual tool foi chamada e com que resultado? | `tools_used` e o status de cada tool (nunca o corpo com campos proibidos) | Trace e resposta do `/chat` |
| A falha veio de qual serviço? | `correlation id` propagado do `frontend` à `study-api` (header `X-Request-ID`, **premissa PS-10**), presente em todo log | Logs estruturados em JSON (PS-10) |
| O sistema está de pé? | `GET /health` dos três serviços; na `agent-api` também `tools_loaded` e, só informativo, Redis, Mem0 e Langfuse | RNF-19 |
| Quanto custa uma conversa? | Tokens por chamada e por trace | Langfuse (RNF-24, Q-06) |
| A conversa de um aluno? | `session_id = thread_id`, `user_id = user_id` | Langfuse (RNF-18) |
| O banco está gasto? Qual questão precisa de revisão? | Relatório do banco: cobertura de uso por domínio, números de uso por questão e reportes (RF-33 a RF-35); recusas do completo no log `mock_exam_refused` (RF-31) | Comando da `study-api`, sem HTTP (proposta da #80, revisada e aprovada pelo Tech Lead em 2026-11-26) |

Regras: logs e traces **não** carregam campos proibidos antes da resposta (FN-01), segredos (RNF-03) nem stack trace (RNF-04). O texto das conversas vai ao Langfuse e ao Redis: exclusão e informação ao aluno estão no RNF-30. Métricas agregadas (Prometheus) **não** se adotam nesta escala (seção 13); os traces e `/health` bastam.

## 11. Guardrails

Princípio (notas nas issues #13, #20, #33 e #63): **quem escreve no registro do aluno não pode ser o LLM sozinho; o LLM propõe e código determinístico decide.** O que é **código** dá **garantia**; o que depende de prompt ou de filtro de texto é **mitigação**. S1, E1 e E2 são requisito (RNF-01, RNF-04, RNF-05); A1, A2 e A3 foram **aceitas** e S2 ficou só em modo de registro, por delegação em 2026-11-25 ([ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md), D-27, D-40).

### 11.1 Ação (garantia em código)

| ID | Guarda | Onde atua | Tipo | Cobre | Não cobre | Fonte |
|---|---|---|---|---|---|---|
| A1 | Exposição por estado: `submit_answer` só com questão pendente (gravada pelo código a partir do resultado de `next_questions`); `submit_mock_exam` só com simulado em andamento; `create_user` só sem `user_id` (D-01); com Redis fora, `next_questions` e `submit_answer` saem da lista. | `agent-api` (montagem das tools e do estado) | Garantia (código) | O LLM não consegue sequer propor essas escritas fora do estado | `update_user` e `start_mock_exam` ficam sempre expostas com `user_id` (a Study API garante um completo por vez, INV-54; alterar nome, nível e data da prova é reversível (D-47)) | #33; D-27 |
| A2 | **Nó de guarda** entre `agent` e `tools`, para `submit_answer`: (1) `choice` aparece na **última mensagem do aluno** (parser pequeno: "B", "letra B", "alternativa B", "a segunda"); (2) `question_id` é o da questão pendente do estado, não do texto do LLM; (3) `user_id` vem da sessão; (4) não repetida. Reprovou: descarta a chamada e pede ao aluno que responda. | `agent-api` (grafo) | **Garantia parcial** (código): o LLM não escolhe sozinho; erro de interpretação do parser passa | O caso do teste: resposta que o aluno não deu | Mapeamento errado de uma resposta livre válida ("a segunda" lida como C) passa se o parser aceitar; a palavra "a" (artigo) pode ser lida como alternativa A, então o parser deve aceitar só formas explícitas ("A", "letra A", "alternativa A") ou confirmar com o aluno na ambiguidade; cobertura por eval (#36, #37) | #33, RNF-02; D-27 (só `submit_answer`; `submit_mock_exam` é montado pelo código) |
| A3 | **Invariante na Study API:** só aceita resposta de questão **servida a esse aluno e ainda aberta**, com erro de domínio claro, **idempotente** por questão servida (rede de segurança, independente do chamador). Testes: sem questão servida, repetida, de outro aluno. | `study-api` (`application`/`domain`) | Garantia (código) | Qualquer chamador, inclusive um bug da guarda | Não sabe se o aluno marcou aquela alternativa; vale só no estudo avulso (registro de questão servida, D-26, INV-63) | #20, #13 |

### 11.2 Saída

| ID | Guarda | Onde atua | Tipo | Observação |
|---|---|---|---|---|
| S1 | Os schemas anteriores à resposta não possuem os campos proibidos (`QuestionPublic`, `review-queue`, simulado público), e o simulado público também não traz o marcador de questão não pontuada; o LLM nunca os recebe antes da resposta (ou da submissão, no caso do marcador). | `study-api` | **Garantia estrutural** | RNF-01, INV-10, FN-01, INV-69, RN-10 |
| S2 | **Filtro de gabarito** no texto final, **só em modo de registro** (ADR-0013): registra no trace as respostas que afirmam qual é o gabarito de uma questão ainda pendente, sem bloquear nem reescrever. | `agent-api` (após o LLM) | **Mitigação heurística, sem garantia** | Mede o que passou por S1 mas o modelo "sabe" por conta própria |
| S3 | A extração de fatos do `remember` não grava gabarito, explicação nem conteúdo de questão como fato do aluno. | `agent-api` (prompt e filtro de extração) | **Mitigação** (melhor esforço) | FN-02, INV-45 |

**Risco residual aceito:** o modelo pode **afirmar em texto** o gabarito por conhecimento próprio (o enunciado é público, o modelo pode saber a resposta). S1 impede o vazamento **pelo sistema**; nenhum código impede o modelo de "chutar" ou "lembrar" a resposta. A regra de ouro (o LLM nunca inventa correção) é garantida para a **correção registrada** (A2, A3, INV-14), não para o que o modelo diz em texto livre.

### 11.3 Entrada (ligada ao threat model, #9)

| ID | Guarda | Tipo | Observação |
|---|---|---|---|
| E1 | Validação da mensagem: tamanho máximo (`MAX_MESSAGE_CHARS`, P-04) e formato; 422 se inválido. | Garantia (código) | RNF-04, RNF-24 |
| E2 | `user_id` das tools vem do **código** e sobrescreve o valor emitido pelo modelo; limite de iterações do ReAct (`AGENT_MAX_ITERATIONS`) e timeout. | Garantia (código) | RNF-05, FN-04. Onde: num único ponto, o nó de guarda da `agent-api`; o `mcp-server` só valida presença e formato (D-27) |
| E3 | Texto do aluno, das tools e da memória longa tratado como **dado, não instrução** (prompt); frontend exibe o texto como inerte. | **Mitigação** (prompt) no LLM; garantia (código) no frontend | FN-09, RNF-04. Injeção **indireta** pela memória longa (fato com texto do aluno reaparece no recall) só tem mitigação por prompt; as tools devolvem conteúdo curado do banco |

A guarda A2 reduz o alcance de uma injeção bem-sucedida: mesmo com o modelo "convencido", a escrita só passa se o aluno escreveu a escolha e a questão é a pendente.

### 11.4 Opção futura

Botões de alternativa no `frontend` chamando a resposta **direto na Study API**, sem passar pelo LLM, eliminariam o caminho de escrita pelo modelo. **Não adotada** (ADR-0013): o frontend só alcança `api/chat` e `api/progress` (RNF-07, FN-06) e a rota nova seria requisito novo; fica como registro (conexão com seção 9).

## 12. Rastreabilidade dos requisitos

| RNF | Trata | Onde neste documento |
|---|---|---|
| RNF-01 | Anti-vazamento de campos proibidos | Seção 2 (marcadores), 3.2 a 3.4, 11.2 (S1) |
| RNF-05 | Injeção e abuso de tools | 11.1, 11.3 |
| RNF-06 | Integridade transacional e idempotência | Seção 6 |
| RNF-08 | Mem0 e Langfuse opcionais | Seção 5 |
| RNF-09 | Study API fora do ar | Seção 4 (cenário F) e 5 |
| RNF-10 | MCP sobe depois | Seção 5 |
| RNF-11 | Redis indisponível | Seção 1 (DS-03), 5 e 3.3 |
| RNF-12 | LLM com erro ou timeout | Seção 4 e 5 |
| RNF-13 | Latência da Study API | Seção 4 |
| RNF-14 | Orçamento de latência do chat | Seção 1 (DS-02) e 4; revisado na D-25 e na D-28 |
| RNF-18 | Trace por conversa | Seção 10 |
| RNF-19 | Health checks | Seção 5 e 10 |
| RNF-24 | Uso do LLM limitado | Seção 8 |
| RNF-26 | Disponibilidade e recuperação (MVP local) | Seção 5, 7 e 9 (sem alta disponibilidade, Won't) |
| RNF-20 | Subida com um comando | **Fora do escopo** (compose, #44) |
| RNF-07 | Exposição mínima | **Fora do escopo** (segurança, #9); só citado em 11.4 |

Cenários cobertos: QA-01 e QA-04 (seção 5), QA-07 (seção 5 e DS-03), QA-10 (seção 4), QA-11 (seção 6), QA-13 (seção 11).

## 13. O que NÃO será adotado

| Item | Por quê |
|---|---|
| Biblioteca de circuit breaker, service mesh, fila de mensagens | Escala de 1 a 3 alunos (DS-01); timeout e um contador simples bastam |
| Fallback automático para outro modelo ou provedor de LLM | Dobra o custo de teste e o teto de latência; a porta `LLMProvider` permite trocar por configuração |
| Retry do LLM e retry de escritas | Dobra o teto ou duplica `Attempt` (P-03) |
| Transação distribuída entre `redis` e `postgres` | Falhar fechado resolve (seção 6) |
| Métricas com Prometheus e dashboards | Logs, traces e `/health` respondem às perguntas da seção 10 |
| Alta disponibilidade | Won't no MVP (RNF-26) |
| Projetar a escala de 100x | Fora da decisão DS-01; só descrita (seção 9), ligada à F8-02 (#50) |
| Endpoint ou painel administrativo do banco | Sem autenticação (RC-07) e com exposição mínima (RNF-07); o relatório do banco é um comando no contêiner (RF-33) |
| Aprovação de rascunho de questão pelo LLM revisor | A aprovação é sempre de pessoa (RN-12, ADR-0015) |

## 14. Premissas, coerência com o estilo e dúvidas

**Premissas deste documento** (a validar pelo responsável; rótulo `PS-NN`, ao lado de `P-NN` de requisitos e `PD-NN` do domínio):

| ID | Premissa |
|---|---|
| PS-01 | Orçamento de 2 s por chamada ao LLM (de 4x a ~7x a medição informal) e 0,5 s de sobrecarga (a medição informal foi de 0,3 a 0,5 s, sem thinking, com ferramentas ilustrativas) |
| PS-02 | 20 turnos por sessão, ~1.500 tokens de entrada e ~200 de saída por chamada, 2 a 4 chamadas por turno |
| PS-03 | p95 < 1 s para criar e submeter simulado |
| PS-04 | Falha do `postgres` vira 503 genérico na `study-api` |
| PS-05 | Timeout curto na porta `ShortMemory`; a questão pendente fica no estado da sessão, por `thread_id`, no mesmo armazenamento da memória curta |
| PS-06 | Contador simples que pula Mem0 e Langfuse por um intervalo após N falhas |
| PS-07 | A corrida do Leitner e a submissão simultânea se resolvem com bloqueio de linha ou atualização condicional (mecanismo é do LLD da #20 e da #21) |
| PS-08 | O Ollama processa por padrão 1 requisição por vez por modelo nos backends fora do MLX (`OLLAMA_NUM_PARALLEL`; no MLX o padrão depende da memória), enfileira até `OLLAMA_MAX_QUEUE` (512) e responde 503 quando sobrecarregado; mantém o modelo carregado por 5 minutos por padrão (`keep_alive` negativo, como -1, mantém indefinidamente; pré-carga com requisição vazia); escuta por padrão em 127.0.0.1:11434. Fonte: [FAQ oficial do Ollama](https://docs.ollama.com/faq), conferida em 2026-11-21 e em 2026-11-25 (D-28); comportamento na máquina de quem responde pelo projeto não testado |
| PS-09 | Backup do MVP local por `pg_dump` periódico |
| PS-10 | Header `X-Request-ID` propagado entre serviços e logs em JSON |

**Coerência com o ADR-0008:** nada aqui o contradiz: a regra (guarda) é pequena e fica na `agent-api`, que o ADR-0008 (aceito em 2026-11-23) estrutura nas quatro pastas; a guarda mora em `domain` (regra pura) e `LLMProvider` é a **terceira porta** em `application`, ao lado de `ShortMemory` e `LongMemory`, adotadas por delegação ([D-27](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto); [seção 5.2 do estilo](estilo-arquitetural.md#52-agent-api)). A invariante A3 mora na camada `domain`/`application` da `study-api`, como o estilo manda.

**Dúvidas levantadas aqui** (em [duvidas-em-aberto.md](../dominio/duvidas-em-aberto.md)): D-25 (revisar RNF-14 e o provedor do LLM), D-26 (modelagem de "questão servida"), D-27 (escopo e lugar da guarda de escrita), D-28 (fila do LLM e a meta de p95), todas decididas por delegação em 2026-11-25. O Q-03 foi **decidido** (DS-03).

**Não verificado:** a medição do LLM é informal; o paralelismo e a retenção de modelo do Ollama (PS-08) foram conferidos na documentação oficial (FAQ), mas não testados na máquina do responsável; nenhum número de latência do documento foi medido com a stack real; preços de API não foram levantados.
