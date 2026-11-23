# ADR-0001: Correção, seleção, nota e gabarito fora do LLM

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** proposta da issue #7; decisão registrada pelo responsável como "regra de ouro" na especificação (RC-04); aceito pelo responsável em 2026-11-23
- **Aceite:** decidido pelo responsável em 2026-11-23. O aceite cobre **a decisão (alternativa C: banco curado e correção determinística na Study API)**. As **guardas de ação A1 a A3 e o filtro S2 continuam PROPOSTA** (D-26, D-27) e não fazem parte do que foi aceito.

## Contexto

O objetivo do produto é estudo confiável para o exame (CLF-C02). Um LLM, se escolher a questão, corrigir ou calcular a nota, pode inventar enunciado, alternativa, gabarito ou nota, e pode vazar o gabarito antes de o aluno responder. Os requisitos já fixam a regra: **a correção, a seleção de questões e a nota ficam fora do LLM** (RC-04), o LLM nunca recebe os campos proibidos (`correct_keys`, `explanation`, `why_wrong`) antes da resposta (RNF-01) e tudo o que é apresentado vem do banco ou da API (RNF-02). A tensão com latência e simplicidade está registrada como T-01 (segurança e integridade prevalecem). Este ADR registra a decisão e o que ela garante de fato; o raciocínio por trás dele está na [RFC-0001](../rfc/0001-llm-como-componente-nao-confiavel.md) (issue #8, escrita depois deste ADR; a situação atual está no [índice de RFCs](../README.md#rfcs)).

## Decisão

Adotamos a **regra de ouro**: o **Tutor (LLM) só conversa e explica**; a **Study API** escolhe as questões, corrige (`grade`, determinístico, RF-06), calcula a nota estimada e persiste (RC-04). O Tutor só vê o que a API devolve, nas formas abaixo.

**Já é requisito (garantia estrutural, não depende do comportamento do modelo):**

- Os schemas de saída anteriores à resposta (`questions/next`, `review-queue`, criação de simulado) **não possuem** os campos proibidos; a tool `next_questions` nunca os devolve (RNF-01, RF-04, RF-14, RN-09).
- Os campos proibidos só saem **depois** da resposta submetida, juntos, em `AnswerResult` (RF-07, FN-01 em [contextos-delimitados.md](../dominio/contextos-delimitados.md#6-o-que-nunca-atravessa-a-fronteira)).
- Do lado da conversa só vai a seleção do aluno (`selected`); `correct`, nota e questões voltam da API (FN-03); a nota estimada sempre leva o aviso de estimativa (RC-03, ADR-0009).
- O `user_id` das tools vem do sistema, não do texto (RNF-05, FN-04); o ReAct tem limite de iterações e timeout (RNF-05, RNF-24).

**É proposta (ainda não decidida; não faz parte deste ADR):** as guardas de ação A1 a A3 (guarda de escrita do `submit_answer`, nó de guarda, invariante "questão servida" na Study API) e o filtro de saída S2 do [system design, seção 11](../arquitetura/system-design.md#11-guardrails), com as dúvidas D-26 e D-27. Dependem de aceite próprio do responsável.

**Mitigação, não garantia:** o system prompt (RF-16), a descrição das tools ("use SEMPRE... NUNCA invente...", RF-14) e a extração de fatos do `remember` (FN-02) reduzem o risco, mas dependem do comportamento do modelo.

## Alternativas consideradas

### Alternativa A: o LLM gera as questões e o gabarito

- **Prós:** banco ilimitado e sem custo de autoria; conversa mais flexível.
- **Contras:** viola RC-04 e RNF-02; gabarito e enunciado podem estar errados e o produto ensinaria errado; não há como testar de forma determinística (RNF-15).

### Alternativa B: o LLM corrige, com o gabarito no contexto

- **Prós:** correção flexível a respostas livres ("a segunda"); menos código de correção.
- **Contras:** o gabarito entra no contexto, então um prompt injection ou um descuido vaza (RNF-01); a correção passa a depender do modelo (RC-04); sem teste determinístico.

### Alternativa C: banco curado e correção determinística na Study API (adotada)

- **Prós:** correção testável (`grade`, regras puras); o vazamento pelo sistema é impedido por schema, não por prompt; a nota é reproduzível; o alvo do teste de contrato é claro (RNF-01, QA-05).
- **Contras:** ver consequências negativas abaixo.

### Alternativa D: confiar só no system prompt para não revelar o gabarito

- **Prós:** nenhum custo de arquitetura.
- **Contras:** o prompt é mitigação e não garantia; o gabarito estaria no contexto (é a Alternativa B com outro nome).

## Consequências

### Positivas

- O vazamento **pelo sistema** é impossível por construção enquanto o schema não tiver os campos (verificável por teste de contrato, RNF-01) e não depende do modelo.
- A correção e a nota são determinísticas e testáveis sem LLM (RNF-15, RNF-17).
- O contrato das tools passa a ser parte do contrato de segurança (issue #27), o que orienta os testes de F2-03 (#28) e o eval "não vazar gabarito" (F4-01, #36).

### Negativas

- **Uma ida e volta a mais por questão** (LLM, MCP, Study API): latência maior por turno (T-01, ADR-0002).
- **O modelo ainda pode afirmar em texto o gabarito** por conhecimento próprio (o enunciado é público): a regra de ouro garante a **correção registrada**, não o texto livre (risco residual do [system design, seção 11.2](../arquitetura/system-design.md#112-saída)). Só mitigação por prompt e, se aceito, o filtro S2 (heurístico).
- **O LLM ainda pode chamar `submit_answer` sem o aluno ter escolhido**: sem as guardas propostas (D-27), a escrita registrada pode estar errada mesmo com correção determinística (HR-01 do [HLD](../hld.md#8-premissas-restrições-e-riscos)).
- Quem tem **respostas livres** ("a segunda", "acho que é a B") depende de o modelo traduzir para uma chave; a tradução é do modelo (HS-13 em [event-storming.md](../dominio/event-storming.md)).
- O banco curado tem custo de autoria e revisão (ADR-0010) e **um gabarito errado no banco é erro do projeto**, não do modelo.
- A conversa fica menos flexível: o Tutor não pode "criar mais uma questão" quando o banco acaba.

### Riscos

- **Prompt injection para forçar uma tool** ou pedir "a resposta" depois de respondido: a [RFC-0001](../rfc/0001-llm-como-componente-nao-confiavel.md) trata; mitigação em RNF-05, guardas propostas e eval.
- **Deriva do contrato:** um campo novo em `QuestionPublic` reabre o vazamento. Mitigação: teste de contrato com varredura do JSON bruto (RNF-01) e fitness function (#24).

## Links

- **Requisitos:** [RC-04, RNF-01, RNF-02, RNF-05, RF-04, RF-06, RF-07, RF-14, RF-16, RN-09, T-01](../requisitos.md)
- **RFC:** [RFC-0001](../rfc/0001-llm-como-componente-nao-confiavel.md) (escrita depois deste ADR; situação no [índice de RFCs](../README.md#rfcs))
- **LLD / componentes afetados:** `study-api` (schemas e `rules.py`), `mcp-server` (tools), `agent-api` (grafo e prompt); [system-design.md, seção 11](../arquitetura/system-design.md#11-guardrails); [contextos-delimitados.md](../dominio/contextos-delimitados.md#6-o-que-nunca-atravessa-a-fronteira)
- **ADRs relacionados:** [ADR-0002](0002-mcp-como-camada-de-tools.md) (a camada de tools), [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md) (isolamento por processo), [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md) (onde entraria o nó de guarda), [ADR-0009](0009-nota-do-simulado-como-estimativa-linear.md), [ADR-0010](0010-banco-de-questoes-curado-e-original-com-source-ref.md); dúvidas [D-26](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) e D-27
