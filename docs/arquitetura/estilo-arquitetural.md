# Estilo arquitetural dos serviços

Propósito: escolher e justificar a estrutura interna dos quatro serviços (três em Python e o frontend), comparando Hexagonal, Onion, Clean e Vertical Slice. Responde à issue #5 (F0.5-05). A decisão está registrada no [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md). Serviços e fronteiras vêm de [contextos-delimitados.md](../dominio/contextos-delimitados.md); requisitos, de [requisitos.md](../requisitos.md).

Estado: **decidido por quem responde pelo projeto em 2026-11-23** (ADR-0008 aceito, alternativa C: Clean/Hexagonal em todos os serviços; a issue #5 havia proposto Clean só na study-api). O que ficou sem definição (camadas do frontend, lugar dos frameworks, camadas vazias) foi decidido na [D-38](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto), e a verificação por serviço na D-24: "Decidido pelo Tech Lead por delegação em 2026-11-25 e aprovado por quem responde pelo projeto em 2026-11-25." A D-38 foi confirmada por quem responde pelo projeto em 2026-11-25 ("aceito"). Fatos sobre a origem dos estilos (autores e anos) conferidos em fonte online na revisão do tech lead: Hexagonal (Cockburn, 2005), Onion (Palermo, 2008), Clean (Martin, 2012) e Vertical Slice (Bogard, 2018, [post original](https://www.jimmybogard.com/vertical-slice-architecture/)).

## 1. Resumo da decisão

| Serviço | Contexto | Estilo | Por quê (uma linha) |
|---|---|---|---|
| study-api | Estudo (BC-01) | **Clean/Hexagonal em 4 pastas**: `domain`, `application`, `infrastructure`, `api` | Tem as regras de negócio e a regra de ouro (RC-04, RNF-01, RNF-15, RC-05) |
| agent-api | Conversa (BC-02) | **As mesmas 4 pastas** | Sem agregado de domínio ([contextos-delimitados.md, seção 2, item 3](../dominio/contextos-delimitados.md#2-como-os-contextos-foram-confirmados)), mas com regras próprias: guardas de ação (ADR-0013), política da memória curta (RF-17, RNF-24) e orquestração do turno; bordas trocáveis (Redis, Mem0, LLM, MCP) |
| mcp-server | Integração (BC-03) | **As mesmas 4 pastas** | Sem estado nem agregado (PD-15), mas com regras técnicas próprias: tradução de erro (FN-05), repetição só em leituras (P-03) e identidade (FN-04) |
| frontend | Apresentação (BC-04) | **As mesmas 4 pastas, adaptadas ao Next.js (D-38)** | Só exibe e repassa (PD-15), mas tem regras de interface (estado do navegador, aviso de estimativa) e uma borda (rotas de proxy) |

## 2. Os quatro estilos

| | Hexagonal (Ports & Adapters) | Onion | Clean | Vertical Slice |
|---|---|---|---|---|
| **Origem** | Alistair Cockburn, 2005 | Jeffrey Palermo, 2008 | Robert C. Martin, 2012 | Jimmy Bogard, 2018 |
| **Ideia central** | O núcleo fala com o mundo só por **portas**; **adaptadores** conectam UI, banco e serviços | Modelo de domínio no centro; tudo depende dele, em círculos concêntricos | Regra de dependência: o código-fonte aponta só para dentro; casos de uso no centro | Organizar por **funcionalidade** (fatia vertical), não por camada técnica |
| **Princípios** | Isolar o núcleo; inversão de dependência (portas como interfaces); simetria entre entrada e saída | Domínio sem dependência de infraestrutura; inversão de dependência | Regra de dependência; casos de uso como unidade; frameworks são detalhe | Coesão por funcionalidade; acoplar dentro da fatia, desacoplar entre fatias |
| **Camadas ou partes** | Núcleo (domínio + aplicação), portas, adaptadores *driving* (entrada) e *driven* (saída) | Modelo de domínio, serviços de domínio, serviços de aplicação, infraestrutura e UI | Entidades, casos de uso, adaptadores de interface, frameworks e drivers | Uma pasta por funcionalidade, com tudo dela (rota, lógica, acesso a dados) |
| **Vantagens** | Testa o núcleo com fakes das portas; troca de borda sem tocar o núcleo | Domínio protegido e testável | Casos de uso explícitos e nomeados; dependência verificável | Pouca cerimônia; mudar uma funcionalidade toca poucos lugares |
| **Limitações** | Não prescreve a organização interna do núcleo; risco de uma porta por tudo | Camadas de nomes parecidos com Clean; pouca prescrição de como organizar casos de uso | Mais classes e mapeamentos (entidade, modelo ORM, schema); cerimônia excessiva em CRUD | Sem regra de dependência embutida: a regra de negócio pode duplicar entre fatias ou vazar para o framework |
| **Custo de adoção** (1 pessoa) | Médio: definir portas e a composição | Médio | Médio a alto: mais pastas e mapeamentos | Baixo no início; sobe quando as fatias passam a compartilhar regra |

Hexagonal, Onion e Clean são variações da mesma ideia (dependência apontando para o domínio); as diferenças são de vocabulário e de quanto prescrevem. Vertical Slice responde a outra pergunta (como agrupar o código) e é **combinável** com os demais.

## 3. Critérios de decisão

Os critérios saem dos RNFs e dos trade-offs já registrados (T-05 em [requisitos.md](../requisitos.md)). A avaliação é qualitativa (alto, médio, baixo); **não há pesos nem notas numéricas**, porque seriam precisão inventada.

| ID | Critério | Origem | Hexagonal | Onion | Clean | Vertical Slice |
|---|---|---|---|---|---|---|
| CR-01 | Regras puras testáveis sem framework, banco nem rede | RNF-15, RNF-16, RNF-17 | alto | alto | alto | médio (depende de disciplina) |
| CR-02 | Domínio proibido de importar `fastapi` e `sqlalchemy`, **verificável por script** | RNF-15, RNF-22 | alto | alto | alto | baixo (não há camada a verificar) |
| CR-03 | Borda trocável e fake em teste (Redis, Mem0, banco) | RNF-08, RNF-17, RNF-22 | alto | médio | alto | baixo |
| CR-04 | Fronteira de transação explícita (`Attempt` + `ReviewState` atômicos) | RNF-06 | médio (a camada de aplicação cuida) | médio | alto (caso de uso é a unidade) | alto (a fatia é a unidade) |
| CR-05 | Schema público separado da entidade com `correct_keys` (anti-vazamento estrutural) | RNF-01 | alto | médio | alto | médio |
| CR-06 | Simplicidade e custo para equipe de uma pessoa | T-05, issue #5 | médio | médio | baixo a médio | alto |
| CR-07 | Manutenibilidade e navegabilidade (achar onde mudar e mudar sem efeito colateral) | RNF-22 | médio | médio | médio (alto com casos de uso nomeados) | alto |

Leitura: Vertical Slice vence em simplicidade e manutenibilidade, mas perde onde o projeto tem **requisitos verificáveis de dependência** (CR-02, CR-03, CR-05). Hexagonal e Clean empatam no essencial; Onion fica um nível abaixo em CR-03 e CR-05 (menos prescrição de portas e de schema); a escolha é de vocabulário e de custo.

## 4. Decisão

### 4.1 study-api: Clean/Hexagonal pragmático

Adota-se o **núcleo do Clean** (regra de dependência e casos de uso) com o **vocabulário do Hexagonal** (portas na aplicação, adaptadores na borda), em quatro pastas, as mesmas da proposta da issue #5 e da F1-02 (#12):

| Pasta | Papel | Equivale a |
|---|---|---|
| `domain` | Entidades e regras puras (`rules.py`), `exam_spec.py`, erros de domínio | Entidades (Clean); núcleo (Hexagonal) |
| `application` | Casos de uso e **portas** (repositórios, unidade de trabalho, relógio) | Casos de uso (Clean); portas (Hexagonal) |
| `infrastructure` | Adaptadores *driven*: SQLAlchemy, repositórios, seed, relógio | Frameworks e drivers; adaptadores de saída |
| `api` | Adaptadores *driving*: routers FastAPI, schemas Pydantic, dependências | Adaptadores de interface; adaptadores de entrada |

Dentro de `application`, **um arquivo por caso de uso** (empréstimo do Vertical Slice, sem adotá-lo por inteiro): ajuda a navegar (CR-07) e a achar a fronteira de transação (CR-04).

Por que não Vertical Slice puro: a study-api concentra as regras da regra de ouro e o RNF-15 exige provar que o domínio não importa o framework; sem camadas não há o que verificar (CR-02). Por que não Onion: tem o mesmo efeito do Clean com mais camadas nominais (serviços de domínio e de aplicação) do que o projeto precisa.

### 4.2 Demais serviços

Decisão de quem responde pelo projeto (2026-11-23): **as mesmas quatro pastas e a mesma regra de dependência** também na agent-api, no mcp-server e no frontend, **aceitando camadas vazias**. "Sem agregado" (PD-15) não é "sem regra": o que segue abaixo são regras e bordas **próprias de cada serviço**, que não são as regras do domínio do estudo. O conteúdo de cada camada foi decidido por delegação em 2026-11-25 e confirmado por quem responde pelo projeto em 2026-11-25 (D-38). Camadas vazias são criadas **sob demanda**.

| Serviço | `domain` (regras puras) | `application` (casos de uso e portas) | `infrastructure` (adaptadores de saída) | `api` (adaptadores de entrada) |
|---|---|---|---|---|
| agent-api | Estado da conversa e regras puras da guarda: política da memória curta (janela e TTL, RF-17), `tools_used` derivado dos `ToolMessage` (RF-15), o parser da resposta do aluno e as guardas A1 e A2 (D-27, ADR-0013) | Caso de uso do turno de chat; portas `ShortMemory`, `LongMemory`, `LLMProvider` (3ª porta, D-27) e a das tools; o system prompt do Tutor; o grafo do LangGraph (`recall`, `agent` com o nó de guarda no seu ciclo, `remember`): exceção documentada, `application` pode importar o LangGraph (D-38) | Cliente MCP, Redis, Mem0, provedores de LLM, carga das tools MCP com retry (RNF-10) e handler do Langfuse | FastAPI: rotas `/chat`, `/history`, `/progress`, `/health` e schemas |
| mcp-server | Tipos de erro (D-38): tradução de erro em `dict` legível sem URL nem stack (FN-05); política de repetição só em leitura (P-03); validação de presença e formato do `user_id` (a sobrescrita fica na guarda da agent-api: D-27) | Casos de uso finos, um por tool (10, RF-14), sobre uma porta do cliente da Study API | Cliente `httpx` da Study API (único módulo que usa `httpx`) | Tools do FastMCP (`streamable-http`), registro e descrições, `/health` |
| frontend (D-38) | `lib/`: tipos e validações (estado do navegador: `user_id`, `thread_id`, "nova conversa"; exibição do aviso de estimativa, FN-08) | Casos de uso da tela (enviar mensagem, carregar progresso, nova conversa), sob demanda | Cliente das rotas de proxy e armazenamento no navegador, sob demanda | `app/` (páginas e route handlers `api/chat` e `api/progress`, RNF-07) e componentes: são a camada `api`/interface |

Como a [D-38](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) encaixou os frameworks que atravessam camadas: o LangGraph fica em `application` da agent-api (exceção documentada à regra 2); o FastMCP, em `api` do mcp-server; o Next, em `app/` (camada `api`) do frontend.

## 5. Estrutura de pastas final

### 5.1 study-api

```text
study-api/
├── app/
│   ├── main.py                  # cria o FastAPI e monta as dependências (raiz de composição)
│   ├── config.py                # pydantic-settings (RNF-21)
│   ├── domain/                  # só biblioteca padrão
│   │   ├── entities.py          # User, Question, Attempt, ReviewState, MockExam
│   │   ├── rules.py             # funções puras; `now` e `seed` por parâmetro (RNF-15)
│   │   ├── exam_spec.py         # valores do exame, único lugar (RNF-21)
│   │   └── errors.py            # erros de domínio (não são HTTP)
│   ├── application/             # depende só de domain
│   │   ├── ports.py             # Protocols: repositórios, UnitOfWork, Clock
│   │   └── use_cases/           # um arquivo por caso de uso (cadastrar aluno, próximas questões, responder, simulado, progresso, fila de revisão, tópicos)
│   ├── infrastructure/          # implementa as portas; depende de application e domain
│   │   ├── db.py                # engine e sessão SQLAlchemy 2
│   │   ├── models.py            # modelos ORM (separados das entidades)
│   │   ├── repositories.py      # adaptadores dos repositórios
│   │   ├── unit_of_work.py      # transação atômica (RNF-06)
│   │   ├── clock.py
│   │   └── seed.py              # carrega seed/questions.json (RNF-22)
│   └── api/                     # adaptadores de entrada; depende de application
│       ├── routers/
│       ├── schemas.py           # schemas públicos, sem campos proibidos (RNF-01)
│       ├── dependencies.py      # liga casos de uso aos adaptadores (raiz de composição)
│       └── errors.py            # erro de domínio -> 404, 409, 422 (RF-13)
├── seed/questions.json
└── tests/
    ├── unit/                    # domain (sem fakes) e application (com fakes das portas)
    ├── integration/             # infrastructure e api (SQLite em memória)
    └── architecture/            # fitness functions (F1-14)
```

### 5.2 agent-api

```text
agent-api/
├── app/
│   ├── main.py                  # FastAPI e composição (escolhe adaptadores reais ou fakes)
│   ├── config.py
│   ├── domain/                  # só biblioteca padrão
│   │   ├── memory_policy.py     # janela e TTL (RF-17, RNF-24)
│   │   └── guards.py            # guardas A1 e A2 e parser da resposta do aluno (D-27, ADR-0013)
│   ├── application/             # depende só de domain
│   │   ├── ports.py             # ShortMemory, LongMemory, LLMProvider (D-27) e a porta das tools
│   │   ├── prompts.py           # system prompt do Tutor
│   │   ├── graph.py             # LangGraph: recall -> agent (guarda no ciclo) -> remember (exceção da D-38)
│   │   └── use_cases/           # turno de chat, histórico, progresso, envio do simulado (ADR-0014)
│   ├── infrastructure/          # implementa as portas
│   │   ├── redis_memory.py, mem0_memory.py   # falha vira log (RNF-08)
│   │   ├── llm.py               # adaptadores dos provedores de LLM (D-25, D-34)
│   │   ├── mcp_tools.py         # cliente MCP: carga das tools com retry e backoff (RNF-10)
│   │   └── observability.py     # handler do Langfuse, condicional às chaves
│   └── api/
│       ├── routes.py            # /chat, /history, /progress, /health
│       └── schemas.py
└── tests/                       # tudo com fakes (RNF-17)
```

### 5.3 mcp-server

```text
mcp-server/
├── app/
│   ├── main.py                  # composição
│   ├── config.py                # STUDY_API_URL, timeouts, retries, porta
│   ├── domain/                  # tipos de erro, política de repetição, validação de identidade (D-38)
│   ├── application/             # casos de uso finos, um por tool (11), sobre a porta do cliente da Study API
│   ├── infrastructure/
│   │   └── study_api_client.py  # único módulo que usa httpx; erros viram dict (F2-01)
│   └── api/
│       └── server.py            # FastMCP e as 11 tools; saída = dict do client (F2-02)
└── tests/
```

### 5.4 frontend

Conforme a [D-38](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) (o App Router já impõe `app/`; camadas criadas sob demanda):

```text
frontend/
├── app/                         # camada api: App Router, página e rotas de proxy (adaptadores de entrada)
│   ├── page.tsx                 # chat e painel de progresso
│   └── api/{chat,progress}/route.ts   # únicas rotas que falam com a agent-api (RNF-07)
├── components/                  # camada api: UI
├── lib/                         # camada domain: tipos e validações
├── application/                 # casos de uso da tela (sob demanda)
└── infrastructure/              # cliente das rotas de proxy; armazenamento no navegador (sob demanda)
```

Os nomes de arquivo são a **forma-alvo**; o LLD de cada serviço pode dividir ou unir módulos sem mudar a regra de dependência. A raiz do repositório (onde ficam as pastas dos serviços) é decisão da F1-02.

## 6. Regra de dependência

**Regra:** as dependências de código apontam para dentro, **nos quatro serviços** (decisão de 2026-11-23, ADR-0008).

```mermaid
flowchart LR
    api[api] --> application[application]
    infrastructure[infrastructure] --> application
    application --> domain[domain]
    api --> domain
    infrastructure --> domain
    main[main.py] -.->|compõe| api
    main -.->|compõe| infrastructure
```

| Regra | Pode importar | Não pode importar |
|---|---|---|
| 1. `domain` | biblioteca padrão (`dataclasses`) e o próprio `domain` | na study-api: `fastapi`, `sqlalchemy`, `pydantic`, `application`, `infrastructure`, `api` (D-23: o `pydantic` fica em `api` e, se necessário, em `application`) |
| 2. `application` | `domain` e a biblioteca padrão (e o `pydantic`, se necessário: D-23) | na study-api: `fastapi`, `sqlalchemy`, `infrastructure`, `api` |
| 3. `infrastructure` e `api` | `application` e `domain` | um ao outro. Exceção: a raiz de composição (`main.py` e `api/dependencies.py`) importa `infrastructure` para ligar as portas |
| 4. Os outros três serviços (agent-api, mcp-server, frontend) | as mesmas regras 1 a 3, com as pastas de cada um | no `domain`, as bibliotecas de borda e o framework do serviço (agent-api: `fastapi`, `redis`, `mem0`, `langgraph`, `httpx`; mcp-server: `mcp`, `httpx`; frontend: `react`, `next`). Exceção documentada: `application` da agent-api pode importar o LangGraph ([D-38](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)); verificação por script na [D-24](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) |

**Como será verificada (D-24, por delegação em 2026-11-25):** na study-api, a fitness function da F1-14 (#24) analisa os imports com `ast` e verifica as regras 1 a 3 (RNF-15, RNF-22); na agent-api e no mcp-server, um teste de imports por `ast` dentro das próprias suítes (#35 e #28); no frontend, a regra `no-restricted-imports` do ESLint (#42, implementada, com as raízes de composição do [ADR-0019](../adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md)). Sem issues novas. Situação: a F1-14 (#24) já verifica as regras 1 a 3 na study-api em `study-api/tests/architecture/test_dependencies.py`; a regra 4 e os demais serviços (#28, #35 e #42) seguem pendentes. Complementos já previstos: `rules.py` sem `datetime.now()` nem `random` global; todo endpoint com `response_model` (RF-13). Onde a verificação automática ainda não existe (regra 4 e os outros serviços), a regra vale por revisão de PR.

## 7. Princípios aplicados

| Princípio | Onde aparece |
|---|---|
| **Separação de responsabilidades (SoC)** | Quatro pastas em cada serviço (exemplo da study-api): regra (`domain`), orquestração (`application`), tecnologia (`infrastructure`), protocolo HTTP (`api`). Entre serviços, a fronteira dos contextos ([seção 4 do Context Map](../dominio/contextos-delimitados.md#4-context-map)) |
| **Inversão de dependência (DIP)** | `application` define as portas e `infrastructure` as implementa; a agent-api depende de `ShortMemory` e `LongMemory`, não de Redis nem de Mem0 |
| **S, responsabilidade única** | Um caso de uso por arquivo; `rules.py` só tem regra; `study_api_client.py` só fala HTTP |
| **O, aberto/fechado** | Trocar Mem0 por outra memória é um adaptador novo (RNF-22); questão nova entra pelo `seed/questions.json`, sem mudar código |
| **L, substituição de Liskov** | O fake em memória e o adaptador real cumprem o mesmo contrato da porta; o mesmo teste de contrato pode rodar nos dois |
| **I, segregação de interfaces** | Portas pequenas e por papel (repositório por agregado, `Clock`, `UnitOfWork`), sem um "repositório geral" |
| **D, inversão de dependência** | Mesmo item do DIP acima |

## 8. O que NÃO será adotado

| Não adotar | Motivo |
|---|---|
| Vertical Slice puro na study-api | Sem camadas, a regra de dependência não é verificável (CR-02); só se empresta "um arquivo por caso de uso" |
| Um pacote ou distribuição por camada | Cerimônia de empacotamento sem ganho para uma pessoa; a fronteira é a pasta, checada por `ast` |
| Interface (porta) para tudo | Só onde há borda externa ou regra de negócio (T-05). Funções puras e módulos internos não ganham interface |
| Repositório genérico e *mediator*/barramento de comandos | Abstrai pouco e esconde o fluxo; o caso de uso é chamado diretamente |
| CQRS e barramento de eventos | Os eventos são conceituais (PD-02, D-16); consultas de progresso são SQL direto (RNF-13) |
| Contêiner de injeção de dependência | O `Depends` do FastAPI e uma raiz de composição simples bastam |
| DDD tático completo (fábricas, objetos de valor para tudo, serviços de domínio por padrão) | Os agregados são cinco e pequenos ([agregados-e-invariantes.md](../dominio/agregados-e-invariantes.md)); só entra o que uma regra exigir |
| Apresentadores e portas de saída por caso de uso (Clean ortodoxo) | O retorno do caso de uso é um objeto simples; o router o converte em schema |
| Clean/Hexagonal só na study-api, com estrutura enxuta nos demais | Era a proposta da issue #5; o responsável decidiu em 2026-11-23 pela estrutura completa em todos os serviços (ADR-0008, alternativa C), aceitando camadas vazias |
| Mapeamento entre entidade, ORM e schema em cada salto | Só dois mapeamentos, ambos com motivo: ORM <-> entidade (RNF-15) e entidade -> schema (RNF-01) |

**Custo assumido:** camadas vazias e mais arquivos nos serviços com pouca regra (T-05, D-38); o mapeamento ORM <-> entidade duplica campos nos cinco agregados. É o preço de manter o domínio sem SQLAlchemy (RNF-15); se virar incômodo, registra-se em [debito-tecnico.md](../debito-tecnico.md) em vez de afrouxar a regra.

## 9. Rastreabilidade

| Item | Origem |
|---|---|
| Os quatro serviços em Clean/Hexagonal | RC-05, RNF-22 (revisados na D-39) |
| Domínio sem `fastapi` e `sqlalchemy`; fitness function | RNF-15; F1-14 (#24) |
| Estrutura de pastas da study-api | F1-02 (#12) |
| Portas `ShortMemory` e `LongMemory` | T-05; F3-01 (#29), F3-02 (#30); RNF-08, RNF-11 |
| Estrutura do mcp-server | F2-01 (#26), F2-02 (#27), F2-03 (#28); D-38, D-24 |
| Estrutura da agent-api e do frontend | F3-05 (#33), F3-06 (#34), F3-07 (#35), F5-01 (#39), F5-04 (#42); D-38, D-24, D-27 |
| ADR | [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md) (número reservado pela #7; ver o ADR); [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) (guarda e `LLMProvider`) |
| Dúvidas | [D-23, D-24, D-38 e D-39](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) |

A linha do [DAS](../das.md) (requisito, ADR, componente, teste) para RNF-15 e RNF-22 será preenchida na issue #10, que cria a matriz.
