# ADR-0006: LangGraph com grafo de três nós (recall, agent, remember)

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** proposta da issue #7; LangGraph consta da stack decidida (RC-01) e o grafo de três nós, de RF-15; aceito pelo responsável em 2026-11-23
- **Aceite:** decidido pelo responsável em 2026-11-23: alternativa D (LangGraph com `StateGraph` de três nós) confirmada como está escrita. **O nó de guarda continua proposta** (D-27) e não faz parte do que foi aceito.

## Contexto

A `agent-api` orquestra, a cada mensagem: recuperar fatos do aluno, deixar o LLM conversar e chamar tools, e gravar fatos novos. O RF-15 e a issue #33 (F3-05) descrevem um `StateGraph` do LangGraph com **três nós**: `recall` (busca na memória longa), `agent` (ReAct com as tools MCP) e `remember` (grava na memória longa), com estado de mensagens, `user_id`, memórias recuperadas e `tools_used` (derivado dos `ToolMessage` realmente executados). O ReAct tem limite de iterações e timeout (RNF-05, RNF-24). A memória longa é opcional (RNF-08): `recall` e `remember` falham sem derrubar o chat. O LLM é acessado por uma porta `LLMProvider` (D-27 item 5); o provedor (Ollama no desenvolvimento como direção atual, Bedrock como proposta na nuvem, e o `langchain-anthropic` do RC-01) está em revisão (D-25, D-34) e **este ADR não decide o provedor**.

## Decisão

Adotamos o **LangGraph com um grafo de três nós** na ordem `recall`, `agent`, `remember`. O `agent` contém o ciclo ReAct (LLM e execução das tools MCP); os outros dois nós são passos de memória fora do ciclo ReAct (o `recall` é uma busca; o `remember` chama o LLM para extrair fatos), com ordem fixa e falha isolada, testáveis com fakes (issue #33). O histórico da memória curta é carregado e salvo na camada HTTP, **fora do grafo** (RF-17, [ADR-0003](0003-redis-para-memoria-curta.md)).

**Como o nó de guarda proposto se encaixa (não decidido):** o [system design, seção 11](../arquitetura/system-design.md#11-guardrails) propõe, entre `agent` e a execução das tools, um **nó de guarda** para `submit_answer` (A2) e a exposição condicional da tool (A1). Se o responsável aceitá-los (D-27), a guarda vive **dentro do ciclo do `agent`**, como um nó entre a decisão do modelo e a execução da tool; os três nós de nível superior não mudam, mas o `agent` deixa de ser um agente pronto e passa a ser um subgrafo próprio. Se a opção pronta do LangGraph ou do LangChain não permitir inserir esse passo, o subgrafo é escrito à mão (**não verificado**). Se, ao contrário, a guarda for tratada como um quarto nó de nível superior, este ADR deve ser substituído; a pergunta D-27 (item 5) inclui o módulo da guarda na estrutura da `agent-api`.

## Alternativas consideradas

### Alternativa A: agente ReAct pronto, sem nós de memória (memória como tool)

- **Prós:** o menos código; a memória vira uma tool que o modelo decide chamar; a documentação do LangChain v1 recomenda `create_agent` para construir agentes e diz que ele substitui o `create_react_agent` (guia de migração, consulta de 2026-11-22).
- **Contras:** o `recall` e o `remember` dependeriam de o modelo escolher chamá-los (a ordem e a chamada ficariam a critério do modelo), o que torna a degradação graciosa e o teste de ordem mais difíceis; fatos de memória entrariam no ciclo do LLM; fica difícil inserir um nó de guarda entre a decisão e a execução (sem verificação de que a opção pronta o permita).

### Alternativa B: AgentExecutor do LangChain clássico

- **Prós:** conhecido e bastante documentado.
- **Contras:** o guia de migração consultado (2026-11-22) não menciona o `AgentExecutor`, então **seu estado atual não foi verificado**; o grafo explícito já é a escolha do RC-01; controle de fluxo menos explícito que o do `StateGraph`.

### Alternativa C: laço próprio sem framework

- **Prós:** nenhuma dependência de grafo; controle total do fluxo e da guarda.
- **Contras:** reescrever execução de tools, estado e testes; contraria o RC-01; perde a visualização e a possibilidade de persistência do framework (a documentação do LangGraph lista persistência e execução durável, consulta de 2026-11-22; o projeto não as usa hoje).

### Alternativa D: LangGraph com `StateGraph` de três nós (adotada)

- **Prós:** fluxo explícito e testável com LLM fake (ordem dos nós, uso da memória no prompt, `tools_used`); os passos de memória têm ordem fixa e são opcionais (falha isolada, RNF-08); abre espaço para o nó de guarda se aceito.
- **Contras:** ver consequências negativas.

## Consequências

### Positivas

- Ordem e responsabilidades visíveis no código e nos traces (spans por nó, [system design, seção 10](../arquitetura/system-design.md#10-observabilidade)).
- Testes herméticos com fakes de LLM, Redis e Mem0 (RNF-17).
- O ciclo ReAct fica limitado por iterações e timeout (RNF-05, RNF-24).

### Negativas

- **Dependência de um framework em evolução rápida:** as APIs recomendadas mudaram (o `create_react_agent` foi substituído pelo `create_agent` no LangChain v1, segundo o guia de migração); fixar versões e revisar a cada atualização.
- **O `remember` consome o LLM** (extração de fatos) e soma tempo à resposta se bloquear (RNF-14); a decisão de bloqueio é de F3-05 e F3-06 e **não está tomada**.
- **A guarda proposta muda a forma do `agent`** (de agente pronto para subgrafo próprio), o que aumenta o código a manter e a testar (D-27).
- **Acoplamento do `agent` ao provedor de LLM** por meio de `langchain-anthropic` (RC-01, em revisão: D-25, D-34): um segundo adaptador de LLM pesa no grafo e nos testes de eval.
- Um grafo de três nós é simples, **mas o nome "três nós" descreve só o nível superior**; o `agent` esconde um ciclo com decisões.
- Mesmo com grafo, **o comportamento do modelo continua sendo mitigação**: o grafo organiza, não impede que o modelo escolha mal uma tool (por isso as guardas, propostas, e o eval).

### Riscos

- **Loop ou custo no ReAct:** limitado por `AGENT_MAX_ITERATIONS` e timeout (P-04).
- **Mudança de versão do framework** quebrando o grafo: mitigar com versões fixas e testes de fluxo.

## Links

- **Requisitos:** [RF-15, RF-16, RF-17, RNF-05, RNF-08, RNF-14, RNF-24, RC-01](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `agent-api` (`graph.py`, `prompts.py`, `tools.py`); issue #33 (F3-05); [estilo-arquitetural.md, seção 5.2](../arquitetura/estilo-arquitetural.md#52-agent-api); [system-design.md](../arquitetura/system-design.md#11-guardrails)
- **ADRs relacionados:** [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0002](0002-mcp-como-camada-de-tools.md), [ADR-0003](0003-redis-para-memoria-curta.md), [ADR-0004](0004-mem0-e-pgvector-para-memoria-longa.md), [ADR-0007](0007-observabilidade-com-langfuse.md), [ADR-0008](0008-estilo-interno-clean-hexagonal.md), [ADR-0011](0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md); dúvidas [D-25, D-27, D-34](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
