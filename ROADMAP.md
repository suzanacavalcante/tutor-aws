# Roadmap: Tutor AWS

Cada fase termina com testes executados e o resultado mostrado antes da próxima. Nenhuma fase começa sem aprovação.

Este projeto aplica conhecimentos da pós-graduação em Arquitetura de Software (FIAP):

| Matéria | Onde aparece |
|---|---|
| Arquitetura de Software | Clean/Hexagonal na study-api, C4, RF/RNF, RFC e ADR, gestão de débito técnico |
| Documentação de Arquiteturas de Soluções | HLD, LLD, C4, ADRs, DAS (Design Approval Sheet) |
| DDD | Domain Storytelling, Event Storming, Bounded Contexts, linguagem ubíqua, DoR e DoD |
| Qualidade de Software | TDD, testes unitários com mock, integração, E2E com BDD |
| Desenvolvimento Seguro | Threat model com OWASP Top 10, análise estática, auditoria de dependências |

Documentação em português, na pasta `docs/`.

## Definition of Ready (DoR) comum a todas as fases
- Fase anterior concluída e aprovada.
- Requisitos da fase rastreados em `docs/requisitos.md`.
- Decisões pendentes da fase identificadas (viram ADR).

## Definition of Done (DoD) comum a todas as fases
- Testes da fase passando, com a saída mostrada.
- Lint e análise estática limpos (`ruff`, `bandit`, quando aplicável).
- ADRs e LLD do serviço escritos.
- DAS atualizado (rastreabilidade requisito → ADR → componente → teste).
- Itens não testáveis no ambiente listados, com instrução de validação.
- Commit feito.

## Fase 0: Fundação (concluída)
- [x] Repositório privado `tutor-aws` criado, com `.gitignore` e README provisório.

