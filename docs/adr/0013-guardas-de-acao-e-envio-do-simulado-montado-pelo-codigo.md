# ADR-0013: Guardas de ação A1 a A3 adotadas, S2 só em modo de registro, envio do simulado montado pelo código

- **Status:** aceito por delegação em 2026-11-25 e aprovado por quem responde pelo projeto em 2026-11-25
- **Data:** 2026-11-25
- **Decisores:** Tech Lead, por delegação de quem responde pelo projeto (2026-11-25) e aprovado por quem responde pelo projeto em 2026-11-25; fecha a [D-27](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) e a [D-40](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)

## Contexto

O [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md) (aceito) tirou do LLM a correção, a seleção, a nota estimada e o gabarito, mas deixou **fora** do aceite as guardas de ação, que a [RFC-0001](../rfc/0001-llm-como-componente-nao-confiavel.md) propôs para aceite individual. O problema que elas tratam: o LLM pode **registrar uma resposta que o aluno não deu**. No teste informal de 2026-11-21 (não versionado), o `qwen3:8b` chamou `submit_answer` sem resposta do aluno em 10 de 10 chamadas do cenário de pressão; o teste serve para achar falhas, não para estimar taxa. A D-40 perguntava onde registrar o aceite (o ADR-0001 aceito não se edita); a D-27 perguntava o alcance da guarda de escrita da `agent-api` (quais tools, onde sobrescrever o `user_id`, `n` > 1, Redis fora, estrutura). A guarda A3 dependia de a Study API saber que a questão foi servida, decidido na [D-26](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto). Requisitos: RNF-02, RNF-05, RNF-06, RC-04; ameaças AM-04 a AM-07, AM-10 e AM-31 do [threat model](../seguranca/threat-model.md#4-tabela-de-ameaças).

## Decisão

Adotamos as guardas do [system design, seção 11](../arquitetura/system-design.md#11-guardrails), nestes termos:

| Item | Decisão |
|---|---|
| A1, exposição por estado | `submit_answer` só é exposta com questão pendente; `submit_mock_exam`, só com simulado em andamento; `create_user`, só sem `user_id` (D-01). `update_user` e `start_mock_exam` ficam sempre expostas com `user_id`: a Study API garante um simulado completo por vez (INV-54) e alterar nome, nível e data da prova é reversível (D-47). |
| A2, nó de guarda | Vale para `submit_answer`: a alternativa aparece na última mensagem do aluno, com parser conservador (só formas explícitas) e confirmação do aluno na ambiguidade; `question_id` do estado; `user_id` do sistema; chamada não repetida. Reprovou: descarta a chamada e emite o evento `guard_blocked`. |
| A3, invariante na Study API | Resposta avulsa só é aceita com registro de questão servida e ainda aberto (D-26, INV-63); repetida ou sem registro: 409. |
| `submit_mock_exam` | Não leva respostas do LLM: o código monta o envio a partir do rascunho do simulado e do `mock_exam_id` do estado e ignora os argumentos de respostas que o LLM emitir (rascunho e envio: [ADR-0014](0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)). |
| Sobrescrita do `user_id` | Um único ponto: o nó de guarda da `agent-api`. O `mcp-server` só valida presença e formato (RNF-05). |
| Questão pendente | Uma por vez no chat: o Tutor pede `next_questions` com `n` = 1; `n` maior continua válido na API. |
| Redis fora | `next_questions` e `submit_answer` saem da lista (A1 por estado) e o Tutor avisa que responder questões está indisponível (DS-03). |
| Estrutura | A porta `LLMProvider` e o módulo da guarda são adotados na `agent-api` ([estilo arquitetural, seção 5.2](../arquitetura/estilo-arquitetural.md#52-agent-api)). |
| S2 | Só em modo de registro: evento no trace, sem bloquear, como a RFC-0001 recomendou. |
| Botões de alternativa | Não adotados ([system design, seção 11.4](../arquitetura/system-design.md#114-opção-futura)). |

Por quê: a garantia em código é testável sem LLM e aplica a autorização a jusante, como o OWASP recomenda para LLM06 (citado na RFC-0001); a A3 vale para qualquer chamador; montar o envio do simulado no código é mais forte que validar respostas propostas pelo LLM.

## Alternativas consideradas

### Alternativa A: só prompt e eval (nenhuma guarda)

- **Prós:** nenhum código novo; sem guarda no ciclo do `agent` do [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md).
- **Contras:** o registro do aluno depende do comportamento do modelo, frágil sob pressão no teste informal (risco alto em AM-05).

### Alternativa B: A2 também para `submit_mock_exam`

- **Prós:** um só mecanismo para as duas escritas.
- **Contras:** valida respostas que o LLM propõe; montar o envio a partir do rascunho tira o LLM do conteúdo da escrita.

### Alternativa C: sobrescrita do `user_id` no `mcp-server`

- **Prós:** vale também para chamadas que não passam pela `agent-api`.
- **Contras:** o `mcp-server` não conhece a sessão; com a guarda também sobrescrevendo, seriam dois pontos a manter coerentes.

### Alternativa D: botões de alternativa no frontend

- **Prós:** única opção que tira o LLM do caminho de escrita.
- **Contras:** rota nova e requisito novo (RNF-07, FN-06); foge do chat conversacional. Reavaliar se o eval mostrar escrita indevida passando pela A2.

### Alternativa E: S2 bloqueando o texto

- **Prós:** pega parte do que o modelo "sabe" por conta própria.
- **Contras:** heurística em pt-BR, falsos positivos e negativos, falsa sensação de garantia; a RFC-0001 recomendou medir antes.

## Consequências

### Positivas

- O LLM não registra resposta sem questão pendente nem com alternativa ausente da mensagem do aluno; a A3 recusa resposta avulsa fora de contexto vinda de qualquer chamador, inclusive de chamada direta ao `mcp-server` (AM-04).
- `guard_blocked` passa a existir como sinal de ataque ou de regressão de modelo.
- O residual de AM-05 a AM-07 e AM-10 passa a ser o valor "com guardas" do threat model.

### Negativas

- O nó de guarda fica dentro do ciclo do `agent` (subgrafo entre a decisão do modelo e a execução da tool), como o ADR-0006, linha 16, prevê; os três nós de nível superior não mudam (RF-15). O `agent` deixa de ser um agente pronto e vira subgrafo próprio, com mais código a manter e testar (o ADR-0006, aceito e não editado, ainda chama o nó de proposta: [docs/README.md](../README.md#defasagens-conhecidas-de-documentos-aceitos)).
- A Study API ganha um registro de questão servida (D-26) e um invariante novo; muda o schema (#13, #20).
- Parser e testes a manter; com Redis fora, o aluno não pratica (falha fechada).

### Riscos

- **A2 é garantia parcial:** um mapeamento errado de resposta livre válida passa se o parser aceitar; mitigação: só formas explícitas, confirmação na ambiguidade e cenário no eval (#36, #37).
- **A3 não conhece a mensagem do aluno:** com questão servida e aberta, uma chamada direta com outro `selected` grava; sem autenticação, o `user_id` não prova quem é o aluno (RA-01).
- **O modelo pode dizer o gabarito em texto:** S2 só registra; risco aceito (RA-02).
- Nada foi implementado nem testado; a eficácia depende do eval de pressão com o modelo escolhido ([D-41](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)).

## Links

- **Requisitos:** [RNF-02, RNF-05, RNF-06, RF-07, RF-15, RC-04](../requisitos.md); [INV-46 e INV-63](../dominio/agregados-e-invariantes.md)
- **RFC:** [RFC-0001](../rfc/0001-llm-como-componente-nao-confiavel.md) (aceita por delegação e aprovada por quem responde pelo projeto em 2026-11-25)
- **LLD / componentes afetados:** `agent-api` (montagem das tools por estado, nó de guarda, porta `LLMProvider`), `study-api` (registro de questão servida); issues #13, #20, #29, #31, #33 e #36
- **ADRs relacionados:** complementa o [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md) sem editá-lo; o nó de guarda fica dentro do ciclo do `agent` do [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md), sem mudar os três nós de nível superior; [ADR-0003](0003-redis-para-memoria-curta.md) (estado da questão pendente); [ADR-0014](0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)
