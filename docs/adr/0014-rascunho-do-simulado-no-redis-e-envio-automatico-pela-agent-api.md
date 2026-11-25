# ADR-0014: Rascunho do simulado no Redis e envio automático pela agent-api

- **Status:** aceito por delegação em 2026-11-25, sujeito à aprovação final de quem responde pelo projeto no relatório de 2026-11-25
- **Data:** 2026-11-25
- **Decisores:** guardar o rascunho no Redis é decisão de quem responde pelo projeto (D-03, 2026-11-23); o restante foi decidido pelo Tech Lead por delegação de quem responde pelo projeto (2026-11-25), sujeito à aprovação final no relatório de 2026-11-25; fecha a [D-48](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) e a [D-49](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)

## Contexto

Quem responde pelo projeto decidiu em 2026-11-23 (D-03, D-07) que o aluno pode voltar a uma questão do simulado, que as respostas parciais ficam no **Redis** antes do envio e que o simulado completo tem prazo duro de 90 minutos, contado pelo servidor, com envio automático ao vencer. Ficaram abertos: quem escreve o rascunho, o TTL (o de 24 h da memória curta não serve), o que acontece com o Redis fora, como o rascunho chega ao Estudo (a Study API não lê o Redis, FN-06) e onde roda o envio automático. O [ADR-0003](0003-redis-para-memoria-curta.md) (aceito) trata o conteúdo do Redis como perdível sem dano e diz que o que o aluno conquistou não mora nele; o rascunho é exceção a essa regra. Requisitos: RF-10, RF-29, RNF-11, RNF-24; DS-03.

## Decisão

Adotamos:

1. **Quem escreve:** o código da `agent-api` grava o rascunho a partir das mensagens do aluno, com o mesmo parser da guarda A2 ([ADR-0013](0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)). Sem tool nova (continuam 10 tools).
2. **TTL:** simulado completo, prazo mais 15 minutos; simulado de domínio, 7 dias.
3. **Redis fora:** o rascunho se perde, o Tutor avisa e `submit_mock_exam` é recusado (falha fechada, DS-03).
4. **Envio manual e automático:** feitos pela `agent-api`, que lê o rascunho e chama `submit_mock_exam` pelo cliente MCP fora do laço do LLM (como no [ADR-0012](0012-get-progress-da-agent-api-pela-tool-get-progress.md)). A Study API continua sem ler o Redis (FN-06).
5. **Prazo do completo:** uma tarefa periódica da `agent-api`, a cada 30 s, envia os rascunhos de simulados completos com prazo vencido (`finish_mode` automático). A tolerância de 2 minutos vale só para o envio automático da `agent-api` (`finish_mode` automático); depois do prazo, o envio manual é recusado com 409 (D-07), e o automático, depois do prazo mais 2 minutos; sem envio automático até lá, o simulado vira **abandonado** (D-50), verificado sob demanda no próximo acesso. O progresso traz `deadline_at` e `server_time`, para o painel calcular o tempo restante sem depender do relógio do navegador.

Este ADR registra a **exceção ao ADR-0003** sem editá-lo (a defasagem está listada em [docs/README.md](../README.md#defasagens-conhecidas-de-documentos-aceitos)).

## Alternativas consideradas

### Alternativa A: temporizador e envio dentro da Study API

- **Prós:** quem conta o tempo é o dono do simulado.
- **Contras:** a Study API não tem o rascunho (está no Redis da Conversa) e não lê o Redis (FN-06); exigiria levar o rascunho ao Estudo a cada resposta.

### Alternativa B: tool nova para gravar cada resposta parcial

- **Prós:** caminho explícito, visível em `tools_used`.
- **Contras:** põe o LLM no caminho do conteúdo da escrita, que a A2 e o ADR-0013 tiram; 11ª tool.

### Alternativa C: rascunho no `postgres` da Study API

- **Prós:** durável; sobrevive à queda do Redis.
- **Contras:** contraria a decisão D-03 (rascunho no Redis); cria escrita parcial no banco do Estudo antes da submissão (PD-13).

## Consequências

### Positivas

- O envio do simulado não depende do LLM: lê o rascunho, monta as respostas e chama a tool por código.
- O tempo restante vem do servidor (`deadline_at`, `server_time`).

### Negativas

- O Redis passa a guardar dado cuja perda custa respostas ainda não enviadas; nunca tentativas gravadas, que só nascem na submissão.
- A `agent-api` ganha uma tarefa periódica e uma segunda chamada de tool fora do laço do LLM.
- Com a `agent-api` ou o Redis fora no prazo, o simulado completo vira abandonado, não um resultado com nota estimada zero.

### Riscos

- **Viabilidade de chamar a tool fora do laço** com `langchain-mcp-adapters` não verificada (mesmo risco do ADR-0012).
- **Várias réplicas da `agent-api`** enviariam o mesmo rascunho duas vezes; a Study API responde 409 à segunda (INV-27). Para 1 a 3 alunos há uma réplica (DS-01).
- Os valores (30 s, 2 minutos, 15 minutos, 7 dias) não foram medidos; são constantes ajustáveis.

## Links

- **Requisitos:** [RF-10, RF-29, RNF-11, RNF-24](../requisitos.md); [INV-53, INV-54](../dominio/agregados-e-invariantes.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `agent-api` (rascunho, tarefa periódica, cliente MCP), `study-api` (tolerância e abandono); issues #21, #29, #33, #34 e #41
- **ADRs relacionados:** exceção ao [ADR-0003](0003-redis-para-memoria-curta.md), sem editá-lo; [ADR-0012](0012-get-progress-da-agent-api-pela-tool-get-progress.md); [ADR-0013](0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)
