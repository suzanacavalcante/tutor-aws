# ADR-0003: Redis para a memória curta

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** proposta da issue #7; o Redis consta da stack decidida (RC-01); a política de falha (Q-03) foi decidida pelo responsável em 2026-11-21 (DS-03); aceito pelo responsável em 2026-11-23
- **Aceite:** decidido pelo responsável em 2026-11-23: alternativa C (Redis) confirmada como está escrita; a política de falha (Q-03, DS-03) já era decisão dele de 2026-11-21. O que depende da guarda de escrita (A2) continua proposta (D-27).

## Contexto

A **memória curta** é o histórico recente da conversa por `thread_id`, em janela das últimas N mensagens e com TTL (RF-17, RNF-24; padrões P-04: 10 mensagens e 24 h, a validar). É carregada e salva na camada HTTP da `agent-api`, antes e depois de invocar o grafo (RF-17, issue #29), atrás da porta `ShortMemory` (`load`, `save`). Pelo [system design](../arquitetura/system-design.md#7-dados-e-estado), a questão entregue e ainda não respondida ficaria no mesmo estado, por `thread_id`: isso é **premissa PS-05**, ligada à guarda de escrita proposta (D-26, D-27), e não é o objeto desta decisão. O que o aluno **conquistou** não mora no Redis: está só no `postgres` da `study-api` (regra da seção 7 do system design).

## Decisão

Adotamos o **Redis** para a memória curta, atrás da porta `ShortMemory`, com janela e TTL configuráveis (RNF-21). Tratamos o conteúdo como **perdível sem dano ao estudo**: a conversa recomeça sem histórico.

**Quando o Redis está fora (Q-03, decidida em DS-03):** o chat continua para conversa e leitura, **sem histórico**; `submit_answer` é **recusado** com mensagem clara, porque a guarda não consegue validar a questão pendente. Consequência registrada (sob a premissa PS-05): **o estado da questão apresentada depende do Redis**; sem ele, uma questão entregue por `next_questions` não poderia ser respondida, e o Tutor deve avisar o aluno (detalhe do LLD da #29, D-27 item 4). A falha vira log, nunca exceção solta (RNF-11); timeout curto e sem retry ([system design, seção 5](../arquitetura/system-design.md#5-falhas-e-degradação)). A política de falha do Redis foi **decidida pelo responsável em 2026-11-21** (Q-03, DS-03, [system design, seção 1](../arquitetura/system-design.md#1-decisões-do-responsável-e-escopo)); este ADR a registra e foi aceito em 2026-11-23. A Q-03 não foi editada em `requisitos.md`. O que depende da guarda de escrita (A2) continua proposta (D-27).

## Alternativas consideradas

### Alternativa A: Postgres (tabela de mensagens)

- **Prós:** um componente a menos (o `postgres` já existe); persistência durável e consultável; um backup só.
- **Contras:** mensagens de conversa (com texto do aluno) passariam a morar no banco do Estudo ou em um esquema novo, aproximando-o do dado insubstituível; TTL e janela exigem rotina própria de limpeza; carga de leitura e escrita por turno no banco que serve o estudo; a regra "o que a Conversa guarda é descartável" (seção 7) perde a separação física.

### Alternativa B: memória em processo da `agent-api`

- **Prós:** sem dependência nova, latência mínima, o mais simples.
- **Contras:** perde o histórico a cada reinício (RNF-26 pede que o estado persista após reinício do serviço); não funciona com mais de uma instância da `agent-api`; o estado da questão apresentada se perderia a cada deploy; o teste de isolamento por `thread_id` é o mesmo, mas a degradação "Redis fora" deixaria de existir, escondendo um cenário (QA-07).

### Alternativa C: Redis (adotada)

- **Prós:** TTL nativo por chave (a expiração apaga a chave; documentação oficial do `EXPIRE`, consulta de 2026-11-22); estrutura de lista por `thread_id` encaixa com a janela (issue #29); isola o estado da conversa do banco do Estudo; fakes simples em teste (`fakeredis` ou implementação própria, RNF-17).
- **Contras:** ver consequências negativas.

### Alternativa D: persistência do próprio LangGraph (checkpointer)

- **Prós:** o framework já guarda o estado do grafo e permite retomar após falha (a documentação do LangGraph, consulta de 2026-11-22, lista persistência e execução durável).
- **Contras:** o RF-17 pede carregar e salvar na camada HTTP, com janela e TTL, e uma porta própria `ShortMemory` (RNF-22); acopla a memória ao formato do framework; os adaptadores de armazenamento disponíveis e seu suporte a TTL **não foram verificados**.

## Consequências

### Positivas

- Memória curta com expiração simples, fora do banco do estudo; a regra "conquistado só no `postgres`" fica intacta.
- A porta `ShortMemory` permite fake em memória nos testes e troca futura (RNF-22, T-05).

### Negativas

- **Mais um serviço no compose** (RNF-20) e, na AWS, um serviço gerenciado a mais (proposta em [cloud-aws.md](../arquitetura/cloud-aws.md)); na nuvem o Redis pede URL com TLS, o que a porta deve aceitar (D-34).
- **Redis fora tira a capacidade de responder questões** (a escrita é recusada), embora não perca dado de estudo: o aluno pode ler e conversar, mas não praticar. É o preço de "falhar fechado nas escritas" (DS-03).
- **A questão apresentada (premissa PS-05) depende do Redis** e a Study API não guarda a apresentação (PD-03, D-03, D-26): uma perda do Redis entre `next_questions` e a resposta recusa a resposta e exige pedir nova questão.
- **Perda silenciosa de histórico** ao expirar o TTL (24 h, premissa) ou reiniciar sem persistência: a conversa recomeça sem contexto (T-03; a memória longa cobre só os fatos duráveis). A documentação oficial lista RDB, AOF ou nenhuma persistência (consulta de 2026-11-22); a configuração do compose é decisão da #44 e **não foi verificada**.
- **Dados pessoais no Redis** (texto das conversas): retenção e exclusão seguem em aberto (Q-07, Q-11).
- Serialização em JSON de mensagens exige limitar o crescimento de ferramentas e conteúdo técnico (issue #29).

### Riscos

- **Valores de janela e TTL inadequados** (Q-02, P-04): são configuráveis; revisar após uso.
- **Licenciamento e versão do Redis** não foram analisados; a alternativa Valkey está só citada em [cloud-aws.md](../arquitetura/cloud-aws.md) (RC-01 diz "Redis"; trocar exige ADR).

## Links

- **Requisitos:** [RF-17, RNF-11, RNF-24, RNF-26, RC-01, Q-03, P-04](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `agent-api` (`ports.py`, `adapters/redis_memory.py`); LLD da issue #29; [system-design.md](../arquitetura/system-design.md#1-decisões-do-responsável-e-escopo) (DS-03), seções 5 e 7
- **ADRs relacionados:** [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md) (guardas de escrita propostas dependem do estado), [ADR-0004](0004-mem0-e-pgvector-para-memoria-longa.md) (memória longa), [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md); dúvidas [D-03, D-26, D-27](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
