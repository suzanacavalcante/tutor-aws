# ADR-0002: MCP como camada de tools entre o Tutor e a Study API

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** proposta da issue #7; o MCP já consta da stack decidida (RC-01); aceito pelo responsável em 2026-11-23
- **Aceite:** decidido pelo responsável em 2026-11-23: alternativa B (MCP com servidor separado) confirmada como está escrita.

## Contexto

O Tutor (LLM) precisa de ferramentas para listar tópicos, pedir questões, enviar respostas, iniciar e submeter simulados e consultar progresso (nove tools, RF-14). Há duas formas de expô-las: **function calling direto**, com funções Python dentro da `agent-api` chamando a Study API por HTTP, ou o **Model Context Protocol (MCP)**, com um servidor de tools separado (`mcp-server`, porta 8002, RC-06). O RC-01 já fixa o MCP (SDK oficial, FastMCP, `streamable-http`, `langchain-mcp-adapters`) e diz que trocar um item da stack exige ADR; a issue #7 pede registrar a escolha contra o function calling direto. A descrição de cada tool é lida pelo LLM e faz parte do contrato de segurança ([ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), issue #27). No Context Map, o `mcp-server` é a camada anticorrupção entre Conversa e Estudo (RL-03 em [contextos-delimitados.md](../dominio/contextos-delimitados.md#4-context-map)).

## Decisão

Adotamos o **MCP como a camada de tools**: o `mcp-server` expõe as nove tools sobre `streamable-http` e a `agent-api` as carrega como cliente. O `mcp-server` é o único ponto que traduz o contrato HTTP da Study API para tools (saída "exatamente o dict do client", erros como `dict` legível, sem stack trace; RF-14, FN-05) e o único que repete chamadas, só em leituras (P-03). Por quê: o protocolo é aberto e permite trocar o cliente (outro agente ou aplicação) sem reescrever as tools; separa o contrato que o LLM vê do contrato HTTP do Estudo; e o servidor de tools sobe e cai de forma independente (RNF-10).

## Alternativas consideradas

### Alternativa A: function calling direto na `agent-api`

- **Prós:** um serviço a menos (sem o `mcp-server`, sem o salto de rede MCP); código mais simples; a camada de tools e o grafo ficam no mesmo processo e no mesmo teste.
- **Contras:** as tools ficam acopladas ao framework do agente e à `agent-api`; sem o servidor separado, a camada anticorrupção vira código interno da Conversa e some o ponto único que traduz erro e `user_id`; perde o aprendizado do MCP, que é objetivo de portfólio (RNF-27); a troca de cliente exige reescrever as tools.

### Alternativa B: MCP com servidor separado (adotada)

- **Prós:** ver Decisão. Protocolo aberto com SDK oficial; testável de forma isolada com um cliente MCP de teste (critério da #27); o `user_id` e a tradução de erro ficam num único lugar (FN-04, FN-05).
- **Contras:** ver consequências negativas.

### Alternativa C: gerar as tools a partir da especificação OpenAPI da Study API

- **Prós:** menos código escrito à mão; as tools acompanham a API.
- **Contras:** as descrições "use SEMPRE... NUNCA invente..." e a política de erro são decisão de segurança que não vem do OpenAPI; schemas gerados poderiam expor campo novo sem passar por revisão (RNF-01). Não foi avaliada ferramenta concreta (não verificado).

## Consequências

### Positivas

- Um contrato de tools estável e testável, separado do contrato HTTP (CT-02 e CT-01 em [contextos-delimitados.md](../dominio/contextos-delimitados.md#5-modelo-publicado-contratos)).
- O Tutor sobe sem bloquear se o `mcp-server` ainda não está de pé (`tools_loaded` em `/health`, RNF-10, RNF-19).
- O transporte `streamable-http` é um dos dois transportes padrão do MCP (junto com `stdio`) e substitui o antigo transporte HTTP+SSE definido na versão 2024-11-05 do protocolo (especificação 2025-06-18, consulta de 2026-11-22; pode haver versão mais nova, não verificado).

### Negativas

- **Mais um serviço e um salto de rede por chamada de tool** (agent-api, mcp-server, study-api): latência (cada ida e volta de até 0,5 s, RNF-14, P-02) e mais uma peça a subir e observar (custo 1 e 2 da seção 9.2 de [contextos-delimitados.md](../dominio/contextos-delimitados.md#92-custos)).
- **Contratos duplicados:** a Study API, o `mcp-server` e o cliente descrevem o mesmo vocabulário; a deriva é pega por testes de contrato (F2-03, #28).
- **Segurança do transporte HTTP:** a especificação exige validar o cabeçalho `Origin` e recomenda ouvir só em `127.0.0.1` e autenticar; no compose o `mcp-server` fica na rede interna (RNF-07), mas o MVP não tem autenticação (RC-07). Tratar no threat model (#9).
- **Dependência de um SDK em evolução:** a página do SDK Python (consulta de 2026-11-22) mostra o servidor como `MCPServer` e cita um guia de migração para a v2; a relação com o `FastMCP` do RC-01 e a versão a fixar **não foram verificadas** (a conferir na issue #27).
- A qualidade das chamadas depende da **descrição da tool**, que é texto lido pelo modelo e portanto mitigação, não garantia.
- Só o `mcp-server` repete chamadas e só leituras (P-03): a lógica de retry fica fora da `agent-api`, o que obriga a documentar o comportamento em dois lugares.

### Riscos

- **Tools não carregadas** no início: 503 claro em `/chat` (RNF-10). Mitigação: retry com backoff.
- **Mudança incompatível do SDK ou do protocolo:** fixar versões e cobrir com teste de contrato (RNF-23 audita dependências).

## Links

- **Requisitos:** [RC-01, RF-14, RNF-05, RNF-07, RNF-10, RNF-19, P-03](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `mcp-server`, `agent-api` (`tools.py`); [contextos-delimitados.md](../dominio/contextos-delimitados.md#4-context-map) (RL-02, RL-03); [system-design.md](../arquitetura/system-design.md#5-falhas-e-degradação)
- **ADRs relacionados:** [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md) (o MCP sustenta a separação Conversa e Integração), [ADR-0008](0008-estilo-interno-clean-hexagonal.md); dúvida [D-20](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) (progresso fora da camada anticorrupção)
