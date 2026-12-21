# ADR-0018: O cronograma de estudo é calculado pela study-api e viaja dentro do payload de progresso

- **Status:** proposto (implementado na issue #133; pendente de aprovação por quem responde pelo projeto)
- **Data:** 2026-12-21
- **Decisores:** a necessidade (cronograma calculado pelo progresso, sem LLM) foi decidida por quem responde pelo projeto em 2026-12-19; a escolha de onde calcular e como entregar é do dev-engineer, para revisão do Tech Lead

## Contexto

A responsável quer um cronograma do que estudar para a prova, mostrando o que já foi visto, o que revisar e o que falta (RF-37). Decidiu que ele é **calculado a partir do progresso, sem LLM**: previsível, testável e sem invenção. Falta decidir **onde** o cálculo vive e **como** o frontend o obtém. Restrições: a `study-api` é a fonte única da verdade ([ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md)); a `agent-api` só alcança o Estudo pelo `mcp-server` (FN-06, [ADR-0012](0012-get-progress-da-agent-api-pela-tool-get-progress.md)); o navegador só fala com o frontend (RNF-07). O payload de progresso (`GET /users/{id}/progress`) já traz tudo o que a regra precisa: `days_to_exam`, os 19 tópicos (inclusive os com 0 respostas), pontos fracos e a prévia da fila de revisão.

## Decisão

1. **Onde calcular:** uma **função pura** na `study-api`, `app/domain/study_plan.py` (`build_study_plan`), sem I/O, sem relógio e sem LLM. Os dias até a prova chegam prontos (o caso de uso os calcula com o `Clock` injetado). A mesma entrada gera sempre o mesmo plano.
2. **Como entregar:** o plano é um campo novo, `study_plan`, do **mesmo** `ProgressOut`. Ele atravessa o caminho que o progresso já tem (`study-api`, tool MCP `get_progress`, `GET /progress/{user_id}` da `agent-api`, `GET /api/progress` do frontend) sem tool, rota nem proxy novos. O `mcp-server` e a `agent-api` repassam o dicionário sem conhecer o campo; só o frontend, que o exibe, o valida.
3. **Regra de cálculo:** documentada no cabeçalho do módulo e em [study-api.md, seção 5.12](../lld/study-api.md). Em resumo: estado por tópico (`a_estudar`, `revisar`, `visto`) a partir de respostas, acerto e revisão vencida (mínimo de 3 respostas e 70%, os mesmos números dos pontos fracos); prioridade (fracos, depois revisões vencidas, depois novos por peso do domínio); calendário diário até 7 dias e semanal depois (teto de 8 semanas).
4. **Compatibilidade:** o campo é opcional no frontend (`study_plan?`). Uma `agent-api` ou `study-api` anterior à #133 faz o painel mostrar "cronograma indisponível", não um erro.

## Alternativas consideradas

### Alternativa A: rota própria `GET /users/{id}/study-plan` + tool MCP + rota na agent-api + proxy do frontend

- **Prós:** contrato separado e versionável; o progresso não cresce; o plano poderia ser pedido sem o resto.
- **Contras:** toca quatro serviços para um dado derivado do mesmo conjunto de números; duas chamadas (progresso e plano) calculando os mesmos agregados; mais uma tool (12ª) a expor e a guardar (A1, [ADR-0013](0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md), [ADR-0017](0017-exposicao-da-tool-report-question-na-guarda-a1.md)); mais superfície e mais testes sem benefício hoje.

### Alternativa B: função pura em `frontend/lib`, com o catálogo vindo do progresso

- **Prós:** nenhuma mudança de contrato; um serviço só.
- **Contras:** a regra de estudo (limiares, prioridade, pesos do exame) sairia do contexto Estudo e iria para a Apresentação, contra o [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md) e o RNF-22; o domínio do frontend não deve conhecer o peso dos domínios do exame; outro cliente (CLI, relatório) teria de reimplementar; a regra ficaria em TypeScript, fora da suíte de regras puras e da mutação já usada na `study-api`.

### Alternativa C: o LLM monta o cronograma

- **Prós:** texto livre e flexível.
- **Contras:** descartada pela decisão de 2026-12-19: não é determinística nem testável e pode inventar conteúdo (RNF-15).

## Consequências

### Positivas

- Um só lugar para a regra, junto das demais regras puras do Estudo e testável sem I/O (tabela de casos e mutação).
- Zero tools, rotas ou proxies novos; o plano acompanha o progresso e muda a cada resposta.
- O plano não carrega gabarito: só tópico, estado, motivo e contagens (RNF-01; teste de contrato).

### Negativas

- O payload de progresso cresce (19 tópicos no máximo, sem texto longo). O LLM também recebe o campo quando chama `get_progress` dentro do laço; isso não é um problema de segurança (sem gabarito), apenas mais tokens.
- Contrato acoplado: o plano e o progresso evoluem juntos. Se o plano passar a ter vida própria (por exemplo, simular "e se"), a alternativa A passa a valer e este ADR é revisto.
- A fila de revisão entra pela **prévia** (até 5 itens), não por uma contagem por tópico: um tópico com revisão vencida fora da prévia não aparece como "revisar" por esse motivo. Limite aceito; uma contagem por tópico exigiria uma consulta nova.

## Riscos e pontos em aberto

- **Limiares e ritmo** (2 tópicos por dia, 3 por semana sem data, teto de 8 semanas) são premissas do dev-engineer, a confirmar por quem responde pelo projeto.
- O plano não considera tempo de estudo disponível do aluno nem simulados feitos; é uma ordem sugerida, não uma previsão de aprovação.
