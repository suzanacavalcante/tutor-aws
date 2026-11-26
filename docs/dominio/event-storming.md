# Event Storming (simplificado)

Propósito: mapear o que **acontece** no domínio do Tutor AWS (eventos), o que faz acontecer (comandos, atores, políticas) e onde estão as dúvidas (hot spots), apontando cada evento para o **comando, endpoint ou tool MCP que o dispara**. Responde à issue #3 (F0.5-03). É a base dos [agregados e invariantes](agregados-e-invariantes.md), da modelagem de `User`, `Question`, `Attempt`, `ReviewState` e `MockExam` na issue F1-03 (#13) e, depois, dos [contextos delimitados](contextos-delimitados.md) (issue #4).

Os requisitos (RF-xx, RN-xx, RC-xx, RNF-xx) estão em [../requisitos.md](../requisitos.md); os termos, no [glossário](glossario.md); as histórias que originaram os eventos, em [storytelling.md](storytelling.md).

## 1. Método e limitações

O Event Storming completo é uma oficina presencial com especialistas. Aqui ele é **simplificado**: foi feito por derivação documental (especificação do produto, requisitos e issues), seguindo os passos ensinados na FIAP: eventos → linha do tempo → pontos de atenção → eventos pivotais → comandos e atores → políticas → modelos de leitura → sistemas externos → agregados → candidatos a contextos. Por organização do documento, os eventos pivotais (seção 10) e os agregados (seção 9) aparecem depois do catálogo.

