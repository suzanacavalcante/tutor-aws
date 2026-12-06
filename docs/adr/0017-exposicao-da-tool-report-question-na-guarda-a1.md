# ADR-0017: Exposição da tool `report_question` na guarda A1 (revisão da A1 do ADR-0013)

- **Status:** proposto (implementado na issue #86; pendente de aprovação por quem responde pelo projeto)
- **Data:** 2026-12-05
- **Decisores:** implementação derivada da [D-61](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) (decidida por quem responde pelo projeto em 2026-11-26, no PR #81) e do [ADR-0015](0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) (aceito em 2026-11-26)
- **Relação:** complementa e revê a regra **A1** do [ADR-0013](0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) sem editar o ADR-0013 aceito (defasagem registrada em [docs/README.md](../README.md#defasagens-conhecidas-de-documentos-aceitos)).

## Contexto

O [ADR-0013](0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) definiu a guarda **A1** (exposição de tools por estado da conversa) quando o `mcp-server` expunha 10 tools: `submit_answer` só com questão pendente, `submit_mock_exam` só com simulado em andamento, `create_user` só sem `user_id`, e `update_user` + `start_mock_exam` sempre expostas com `user_id`.

Com o [ADR-0015](0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) e a [D-61](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto), nasceu o requisito **RF-35** (reporte de questão pelo aluno) via uma **11ª tool**, `report_question`, com categoria fechada (`wrong_key`, `ambiguous`, `outdated_source`, `other`) e sem texto livre. É necessário definir como a guarda A1 e a sobrescrita de `user_id` se aplicam a essa nova tool sem fragilizar as garantias contra escrita indevida (`AM-04`, `AM-05`, `AM-35`, `AM-36`).

## Decisão

1. **A1 — Exposição permanente com `user_id`:** `report_question` fica **sempre exposta quando existe `user_id` na sessão** (assim como `update_user` e `start_mock_exam`), e **nunca** é exposta sem `user_id`.
2. **Sobrescrita de `user_id`:** segue a regra única do ADR-0013 — o nó de guarda da `agent-api` sobrescreve `user_id` com o valor da sessão; o `mcp-server` valida apenas presença e formato (`RNF-05`).
3. **Sem guarda A2 de parser de alternativa:** diferentemente de `submit_answer`, `report_question` **não altera** a questão, o histórico de tentativas nem o `ReviewState` (`INV-75`). O aluno pode reportar uma questão respondida há vários turnos ou em simulado já finalizado; exigir questão pendente no Redis bloquearia reportes legítimos pós-correção.
4. **Autorização e integridade a jusante na `study-api` (`INV-75`, `AM-35`, `AM-36`):**
   - Só aceita `question_id` já servido ao aluno no estudo avulso (`D-26`) ou com tentativa dele; questão pertencente a simulado em andamento é recusada com `422` até a submissão.
   - Categoria fechada obrigatória (`wrong_key`, `ambiguous`, `outdated_source`, `other`), sem campo de texto livre (`extra="forbid"`, `AM-36`).
   - No máximo um reporte por par `(user_id, question_id)` garantido por `UNIQUE` no banco; repetido retorna `409`.
   - O reporte grava apenas em `question_reports` e retorna somente confirmação, sem gabarito nem texto livre.

## Alternativas consideradas

### Alternativa A: expor `report_question` apenas com questão pendente no estado (como `submit_answer`)

- **Prós:** reduz a janela em que o LLM pode chamar a tool.
- **Contras:** impede o aluno de reportar uma questão logo após receber a correção/explicação (quando a questão já deixou de ser pendente) ou após finalizar um simulado — exatamente o momento em que o aluno percebe um possível erro de gabarito ou fonte desatualizada.

### Alternativa B: sempre exposta com `user_id` e invariantes `INV-75` na `study-api` (adotada)

- **Prós:** cobre reporte no estudo avulso (antes ou depois da resposta) e após simulado finalizado; impacto de chamada espúria é limitado a trabalho de triagem (`AM-35`, risco baixo), pois nada no progresso ou no banco de questões é alterado.
- **Contras:** um modelo confuso pode chamar `report_question` sem o aluno pedir; mitigado pela descrição explícita da tool, instrução de system prompt na `#33` e cenário de eval na `#36`.

## Consequências

### Positivas

- Preserva o ADR-0013 sem editá-lo e estende a guarda A1 de forma explícita para a 11ª tool.
- Garante `INV-75`, `AM-35` e `AM-36` por código na `study-api` (independentemente de quem chama o `mcp-server`).
- Mantém o reporte totalmente fora dos prompts do gerador/revisor de rascunhos (`AM-36`).

### Negativas

- Aumenta o catálogo exposto ao LLM de 10 para 11 tools quando há `user_id`.
- Sem limitador de taxa no MVP (`D-45`, `RA-04`), o controle de volume fica na unicidade `(user_id, question_id)` e na elegibilidade `INV-75`.

## Links

- **Requisitos:** [RF-14, RF-35](../requisitos.md#21-cadastro-e-catálogo), [RNF-05](../requisitos.md), [INV-75](../dominio/agregados-e-invariantes.md#ag-02-questão)
- **Ameaças:** [AM-35 e AM-36](../seguranca/threat-model.md#4-tabela-de-ameaças)
- **ADRs relacionados:** revê a A1 do [ADR-0013](0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md); decorre do [ADR-0015](0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md); atualiza a contagem de tools frente ao [ADR-0002](0002-mcp-como-camada-de-tools.md) e [ADR-0014](0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)
- **Issues:** #86 (implementação), #33 (regra no system prompt da `agent-api`), #36 (cenário de eval)