## Fase 0.5: Arquitetura e Domínio (antes de qualquer código)
- [x] **Estrutura `docs/`** (`requisitos.md`, `hld.md`, `lld/`, `adr/`, `rfc/`, `das.md`, `debito-tecnico.md`, `dominio/`) (#1).
- [x] **Requisitos** funcionais e não funcionais (desempenho, disponibilidade, segurança, testabilidade, observabilidade, custo), com cenários de qualidade mensuráveis (#2).
- [x] **DDD** (#3 e #4):
  - Domain Storytelling de uma sessão de estudo.
  - Event Storming simplificado (eventos como `QuestaoRespondida`, `SimuladoFinalizado`, `RevisaoAgendada`).
  - Bounded Contexts: *Estudo* (study-api), *Conversa* (agent-api), *Integração* (mcp-server, como camada anticorrupção) e *Apresentação* (frontend), conforme a issue #4 ([contextos delimitados](docs/dominio/contextos-delimitados.md)).
  - Glossário da linguagem ubíqua.
- [x] **Estilo arquitetural:** tabela comparando Hexagonal, Onion, Clean e Vertical Slice, com a escolha justificada (#5, ADR-0008).
- [x] **HLD** com C4 níveis 1 (Contexto) e 2 (Contêineres), em Mermaid (#6).
- [x] **ADRs iniciais:** MCP, Redis para memória curta, Mem0 para memória longa, serviços separados, Langfuse, correção fora do LLM (#7; índice em [docs/README.md](docs/README.md)).
- [x] **RFC** "LLM como componente não confiável: correção e gabarito fora do modelo" (#8; registro da decisão no ADR-0013).
- [x] **Threat model inicial** (OWASP Top 10 + ameaças de LLM: prompt injection, vazamento de gabarito, abuso de tools) (#9).
- [x] **System design:** fluxos, falhas, latência, consistência e capacidade (#63).
- [x] **Cloud AWS:** provedor e IaC (ADR-0011), mapa de serviços e custo estimado (#64, [cloud-aws.md](docs/arquitetura/cloud-aws.md)).
- [x] **Requisito** das questões não pontuadas no simulado completo (65 = 50 + 15): RN-10, RF-31 (recusa explicada quando o banco não basta), D-57, D-58 e ADR-0009 aceito (#73).
- [x] **Banco de questões que cresce com qualidade:** aviso de repetidas, relatório do banco, reporte de questão, revisão das fontes e rascunhos por LLM com revisão humana: RF-32 a RF-36, RN-11, RN-12, D-59 a D-64 e ADR-0015 aceito (#80).
- [x] **DAS** inicial com a matriz de rastreabilidade (#10); a fase foi aprovada por quem responde pelo projeto em 2026-11-26 ([seção 7 do DAS](docs/das.md#7-aprovação-por-fase)).

As dúvidas e decisões citadas como D-NN estão em [duvidas-em-aberto.md](docs/dominio/duvidas-em-aberto.md).

**Entrega:** documentos revisados e aprovados por você antes do primeiro código.

## Fase 1: study-api (porta 8001)
Arquitetura Clean/Hexagonal: `domain` (regras puras), `application` (casos de uso), `infrastructure` (SQLAlchemy, HTTP).

**Status (2026-12-02):** implementada (PRs #88 a #103 no `main`); 556 testes passando e 10 de PostgreSQL pulados no SQLite (566 com PostgreSQL; medido após a #85; eram 510 no fechamento de 2026-12-02 e 513/521 após a #76), cobertura de 96% medida no fechamento (97% com ramos no SQLite após a #85) (ver [LLD, seção 9](docs/lld/study-api.md#9-fechamento-da-fase-1-cobertura-e-análise-estática-issue-25)). **Fechamento pendente da aprovação de quem responde pelo projeto**; o item 1.5 segue aberto só na revisão factual humana das 130 questões (lote 2, #76, entregue no seed). Como rodar: [README da study-api](study-api/README.md).

- [x] **1.1 Verificação do exame** (#11, conferido em 2026-11-27: CLF-C02 segue vigente, guia v1.3). Pesquisar no guia oficial a versão vigente (CLF-C02 ou sucessor), os domínios, os pesos, o nº de questões, a duração e a nota de aprovação. Se a versão mudou, o usuário decide. Os valores vão para `exam_spec.py`.
- [x] **1.2 Esqueleto** (#12). `config.py`, `db.py` e `main.py` com `/health`, mais `Dockerfile` e dependências.
- [x] **1.3 Modelos e schemas** (#13 e #14). `User`, `Question`, `Attempt`, `ReviewState`, `MockExam` (`mock_exam_items` com `scored`), `ServedQuestion` com SQLAlchemy 2, repositórios e `UnitOfWork` (#13); schemas Pydantic públicos anti-vazamento com `Literal` e tratamento padronizado de erros (#14).
- [x] **1.4 `rules.py` (funções puras, TDD: teste primeiro)** (#15, #16 e #17 — 100% cobertura de ramos).
  - [x] `pick_next_questions` (#15, TDD, 100% cobertura de ramos)
  - [x] `update_leitner` e `next_due` (#16, TDD, 100% cobertura de ramos)
  - [x] `mock_exam_composition` e `select_mock_exam_items` (maior resto; no completo, 50 pontuadas e 15 não pontuadas, ambas pelos pesos: D-57; #17)
  - [x] `grade` (inclui multi-select; #17)
  - [x] `score_exam`, faixas por domínio, ponto fraco e limiar de repetidas (no completo, só sobre as 50 pontuadas: RN-10, ADR-0009; #17)
  - [x] `readiness` (#17)
- [ ] **1.5 Seed.** Lote 1 (#18) entregue: 65 questões originais em `seed/questions.json` (16, 19, 22 e 8 por domínio, 19 tópicos) + carregador idempotente no startup com log de cobertura e bloqueio de rascunhos (`INV-74`). Lote 2 (#76) entregue: 130 questões originais (`bank_version` 2.0.0; 32, 38, 44 e 16 por domínio, D-58). Segue aberta a **revisão factual das 130 questões por quem responde pelo projeto** (ADR-0015, RN-11; depende de aprovação).
- [x] **1.6 Endpoints.** Usuários (cadastro, consulta e alteração, D-47), tópicos, `questions/next`, `answers`, `review-queue`, simulados (criar e submeter, com `user_id` na rota: D-10; o completo recusado por falta de questões responde 409 com o motivo, os domínios e quantas faltam: RF-31) e `progress`, e `POST /users/{id}/question-reports` (reporte de questão: RF-35, D-61, #86; 409 se repetido, 422 se a questão não foi servida ao aluno). Erros 404, 422 e 409 tratados.
- [x] **1.7 Testes.**
  - Unitários das regras.
  - Integração da API com o banco.
  - Validação do seed: ids únicos, domínios válidos, `correct_keys` dentro das opções, `why_wrong` cobrindo as erradas, distribuição próxima dos pesos e mínimo por domínio (falha abaixo de 16, 19, 22 e 8; avisa abaixo de 32, 38, 44 e 16: D-58, #23).
  - Anti-vazamento: varredura do JSON bruto de `questions/next`, `review-queue` e da criação de simulado (RNF-01); o marcador de questão não pontuada também não aparece na criação de simulado nem no `progress` (RN-10, INV-69).
  - **Fitness functions (teste de arquitetura):** o domínio não importa FastAPI nem SQLAlchemy, e os schemas públicos nunca contêm `correct_keys`.
- [x] **1.8 Docs:** [README da study-api](study-api/README.md) (instalação, configuração, endpoints, testes), LLD da study-api (fechado na #25), [ADR-0016](docs/adr/0016-consistencia-e-concorrencia-na-study-api.md) e DAS atualizado. A **aprovação do fechamento da Fase 1** é de quem responde pelo projeto e segue pendente. Fora do escopo da Fase 1: p95 < 300 ms sob carga (RNF-13, QA-09, não medido) e CI com Postgres (ver [débito técnico](docs/debito-tecnico.md)).

**Entrega:** resultado do `pytest`. O usuário revisa as questões do seed.

## Fase 2: mcp-server (porta 8002)
- [ ] `client.py`: cliente HTTP da Study API, com timeout e retry. Erros HTTP e API fora do ar viram `dict` legível.
- [ ] `server.py`: FastMCP com streamable-http e as **11 tools** do RF-14 (`create_user`, `update_user`, `get_user_profile`, `list_topics`, `next_questions`, `submit_answer`, `start_mock_exam`, `submit_mock_exam`, `get_review_queue`, `get_progress`, `report_question` pela #86/D-61). As descrições têm os avisos "use SEMPRE… NUNCA invente…".
- [ ] Testes com a Study API mockada: sucesso, 404/409 e API fora do ar.
- [ ] LLD, ADRs e DAS atualizados.

## Fase 3: agent-api (porta 8000)

**Status (2026-12-08):** implementada, aguardando aprovação de quem responde pelo projeto (#35 no PR #119). As premissas das seções 7.4 e 8.4 do [LLD](docs/lld/agent-api.md) não estão aprovadas; latência e infraestrutura real não foram medidas nem testadas.

- [ ] `memory_short.py`: Redis, lista por `thread_id`, janela de N mensagens e TTL.
- [ ] Rascunho do simulado no Redis, gravado pelo código a partir das mensagens do aluno, e envio do simulado pela `agent-api` fora do laço do LLM: manual, a pedido do aluno, e automático por tarefa periódica ao fim do prazo (ADR-0013, ADR-0014, D-48, D-49).
- [ ] `memory_long.py`: Mem0 (pgvector no banco `memory`, D-21; fastembed; LLM do provedor do projeto, D-25) atrás de uma interface (port), com degradação graciosa.
- [ ] `observability.py`: Langfuse v2 só se as chaves existirem, com `session_id` e `user_id`.
- [ ] `tools.py`: carga das tools MCP com retry no startup.
- [ ] `graph.py`: LangGraph com `recall` → `agent` (ReAct) → `remember` e o system prompt em português com as regras. Guardas de ação em código (ADR-0013): A1, tools expostas conforme o estado; A2, nó de guarda para `submit_answer` dentro do ciclo do `agent`. A A3 (resposta avulsa só com questão servida e aberta; senão 409) fica na study-api (D-26).
- [ ] `main.py`: `/chat`, `/history/{thread_id}` (só eval e diagnóstico, com o `user_id` dono do `thread_id`: D-22, D-44), `/progress/{user_id}` (pela tool `get_progress`, ADR-0012) e `/health`. O `tools_used` vem dos `ToolMessage` executados.
- [ ] Testes com fakes (LLM, Redis, Mem0): fluxo do grafo, `tools_used`, degradação quando o Mem0 ou o Langfuse falham e `/health`.
- [ ] LLD, ADRs e DAS atualizados.

## Fase 4: eval (E2E com BDD)
- [ ] `dataset.json` com os cenários descritos também em Gherkin (Dado/Quando/Então): cadastro, questão de segurança, não vazar gabarito, correção, progresso, simulado (inclusive a recusa por banco insuficiente, RF-31, e a pergunta "quais dessas 15 não valem?", RN-10), memória curta, sem alucinar e o cenário de pressão, com zero escrita sem resposta do aluno (D-41).
- [ ] `scoring.py`: tools esperadas, termos esperados e proibidos, comparação sem acento.
- [ ] `run_eval.py`: roda contra a stack, publica scores no Langfuse e sai com código 1 se algum turno falhar.
- [ ] Teste unitário do scoring.

## Fase 5: frontend (porta 3000)
- [ ] Rotas de proxy `api/chat` e `api/progress`.
- [ ] Chat com campo de `user_id`, indicador de "digitando" e badges de tools.
- [ ] Painel de progresso com barras por domínio, contagem regressiva, questões respondidas e fila de revisão. Atualiza após cada resposta.
- [ ] Validação: `typecheck` e `build`.
- [ ] LLD, ADRs e DAS atualizados.

## Fase 6: docker-compose e segurança
- [ ] Serviços: `postgres` (pgvector; init com os bancos `study`, `memory` (com a extensão `vector`) e `langfuse`, cada um com usuário próprio: D-21), `redis`, `langfuse` v2, `study-api`, `mcp-server`, `agent-api` e `frontend`.
- [ ] Portas publicadas: só `frontend` (3000) e `agent-api` (8000), ligadas a `127.0.0.1`, mais o Langfuse em `127.0.0.1` para desenvolvimento; `mcp-server`, `study-api`, Redis e Postgres sem porta publicada; o Ollama alcançável pela `agent-api` sem se expor à rede local, na forma escolhida para o ambiente (D-42, #44).
- [ ] Healthchecks e `depends_on` com `service_healthy`.
- [ ] `.env.example`.
- [ ] Cache do modelo do fastembed pré-baixado na build ou em volume.
- [ ] **Visão de implantação local** (C4 de implantação do Docker Compose, #47); a visão na AWS fica na Fase 6.5 (#67).
- [ ] **Segurança:** threat model final contra o OWASP Top 10, `bandit` e `ruff` (análise estática), `pip-audit` e `npm audit` (dependências), segredos só por variável de ambiente.

## Fase 6.5: Infra como código (AWS, não aplicada)
Base: [cloud-aws.md](docs/arquitetura/cloud-aws.md) e ADR-0011. A infraestrutura não é aplicada por padrão; a aplicação pontual é opcional, dentro do teto da DC-01 (D-29, D-35).
- [ ] Módulos Terraform da implantação na AWS, validados e não aplicados (#65).
- [ ] Análise estática de segurança e estimativa de custo do Terraform (#66).
- [ ] Implantação na AWS documentada (C4 de implantação na AWS, que referencia a visão local da #47) e riscos do não aplicado (#67).

## Fase 7: README (em português)
- [ ] Visão geral, diagrama, como subir, testes e eval, como adicionar questões (com os sinais de cobertura do banco por domínio, RF-31) e a seção "Decisões de arquitetura" para entrevista (resumo que aponta para `docs/`). Cobre MCP, Redis, Mem0, correção fora do LLM, tool sem gabarito, observabilidade e eval.

## Fase 8: Revisão e evolução
- [ ] Revisão final do `debito-tecnico.md` (prioridade e plano de cada item).
- [ ] Desenho de evolução para escala na AWS (filas, cache, múltiplas instâncias, banco gerenciado), partindo do gargalo do LLM local (D-28) e referenciando o [cloud-aws.md](docs/arquitetura/cloud-aws.md) e o Terraform da Fase 6.5, sem refazê-los (#50).
- [ ] DAS final e retrospectiva.

## O que não é possível testar no ambiente de desenvolvimento

| Item | Como validar |
|---|---|
| `docker compose up --build` (depende de ter Docker no Windows) | Rodar o comando; conferir com `docker compose ps` que todos os serviços estão `healthy` (os healthchecks de `study-api`, `mcp-server` e `agent-api` chamam o `GET /health` de cada um) e chamar o `GET /health` da `agent-api` em `127.0.0.1:8000` (#44, D-42) |
| Chamada real ao provedor do LLM (Ollama local; Bedrock proposto, D-25) | Configurar o provedor no `.env` e conversar pelo frontend |
| Mem0 baixando o modelo do fastembed | Conversa nova no frontend lembrando fatos de uma anterior |
| Traces no Langfuse | Criar as chaves na UI do Langfuse e conferir os traces |
| `run_eval.py` completo | Rodar com a stack no ar |

Os testes unitários e de integração com fakes rodam localmente, e a saída de cada um é mostrada.

## Extensões opcionais

Só depois de tudo acima funcionar:
- [ ] RAG sobre a documentação e os whitepapers oficiais da AWS (pgvector já está na stack)
- [ ] Modo flashcards e "questão do dia"
- [ ] Streaming de resposta (SSE) no chat
- [ ] Autenticação simples e rate limit por usuário
- [ ] CI no GitHub Actions rodando os testes, a análise estática e o eval
- [ ] Importar/exportar questões por CSV

## Ritmo de trabalho
- Um commit por fase ou subfase, com mensagem clara.
- O usuário aprova o início de cada fase.
- A Fase 1.1 pode exigir uma decisão, se a versão do exame tiver mudado.