Premissas deste documento (detalhadas em [PD-01 a PD-13](duvidas-em-aberto.md#2-premissas-assumidas-neste-diretório)):

- Os eventos são **conceituais**: no MVP não há barramento nem publicação de eventos; `RevisaoAgendada` e `SimuladoFinalizado` "são documentados" (issues #16 e #21), isto é, aparecem no fluxo e na regra, não necessariamente como classes (PD-02).
- Nomes de eventos e comandos em português são da **linguagem ubíqua**, não nomes de classes ou funções do código (PD-06).
- Rejeições (404, 409, 422) são respostas de erro, **não** eventos de domínio (PD-12).
- A coluna "Contexto" do catálogo de eventos foi confirmada na issue #4: o desenho oficial está em [contextos-delimitados.md](contextos-delimitados.md) (PD-07).

### Legenda (cores do Event Storming)

| Elemento | Cor (FIAP) | Convenção | Nesta documentação |
|---|---|---|---|
| Evento de domínio | Laranja | Verbo no passado | `AlunoCadastrado` |
| Comando | Azul | Imperativo | `CadastrarAluno` |
| Ator | Amarelo | Papel, não pessoa | Aluno, Tutor, Sistema |
| Política | Roxo claro | "Quando evento, então comando" | PO-xx |
| Modelo de leitura | Verde claro | Visão consultada antes de decidir | RM-xx |
| Sistema externo | Rosa | Fora do domínio | EX-xx |
| Hot spot (ponto de atenção) | Rosa em losango | Dúvida ou risco | HS-xx |

Nos diagramas Mermaid abaixo, as mesmas cores são aplicadas por classes de estilo; hot spots são losangos.

## 2. Atores

| Ator | Descrição | Comandos que executa |
|---|---|---|
| **Aluno** | Pessoa que estuda (sempre por meio do chat; o painel só exibe). | CM-02; CM-04 a CM-06, CM-09, CM-10 (estes cinco, via Tutor) |
| **Tutor** | Agente de IA (LLM) que traduz a conversa em chamadas de tool e explica o resultado. Não decide regra de negócio. | os mesmos comandos do Aluno, em nome dele (CM-04 a CM-06, CM-09, CM-10); não executa CM-03 nem CM-11, que são do Sistema (nós `recall` e `remember` do grafo) |
| **Sistema** | Automação sem ator humano: regras da Study API, carga do banco no startup, nós `recall` e `remember`. | CM-01, CM-03, CM-07, CM-08, CM-11 |

Nota: Aluno e Tutor aparecem juntos porque o aluno só interage pelo Tutor. O que é do Tutor e o que é da Study API está em [storytelling.md, seção 4](storytelling.md#4-o-papel-do-tutor-llm-vs-o-da-study-api).

## 3. Linha do tempo (caminho ideal)

### 3.1 Estudo de uma questão

```mermaid
flowchart LR
    classDef evento fill:#FFB74D,stroke:#E65100,color:#000
    classDef comando fill:#64B5F6,stroke:#0D47A1,color:#000
    classDef ator fill:#FFF176,stroke:#F9A825,color:#000
    classDef politica fill:#CE93D8,stroke:#6A1B9A,color:#000
    classDef leitura fill:#A5D6A7,stroke:#1B5E20,color:#000
    classDef hotspot fill:#F48FB1,stroke:#880E4F,color:#000

    AL1["Aluno"]:::ator --> CM4["CadastrarAluno"]:::comando
    CM4 --> EV4["AlunoCadastrado"]:::evento
    HS1{"HS-01: user_id antes do cadastro?"}:::hotspot -.-> CM4

    RM3["Fila de revisão"]:::leitura -.-> CM5
    PO6{{"PO-06: revisões vencidas primeiro, depois domínio mais fraco, nunca a recém-respondida"}}:::politica -.-> CM5
    AL2["Aluno"]:::ator --> CM5["SolicitarQuestoes"]:::comando
    EV4 --> CM5
    CM5 --> EV5["QuestaoApresentada"]:::evento
    HS3{"HS-03: apresentada e não respondida? decidido, pode voltar (D-03)"}:::hotspot -.-> EV5

    EV5 --> CM6["ResponderQuestao"]:::comando
    AL3["Aluno"]:::ator --> CM6
    CM6 --> EV6["QuestaoRespondida"]:::evento
    EV6 --> PO2{{"PO-02: corrigir com a regra determinística, nunca o LLM"}}:::politica
    PO2 --> CM7["CorrigirResposta"]:::comando
    CM7 --> EV7["RespostaCorrigida"]:::evento
    EV7 --> PO3{{"PO-03: acertou sobe uma caixa; errou volta para a caixa 1 (a primeira resposta parte da 1)"}}:::politica
    PO3 --> CM8["AgendarRevisao"]:::comando
    CM8 --> EV8["RevisaoAgendada"]:::evento
    EV7 --> PO4{{"PO-04: o progresso passa a refletir a resposta"}}:::politica
    PO4 --> EV11["ProgressoAtualizado"]:::evento
    HS4{"HS-04: caixa inicial decidida: caixa 1 (D-04)"}:::hotspot -.-> EV8
```

### 3.2 Simulado

```mermaid
flowchart LR
    classDef evento fill:#FFB74D,stroke:#E65100,color:#000
    classDef comando fill:#64B5F6,stroke:#0D47A1,color:#000
    classDef ator fill:#FFF176,stroke:#F9A825,color:#000
    classDef politica fill:#CE93D8,stroke:#6A1B9A,color:#000
    classDef hotspot fill:#F48FB1,stroke:#880E4F,color:#000

    AL1["Aluno"]:::ator --> CM9["IniciarSimulado"]:::comando
    CM9 --> EV9["SimuladoIniciado"]:::evento
    HS6{"HS-06: prazo, limites, envio automático e abandono decididos (D-07, D-49, D-50)"}:::hotspot -.-> EV9

    AL2["Aluno"]:::ator --> CM10["SubmeterSimulado"]:::comando
    EV9 --> CM10
    CM10 --> EV6["QuestaoRespondida (uma por questão)"]:::evento
    EV6 --> PO2{{"PO-02: corrigir cada resposta com a regra determinística"}}:::politica
    PO2 --> CM7["CorrigirResposta"]:::comando
    CM7 --> EV7["RespostaCorrigida (uma por questão)"]:::evento
    EV7 --> PO3{{"PO-03: Leitner por questão"}}:::politica
    PO3 --> CM8["AgendarRevisao"]:::comando
    CM8 --> EV8["RevisaoAgendada (uma por questão)"]:::evento
    EV7 --> EV10["SimuladoFinalizado"]:::evento
    HS8{"HS-08: resultado por domínio decidido: percentual e faixa (D-09)"}:::hotspot -.-> EV10
    EV10 --> PO8{{"PO-08: nota sempre com aviso de estimativa"}}:::politica
    EV10 --> PO4{{"PO-04: o progresso passa a refletir o simulado"}}:::politica
    PO4 --> EV11["ProgressoAtualizado"]:::evento
    EV10 -. "nova submissão" .-> PO9{{"PO-09: recusar com conflito 409"}}:::politica
```

### 3.3 Conversa e memória longa

```mermaid
flowchart LR
    classDef evento fill:#FFB74D,stroke:#E65100,color:#000
    classDef comando fill:#64B5F6,stroke:#0D47A1,color:#000
    classDef ator fill:#FFF176,stroke:#F9A825,color:#000
    classDef politica fill:#CE93D8,stroke:#6A1B9A,color:#000
    classDef externo fill:#F8BBD0,stroke:#AD1457,color:#000

    AL1["Aluno"]:::ator --> CM2["EnviarMensagem"]:::comando
    CM2 --> EV2["ConversaIniciada (quando não há thread_id)"]:::evento
    CM2 --> PO1{{"PO-01: a cada mensagem, recuperar fatos antes de o agente responder"}}:::politica
    PO1 --> CM3["RecuperarFatos"]:::comando
    CM3 --> EV3["FatosRecuperados"]:::evento
    EV3 --> LLM["Provedor do LLM (externo)"]:::externo
    CM2 -. "fim do turno" .-> PO5{{"PO-05: ao fim do turno, extrair fatos duráveis, nunca gabarito"}}:::politica
    PO5 --> CM11["MemorizarFatos"]:::comando
    CM11 --> EV12["FatoMemorizado"]:::evento
    CM2 -.-> LF["Langfuse (externo): trace da conversa"]:::externo
```

## 4. Catálogo de eventos

Todo evento aponta para o comando que o dispara e, quando existe, para o endpoint HTTP e a tool MCP correspondentes. "Contexto" é o contexto delimitado confirmado na issue #4 ([contextos-delimitados.md](contextos-delimitados.md)); cada evento pertence a exatamente um. "Estado persistido" diz se o evento deixa registro no banco (relevante para a modelagem de F1-03).

| ID | Evento (laranja) | Quando ocorre | Comando que o dispara | Endpoint / tool | Requisitos | Agregado | Contexto | Estado persistido |
|---|---|---|---|---|---|---|---|---|
| EV-01 | `BancoDeQuestoesCarregado` | O banco de questões do seed é carregado (ou recarregado) no startup da Study API, sem duplicar nem apagar tentativas. | CM-01 `CarregarBancoDeQuestoes` (Sistema, no startup) | Sem endpoint: carregador idempotente do startup (F1-08, #18) | RF-03, RNF-06 | Questão | Estudo | Sim (`Question`) |
| EV-02 | `ConversaIniciada` | Chega uma mensagem sem `thread_id` e o sistema gera um. | CM-02 `EnviarMensagem` | `POST /chat` (agent-api); frontend: botão "nova conversa" | RF-15, RF-17, RF-19 | Conversa | Conversa | Sim, na memória curta (Redis, com TTL) |
| EV-03 | `FatosRecuperados` | O nó `recall` busca fatos do aluno na Memória longa antes de o agente responder. | CM-03 `RecuperarFatos` (Sistema, por PO-01) | Sem endpoint: nó `recall` do grafo (F3-05, #33) | RF-15, RF-18 | Memória longa do aluno | Conversa | Não (leitura) |
| EV-04 | `AlunoCadastrado` | Um aluno é criado com nome (até 50 caracteres), nível e (opcionalmente) data da prova, que não está no passado. | CM-04 `CadastrarAluno` (Aluno, via Tutor) | `POST /users`; tool `create_user` | RF-01 | Aluno | Estudo | Sim (`User`) |
| EV-05 | `QuestaoApresentada` | A Study API entrega ao Tutor uma **questão pública** (sem gabarito) escolhida para o aluno. | CM-05 `SolicitarQuestoes` (Aluno, via Tutor) | `POST /users/{id}/questions/next`; tool `next_questions` | RF-04, RF-05, RN-07, RN-09 | Questão (projeção pública) | Estudo | No estudo avulso, sim: registro de questão servida (PD-03 ajustada, D-26); no simulado, não |
| EV-06 | `QuestaoRespondida` | O aluno responde uma questão (resposta avulsa) ou as respostas de um simulado são submetidas. | CM-06 `ResponderQuestao` (avulsa) ou CM-10 `SubmeterSimulado` (uma por questão) | `POST /users/{id}/answers`; tool `submit_answer`; ou `POST /users/{user_id}/mock-exams/{id}/submit`; tool `submit_mock_exam` | RF-06, RF-07, RF-10 | Tentativa | Estudo | Sim (`Attempt`, junto com EV-07: PD-09) |
| EV-07 | `RespostaCorrigida` | A resposta é corrigida de forma determinística; o resultado (`correct`) fica gravado. | CM-07 `CorrigirResposta` (Sistema, por PO-02) | Mesma chamada de EV-06 (sem endpoint próprio): função `grade` | RF-06, RF-07, RN-04, RC-04 | Tentativa | Estudo | Sim (`Attempt.correct`) |
| EV-08 | `RevisaoAgendada` | A caixa de Leitner da questão é atualizada e a próxima revisão fica marcada (`due_at`). | CM-08 `AgendarRevisao` (Sistema, por PO-03) | Mesma chamada de EV-06: funções `update_leitner` e `next_due` (F1-06, #16) | RF-08, RN-02 | Estado de revisão | Estudo | Sim (`ReviewState`) |
| EV-09 | `SimuladoIniciado` | Um simulado é criado, com as questões distribuídas pelos pesos dos domínios, e entregue sem gabarito. | CM-09 `IniciarSimulado` (Aluno, via Tutor) | `POST /users/{id}/mock-exams`; tool `start_mock_exam` | RF-09, RN-05 | Simulado | Estudo | Sim (`MockExam`) |
| EV-10 | `SimuladoFinalizado` | As respostas do simulado (enviadas pelo aluno ou, no completo, automaticamente ao fim do prazo) são corrigidas, o resultado (percentual de acerto, resultado por domínio com faixa e, no simulado completo, a nota estimada, só sobre as 50 pontuadas: D-09, RN-10) é calculado e o simulado é marcado como finalizado. | CM-10 `SubmeterSimulado` (Aluno, via Tutor) | `POST /users/{user_id}/mock-exams/{id}/submit`; tool `submit_mock_exam` | RF-10, RN-03, RN-06, RC-03 | Simulado | Estudo | Sim (`MockExam.finished_at` e notas) |
| EV-11 | `ProgressoAtualizado` | O progresso do aluno (acerto por domínio e tópico, pontos fracos, prontidão, revisões vencidas) passa a refletir uma nova correção. | Sem comando próprio: PO-04 reage a EV-07 e EV-10, que vêm de CM-06 e CM-10 | Escrita: `POST /users/{id}/answers` e `POST /users/{user_id}/mock-exams/{id}/submit`. Leitura: `GET /users/{id}/progress`; tool `get_progress`; `GET /progress/{user_id}` (agent-api, painel) | RF-11, RF-12, RF-20 | (Progresso é modelo de leitura, não agregado) | Estudo | **Não**: derivado por consulta (PD-04) |
| EV-12 | `FatoMemorizado` | Um fato durável do aluno ("confundo S3 com EBS", "minha prova é dia 20") é gravado na Memória longa. | CM-11 `MemorizarFatos` (Sistema, por PO-05) | Sem endpoint: nó `remember` do grafo (F3-05, #33), ao fim de cada turno do `POST /chat` | RF-18, RNF-08 | Memória longa do aluno | Conversa | Sim (Mem0 + pgvector), melhor esforço |
| EV-13 | `PerfilAlterado` | O nome, o nível ou a data da prova do aluno é alterado depois do cadastro; a data alterada passa pela mesma validação do cadastro (D-02, D-47). | CM-12 `AlterarPerfil` (Aluno, via Tutor) | `PATCH /users/{id}`; tool `update_user` | RF-01 | Aluno | Estudo | Sim (`User`) |

13 eventos. Os oito pedidos na issue #3 (`AlunoCadastrado`, `QuestaoApresentada`, `QuestaoRespondida`, `RespostaCorrigida`, `RevisaoAgendada`, `SimuladoIniciado`, `SimuladoFinalizado`, `ProgressoAtualizado`) são EV-04 a EV-11; os quatro acrescentados (`BancoDeQuestoesCarregado`, `ConversaIniciada`, `FatosRecuperados`, `FatoMemorizado`) vêm dos requisitos de banco curado (RF-03), memória curta (RF-17) e memória longa (RF-18); o `PerfilAlterado` (EV-13) vem da decisão da D-02 (2026-11-23).

**O que não é evento (e por quê), e um evento mantido com ressalva:**

- **Revisão vencida**: é um estado derivado do tempo (`due_at <= agora`), não algo que "acontece" no sistema; não há agendador nem notificação no MVP. Aparece como modelo de leitura (RM-03) e como entrada da política de seleção (PO-06). Ver PD-04.
- **Prontidão alterada** e **ponto fraco identificado**: derivados do progresso, calculados na consulta; não há comando nem registro. Se algum dia precisarem notificar o aluno, viram eventos (pergunta em aberto, não registrada como necessidade nos requisitos).
- **`FatosRecuperados` (EV-03)** é um evento de leitura: nada muda no domínio ao recuperar fatos. Foi mantido para registrar onde a Memória longa entra no turno (PO-01); a issue #4 o manteve no contexto Conversa (reclassificá-lo como modelo de leitura não mudaria o contexto), e o LLD pode reclassificá-lo.
- **Data da prova alterada**: não é evento à parte; a alteração da data (permitida desde a D-47, 2026-11-25) é o mesmo evento `PerfilAlterado` (EV-13) da alteração de nome e nível. Ver HS-02, D-02.

## 5. Comandos

Imperativo, com o ator que o executa. "Pré-condições e erros" resume o que o requisito já fixa.

| ID | Comando (azul) | Ator | Endpoint / tool (ou mecanismo) | Eventos gerados | Pré-condições e erros | Requisitos |
|---|---|---|---|---|---|---|
| CM-01 | `CarregarBancoDeQuestoes` | Sistema | Carregador de `seed/questions.json` no startup | EV-01 | Idempotente: rodar 2 vezes não altera a contagem; não apaga tentativas | RF-03, RNF-06 |
| CM-02 | `EnviarMensagem` | Aluno | `POST /chat` `{user_id, message, thread_id?}` (agent-api) | EV-02 (se sem `thread_id`); aciona PO-01 e PO-05 | Mensagem não vazia e com tamanho máximo; 422 se inválida; 503 se as tools ainda não carregaram | RF-15, RNF-10 |
| CM-03 | `RecuperarFatos` | Sistema (nó `recall`) | Interno ao grafo | EV-03 | Falha do Mem0 não derruba o chat | RF-18, RNF-08 |
| CM-04 | `CadastrarAluno` | Aluno, via Tutor | `POST /users`; tool `create_user` | EV-04 | `level` ∈ {`iniciante`, `intermediario`}; data válida; 422 caso contrário | RF-01, RF-13 |
| CM-05 | `SolicitarQuestoes` | Aluno, via Tutor | `POST /users/{id}/questions/next` `{n, domain?, topic?}`; tool `next_questions` | EV-05 (uma por questão entregue) | 404 aluno inexistente; 422 filtro inválido; lista vazia se não houver questão; **nunca** devolve `correct_keys`, `explanation`, `why_wrong` | RF-04, RF-05, RN-07, RN-09 |
| CM-06 | `ResponderQuestao` | Aluno, via Tutor | `POST /users/{id}/answers` `{question_id, selected}`; tool `submit_answer` | EV-06, EV-07, EV-08 (via PO-02 e PO-03) | 404 aluno ou questão; 422 seleção fora das opções; 409 se a questão for de um simulado em andamento (D-08) ou de simulado já respondida | RF-06, RF-07, RN-06 |
| CM-07 | `CorrigirResposta` | Sistema (PO-02) | Função pura `grade`; sem endpoint próprio | EV-07 | Seleção única igual à chave; múltipla = conjunto exato, sem parcial | RF-06, RN-04, RC-04 |
| CM-08 | `AgendarRevisao` | Sistema (PO-03) | Funções `update_leitner` e `next_due`; sem endpoint próprio | EV-08 | Caixa fora de 1..5 é erro claro | RF-08, RN-02 |
| CM-09 | `IniciarSimulado` | Aluno, via Tutor | `POST /users/{id}/mock-exams`; tool `start_mock_exam` | EV-09 | 404 aluno; completo com menos de 65 questões no banco ou sem questões ativas suficientes num domínio: 409 com motivo (Q-04, D-58, RF-31; questões em simulados de domínio em andamento não bloqueiam o completo, INV-59); no completo, grava as 15 não pontuadas na criação (RN-10); sem campos proibidos nem marcador de não pontuada; recusa o segundo simulado completo em andamento (D-07) | RF-09, RF-31, RN-05, RN-10 |
| CM-10 | `SubmeterSimulado` | Aluno, via Tutor (ou a `agent-api`, ao fim do prazo do simulado completo: D-49, ADR-0014) | `POST /users/{user_id}/mock-exams/{id}/submit` `{answers}`; tool `submit_mock_exam` | EV-06, EV-07, EV-08 (por questão) e EV-10 | 404 simulado ou simulado que não é do aluno (D-10); 409 se já finalizado; 422 resposta a questão que não é do simulado; questões em branco contam como erradas (D-03); no completo, percentual, nota estimada e resultado por domínio só sobre as 50 pontuadas, e o resultado revela as 15 não pontuadas (RN-10, INV-70); tudo ou nada | RF-10, RN-06, RN-10, RNF-06, RF-29 |
| CM-11 | `MemorizarFatos` | Sistema (nó `remember`) | Interno ao grafo (Mem0) | EV-12 | Melhor esforço; nunca grava gabarito nem conteúdo de questão como fato | RF-18, RNF-08 |
| CM-12 | `AlterarPerfil` | Aluno, via Tutor | `PATCH /users/{id}`; tool `update_user` | EV-13 | 404 aluno inexistente; 422 nome vazio ou com mais de 50 caracteres, nível inválido, ou data da prova inválida ou passada (D-47) | RF-01, RF-13 |

12 comandos. A ordem dos comandos CM-06 e CM-10: no simulado, os eventos EV-06 a EV-08 acontecem todos **no momento da submissão**, não à medida que o aluno responde no chat (PD-13).

## 6. Políticas

Regra "quando evento, então comando" (roxo). Onde a regra não é disparada por evento, a coluna "Disparo" diz o gatilho; é uma simplificação do método (PD-06).

| ID | Política | Disparo | Resulta em | Requisitos |
|---|---|---|---|---|
| PO-01 | A cada mensagem do aluno, recuperar fatos da Memória longa antes de o agente responder. | CM-02 | CM-03 | RF-15, RF-18 |
| PO-02 | Toda resposta é corrigida pela regra determinística, nunca pelo LLM. | EV-06 | CM-07 | RC-04, RF-06 |
| PO-03 | **Quando acertou: sobe uma caixa (até o teto). Quando errou: volta para a caixa 1.** A primeira resposta a uma questão parte da caixa 1 (`CAIXA_INICIAL`, D-04). Em ambos os casos, calcula a próxima revisão (`agora + intervalo da caixa`). | EV-07 | CM-08 | RN-02, RF-08 |
| PO-04 | O progresso e a prontidão passam a refletir a correção; o painel refaz a consulta após cada resposta do agente. | EV-07, EV-10 | EV-11 | RF-11, RF-12, RF-20 |
| PO-05 | Ao fim de cada turno, extrair fatos duráveis do aluno (nunca gabarito nem conteúdo de questão). | CM-02 (fim do turno) | CM-11 | RF-18 |
| PO-06 | Ao escolher questões: revisões vencidas primeiro, depois o domínio de menor percentual de acerto; nunca a recém-respondida nem questão de simulado em andamento (D-08); respeitar filtros. | CM-05 | EV-05 | RN-07, RF-05 |
| PO-07 | Antes da resposta, nenhum campo proibido (`correct_keys`, `explanation`, `why_wrong`) sai da Study API; depois da resposta, saem juntos. | CM-05, CM-09 (antes); CM-06 (depois); no CM-10, o resultado traz o feedback por questão logo depois da submissão (D-13) | (restrição sobre EV-05, EV-09) | RN-09, RNF-01 |
| PO-08 | Toda nota de simulado é acompanhada do aviso de que é estimativa. | EV-10 | (conteúdo do resultado) | RC-03, RN-03 |
| PO-09 | Enquanto um simulado está em andamento, suas questões só são respondidas pelo fluxo do simulado; responder pelo endpoint avulso ou submeter simulado finalizado é recusado com conflito (409) e nada é gravado. | CM-06, CM-10 | (recusa, sem evento: PD-12) | RN-06, RF-10, RNF-06 |
| PO-10 | Se a Study API estiver indisponível, o Tutor informa a indisponibilidade em pt-BR e não inventa questão. | falha da tool | (mensagem ao aluno) | RNF-09, QA-01 |

## 7. Modelos de leitura

O que o ator consulta antes de decidir ou de comandar (verde).

| ID | Modelo de leitura | Consultado por | Precede o comando | Endpoint / tool | Requisitos |
|---|---|---|---|---|---|
| RM-01 | Perfil do aluno | Tutor (antes de personalizar) | (nenhum: apoia a personalização do Tutor) | `GET /users/{id}`; tool `get_user_profile` | RF-02 |
| RM-02 | Catálogo de domínios do exame e tópicos | Tutor (para filtrar CM-05) | CM-05 | `GET /topics`; tool `list_topics` | RF-02 |
| RM-03 | Fila de revisão (revisões vencidas, sem gabarito) | Tutor; o painel mostra a contagem e uma prévia de até 5 itens no progresso ([D-19](duvidas-em-aberto.md#1-perguntas-em-aberto), decidida) | CM-05 (entrada de PO-06) | `GET /users/{id}/review-queue`; tool `get_review_queue` | RF-08 |
| RM-04 | Questão pública e simulado público (o que o aluno lê antes de responder) | Aluno | CM-06, CM-10 | saída de CM-05 e CM-09 | RF-04, RF-09 |
| RM-05 | Progresso (acerto por domínio e tópico, pontos fracos, prontidão, dias até a prova, revisões vencidas com prévia, taxa de aprovação e, por premissa, `mock_history`) | Tutor, Painel | (nenhum: leitura para o aluno decidir o que estudar) | `GET /users/{id}/progress`; tool `get_progress`; `GET /progress/{user_id}` (agent-api) | RF-11, RF-12, RF-20 |
| RM-06 | Histórico da conversa (memória curta) | Eval e diagnóstico, sem rota de proxy no navegador (D-22) | CM-02 | `GET /history/{thread_id}` (agent-api) | RF-17 |
| RM-07 | Histórico de simulados (PD-22, confirmada): simulados finalizados do aluno, com resultado | Aluno, Tutor, Painel | (nenhum: leitura da evolução) | `GET /users/{user_id}/mock-exams/{id}` (PD-23, confirmada) e `mock_history` no progresso | RF-30 |

## 8. Sistemas externos

Fora do domínio, mas com quem o domínio troca informação (rosa).

| ID | Sistema | Interação | Observação |
|---|---|---|---|
| EX-01 | Provedor do LLM (Ollama local; Bedrock proposto: D-25) | O Tutor envia o contexto da conversa e recebe a resposta; o Mem0 também o usa para extrair fatos (PO-05). | O texto das conversas sai para o provedor; o README informa isso (RNF-30 em [../requisitos.md](../requisitos.md#310-privacidade)). |
| EX-02 | Langfuse (v2, self-hosted) | Recebe o trace de cada conversa (`session_id = thread_id`, `user_id`). | Só com chaves configuradas; falha não derruba o chat (RNF-08, RNF-18). |
| EX-03 | Guia oficial do exame e documentação da AWS | Fonte dos valores do exame (`exam_spec`) e dos `source_ref` das questões. | Consulta humana na F1-01 (#11) e na curadoria do seed (F1-08, #18); não há integração em tempo de execução. |

## 9. Agregados (resumo)

Agrupando comandos e eventos pelo objeto principal de cada passo. O detalhe (atributos, invariantes, testes) está em [agregados-e-invariantes.md](agregados-e-invariantes.md).

| Agregado candidato | Comandos | Eventos |
|---|---|---|
| Aluno (`User`) | CM-04, CM-12 | EV-04, EV-13 |
| Questão (`Question`) | CM-01, CM-05 | EV-01, EV-05 |
| Tentativa (`Attempt`) | CM-06, CM-07, CM-10 | EV-06, EV-07 |
| Estado de revisão (`ReviewState`) | CM-08 | EV-08 |
| Simulado (`MockExam`) | CM-09, CM-10 | EV-09, EV-10 |
| Conversa (`ShortMemory`) | CM-02 | EV-02 |
| Memória longa do aluno (`LongMemory`) | CM-03, CM-11 | EV-03, EV-12 |
| (modelo de leitura) Progresso | (nenhum) | EV-11 |

## 10. Eventos pivotais (indícios de fronteira)

Eventos que mudam a fase do fluxo e costumam indicar contextos delimitados. Foram os **indícios** usados na issue #4 para confirmar os contextos ([contextos-delimitados.md, seção 2](contextos-delimitados.md#2-como-os-contextos-foram-confirmados)).

| Evento | Por que é pivotal |
|---|---|
| `AlunoCadastrado` (EV-04) | Separa quem ainda não existe para o sistema de quem já tem histórico de estudo. |
| `QuestaoApresentada` (EV-05) e `RespostaCorrigida` (EV-07) | São os dois pontos em que dados cruzam do Estudo para a Conversa; a regra "gabarito só depois da resposta" (RN-09) passa exatamente **entre** eles. |
| `SimuladoFinalizado` (EV-10) | Separa o modo de simulado (medição de prontidão) do modo de prática; a nota e a finalização são irreversíveis. |
| `FatoMemorizado` (EV-12) | Marca a fronteira entre a memória longa (fatos da conversa) e os dados de estudo (fonte única da verdade na Study API). |

## 11. Hot spots (pontos de atenção)

Rosa em losango. Os pontos já decididos por quem responde pelo projeto em 2026-11-23 vêm marcados como "decidido"; a decisão e o que ficou em aberto estão em [duvidas-em-aberto.md](duvidas-em-aberto.md). Este documento não decidiu nenhum.

| ID | Onde | Dúvida ou risco | Detalhe |
|---|---|---|---|
| HS-01 | EV-04 | **Decidido (D-01):** o `POST /chat` aceita `user_id` ausente (modo cadastro) e o código devolve o id lido do resultado da tool. Id perdido não se recupera no MVP; o painel e o chat mostram o código (D-55, por delegação em 2026-11-25). | [D-01](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-55](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-02 | EV-04 | **Decidido (D-02, D-47):** nome, nível e data da prova são alteráveis (EV-13); data passada é recusada, no cadastro e na alteração; a alteração da data foi decidida por quem responde pelo projeto em 2026-11-25 (D-47). | [D-02](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-47](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-03 | EV-05 | **Decidido (D-03):** no estudo avulso, a questão entregue e não respondida pode voltar; no simulado, o aluno pode voltar a uma questão, e o rascunho fica no Redis, gravado e enviado pela `agent-api` (D-48, ADR-0014). | [D-03](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-48](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-04 | EV-08 | **Decidido (D-04):** a primeira resposta parte da caixa 1 e a regra normal se aplica. | [D-04](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-05 | EV-11 | **Decidido (D-05, D-06, D-52):** o percentual de acerto de um simulado é por simulado; por tópico e por domínio, o ponto fraco usa todas as tentativas (D-06); a taxa de aprovação nos simulados (aprovados sobre finalizados) está decidida; o "acerto geral" (D-52 item 1) e o "aprovado" só no completo (D-51) foram decididos por delegação em 2026-11-25; as 15 não pontuadas entram no percentual por tópico e ficam fora do percentual por domínio, do acerto geral, da taxa de aprovação nos simulados, da prontidão e da nota (D-52 item 2, decidido por quem responde pelo projeto em 2026-11-25). | [D-05](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-51](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-52](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-06 | EV-09 | **Decidido (D-07; o resto por delegação em 2026-11-25, D-48 a D-51):** só o simulado completo tem prazo de 90 minutos; vários de domínio e um completo em andamento; a `agent-api` envia o rascunho vencido; sem envio até o prazo mais 2 minutos, o simulado vira abandonado. | [D-07](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-49](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-07 | EV-06 | **Decidido (D-08):** 409 enquanto o simulado está em andamento; terminado, a questão volta ao estudo avulso. | [D-08](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-08 | EV-10 | **Decidido (D-09):** percentual de acerto por domínio mais faixa; sem nota de 100 a 1000 por domínio. | [D-09](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-09 | CM-10 | **Decidido (D-10):** o `submit` leva `user_id` na rota e a Study API responde 404 se o simulado não for do aluno; quem digita o id de outro aluno segue possível (RC-07). | [D-10](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-10 | EV-10 | **Decidido em parte (D-13):** o aluno precisa ver seu histórico de evolução; o resultado traz o feedback por questão e as 15 não pontuadas; o `submit` repetido continua 409. O conteúdo do histórico (PD-22) e o que ele mostra (D-56) foram decididos por delegação em 2026-11-25. | [D-13](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-56](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-11 | EV-12 | **Decidido (D-15):** o Estudo prevalece sobre a memória longa; o Tutor consulta `get_user_profile` e informa a data cadastrada (FN-10). | [D-15](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-12 | todos | **Decidido (D-16): manter como está**; os eventos são só documentados, sem infraestrutura de eventos (PD-02). | [D-16](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-13 | CM-06 | O Tutor mapeia a resposta livre do aluno ("a segunda") para chaves; a API não confere. | RNF-02 e [seção 9.3 de requisitos](../requisitos.md#93-encaminhamentos-para-outras-issues) (issues #36 e #37) |
| HS-14 | CM-10 | **Decidido (D-03; o resto por delegação em 2026-11-25):** questões em branco contam como erradas; o completo só existe com pelo menos 65 questões no banco, e abaixo disso a criação retorna 409. | [Q-04](../requisitos.md#92-perguntas-em-aberto) |
| HS-15 | CM-11 | O nó `remember` bloqueia a resposta (e soma ao orçamento de latência)? | RNF-09, RNF-14 e [seção 9.3 de requisitos](../requisitos.md#93-encaminhamentos-para-outras-issues) (issues #33 e #34) |
| HS-16 | EV-09, EV-10 | **Decidido por delegação (D-48, D-49, ADR-0014):** a `agent-api` grava o rascunho e o envia, inclusive ao fim do prazo; com o Redis ou o serviço fora, o rascunho se perde e o completo vira abandonado. | [D-48](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-49](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| HS-17 | EV-09 | **Decidido por delegação (D-50, D-51):** abandonado é estado do sistema, o aluno não cancela; o simulado de domínio tem 10 questões de um domínio, sem prazo, sem nota estimada e sem "aprovado". | [D-50](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-51](duvidas-em-aberto.md#1-perguntas-em-aberto) |

## 12. Cobertura dos requisitos

Os requisitos funcionais ligados a eventos e comandos:

| Requisito | Evento(s) / comando(s) |
|---|---|
| RF-01 | EV-04, EV-13, CM-04, CM-12 |
| RF-02 | RM-01, RM-02 |
| RF-03 | EV-01, CM-01 |
| RF-04, RF-05 | EV-05, CM-05, PO-06 |
| RF-06, RF-07 | EV-06, EV-07, CM-06, CM-07, PO-02 |
| RF-08 | EV-08, CM-08, PO-03, RM-03 |
| RF-09 | EV-09, CM-09 |
| RF-10 | EV-10, CM-10, PO-08, PO-09 |
| RF-11, RF-12 | EV-11, PO-04, RM-05 |
| RF-13 | rejeições de CM-04 a CM-10 (PD-12) |
| RF-14 | as tools de CM-04 a CM-10 e de RM-01 a RM-05 |
| RF-15 | EV-02, CM-02 |
| RF-16 | PO-07, PO-10 (comportamento do Tutor, verificado pelo eval) |
| RF-17 | EV-02, RM-06 |
| RF-18 | EV-03, EV-12, CM-03, CM-11, PO-01, PO-05 |
| RF-19 a RF-21 | Fora do modelo de domínio: interface (RF-19, RF-20 consome EV-11) e avaliação automática (RF-21) |
| RF-22 a RF-27 | Extensões (Could), sem eventos nesta versão |
| RF-28, RF-29 | Sem evento nesta versão (tempo por questão: D-53; prazo e envio automático: D-49) |
| RF-30 | RM-07 (modelo de leitura, PD-22, confirmada); nenhum evento |
