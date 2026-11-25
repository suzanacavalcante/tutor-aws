# ADR-0012: O GET /progress da agent-api usa a tool get_progress pelo cliente MCP, sem HTTP direto à study-api

- **Status:** aceito por delegação em 2026-11-25, sujeito à aprovação final de quem responde pelo projeto no relatório de 2026-11-25
- **Data:** 2026-11-25
- **Decisores:** a D-20 foi decidida por quem responde pelo projeto em 2026-11-23, ao aceitar a recomendação do Tech Lead; o ADR foi aceito pelo Tech Lead por delegação de quem responde pelo projeto em 2026-11-25, sujeito à aprovação final no relatório de 2026-11-25

## Contexto

O painel de progresso (RF-20) mostra o que o `GET /progress/{user_id}` da `agent-api` devolve, e o navegador só alcança `api/chat` e `api/progress` (RNF-07). A issue #34 descreve esse endpoint como "proxy fino para o progresso da Study API (via MCP client ou HTTP; decidir e documentar)". Hoje há um único caminho da Conversa ao Estudo: Conversa, Integração (`mcp-server`, camada anticorrupção), Estudo ([ADR-0002](0002-mcp-como-camada-de-tools.md) e [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md), aceitos). A tool `get_progress` está prevista (RF-14). O painel não passa pelo LLM, então a chamada à tool, se for adotada, acontece **fora do laço do LLM**. Dúvida de origem: [D-20](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto).

## Decisão

Adotamos: o `GET /progress/{user_id}` da `agent-api` obtém o progresso pela tool `get_progress`, chamada por um **cliente MCP da própria `agent-api`, fora do laço do LLM**, e **não** por HTTP direto à `study-api`. Há um só caminho ao Estudo, o da camada anticorrupção; o relacionamento RL-04 do Context Map, que previa a segunda dependência, é retirado ([contextos-delimitados.md](../dominio/contextos-delimitados.md#41-relacionamentos)). Consequência de projeto: o `/progress` passa a depender de `tools_loaded` (RNF-10) e responde 503 enquanto as tools não carregaram. O `user_id` da chamada segue a regra de identidade do sistema (RNF-05, FN-04).

## Alternativas consideradas

### Alternativa A: cliente MCP da `agent-api`, fora do laço do LLM (escolhida pela decisão de 2026-11-23)

- **Prós:** um único caminho ao Estudo; timeouts, retry de leitura (P-03) e tradução de erros ficam só na Integração; a Study API não ganha um segundo consumidor; na AWS, o security group da `agent-api` não precisa de saída para a `study-api` ([cloud-aws.md](../arquitetura/cloud-aws.md#5-responsabilidade-compartilhada-e-segurança)).
- **Contras:** um salto a mais por consulta (agent-api, mcp-server, study-api); o painel depende de `tools_loaded` e do `mcp-server`; a `agent-api` precisa de um cliente MCP usado fora do agente.

### Alternativa B: HTTP direto da `agent-api` à `study-api`

- **Prós:** um salto a menos; o painel não depende de `tools_loaded`.
- **Contras:** nasce o RL-04, uma segunda dependência da Conversa sobre o Estudo fora da camada anticorrupção; a `agent-api` duplicaria timeouts, retry e tradução de erros; a regra "a Conversa não chama o Estudo diretamente" (FN-06) teria exceção; a `study-api` teria dois consumidores; abre uma regra de rede a mais na AWS.

### Alternativa C: o progresso do painel vem de uma chamada da tool dentro do laço do agente

- **Prós:** reaproveita o laço existente.
- **Contras:** colocaria o LLM como intermediário de um dado que só é exibido; custo e latência de uma chamada ao LLM por atualização do painel (RNF-14), com o LLM local como gargalo (DS-01).

## Consequências

### Positivas

- Uma fronteira só entre Conversa e Estudo: um lugar para validar, medir e testar o contrato do progresso (CT-01).
- Menos regras de rede e de configuração (uma `STUDY_API_URL` a menos na `agent-api`).

### Negativas

- Um salto a mais por consulta. A latência não foi medida; para 1 a 3 alunos (DS-01) é considerada aceitável.
- O painel fica indisponível enquanto o `mcp-server` não está pronto (503 do `/progress`, como o `/chat`: RNF-10), em vez de seguir só com a `study-api` no ar.
- O ADR-0005 (aceito) cita a RL-04 como em aberto; esse trecho fica defasado e não é editado: este ADR registra a decisão.

### Riscos

- **A viabilidade de chamar uma tool MCP fora do laço do LLM com `langchain-mcp-adapters` não foi verificada**, porque não há código. Se não couber, o cliente MCP direto do SDK oficial é o plano alternativo; se nenhum couber, volta-se à D-20 com este ADR superado por outro.
- A latência extra pode pesar no painel, que se atualiza a cada resposta do agente (RF-20); mitigação: medir na Fase 3 e, se preciso, atualizar o painel de forma menos frequente.
- O retry de leitura do `mcp-server` (P-03) soma-se ao tempo do painel em caso de falha; o orçamento não foi recalculado.

## Links

- **Requisitos:** [RF-14, RF-20, RNF-05, RNF-07, RNF-10, P-03](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `agent-api` (endpoint `/progress`, cliente MCP), `mcp-server` (tool `get_progress`); issues #32 e #34; [contextos-delimitados.md](../dominio/contextos-delimitados.md#4-context-map) (RL-04 retirado)
- **ADRs relacionados:** [ADR-0002](0002-mcp-como-camada-de-tools.md), [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md); dúvidas [D-19](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) e [D-20](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
