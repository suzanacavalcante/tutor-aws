# Graph Report - AIEngineerAWS-grafo  (2026-11-26)

## Corpus Check
- 38 files · ~128,785 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 2)

## Summary
- 397 nodes · 623 edges · 28 communities (17 shown, 11 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 62 edges (avg confidence: 0.88)
- Token cost: 606,575 input · 0 output

## Community Hubs (Navigation)
- ADRs e campos proibidos
- Agregados do domínio
- System design e guardas
- Cloud AWS e custos
- Threat model
- Requisitos e prioridades
- Contextos delimitados
- Anti-vazamento e simulados
- Estilo arquitetural
- HLD e C4
- DAS e aprovação da fase
- Documentos de domínio
- Modo cadastro e user_id
- Banco que cresce com qualidade
- Regra de ouro
- Premissas e trade-offs
- Bancos e propriedade dos dados
- Simulado e não pontuadas
- Chat e memórias
- Recusa e sinais do banco
- Progresso pela tool
- Histórico e aprovação
- Anti-vazamento nas questões
- Meta de latência
- Definition of Ready
- Extensões opcionais
- Fase 4: eval
- Fase 6: compose

## God Nodes (most connected - your core abstractions)
1. `Requisitos` - 64 edges
2. `Threat model v1: Tutor AWS` - 39 edges
3. `System design: fluxos, falhas, latencia, consistencia e capacidade` - 38 edges
4. `Cloud AWS: mapa de servicos, seguranca, regiao e custo` - 32 edges
5. `HLD: visao de alto nivel` - 22 edges
6. `Estilo arquitetural dos servicos` - 18 edges
7. `ADR-0001: Grading, selection, score and answer key outside the LLM` - 14 edges
8. `RFC-0001: LLM as untrusted component` - 14 edges
9. `ADR-0013: Action guards A1-A3, S2 log-only, mock exam submission built by code` - 13 edges
10. `Tutor AWS (CLF-C02 study tutor)` - 12 edges

## Surprising Connections (you probably didn't know these)
- `Golden rule: LLM never invents questions, answers or grading` --semantically_similar_to--> `ADR-0001: Grading, selection, score and answer key outside the LLM`  [INFERRED] [semantically similar]
  README.md → docs/adr/0001-correcao-e-gabarito-fora-do-llm.md
- `Local LLM (Ollama) direction` --conceptually_related_to--> `LLMProvider port (Ollama / Bedrock)`  [INFERRED]
  README.md → docs/adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md
- `Dependency rule (domain, application, infrastructure, api)` --conceptually_related_to--> `Architecture fitness functions (domain imports, no correct_keys in public schemas)`  [INFERRED]
  docs/adr/0008-estilo-interno-clean-hexagonal.md → ROADMAP.md
- `Architecture fitness functions (domain imports, no correct_keys in public schemas)` --conceptually_related_to--> `Forbidden fields (correct_keys, explanation, why_wrong)`  [INFERRED]
  ROADMAP.md → docs/adr/0001-correcao-e-gabarito-fora-do-llm.md
- `ADR-0002: MCP as tools layer between Tutor and Study API` --conceptually_related_to--> `10 MCP tools (create_user, update_user, get_user_profile, list_topics, next_questions, submit_answer, start_mock_exam, submit_mock_exam, get_review_queue, get_progress)`  [INFERRED]
  docs/adr/0002-mcp-como-camada-de-tools.md → ROADMAP.md

## Hyperedges (group relationships)
- **Action guards protecting student answer registration (A1, A2, A3, S2)** — docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a1_exposicao_por_estado, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a2_no_de_guarda, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a3_questao_servida, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_s2_filtro_de_saida, docs_rfc_0001_llm_como_componente_nao_confiavel_fronteira_de_confianca [EXTRACTED 1.00]
- **Four services, one per bounded context (Estudo, Conversa, Integracao, Apresentacao)** — readme_study_api, readme_agent_api, readme_mcp_server, readme_frontend, docs_adr_0005_servicos_separados_com_contextos_delimitados_adr_0005 [EXTRACTED 1.00]
- **agent-api turn orchestration: short memory, long memory, LangGraph, LLM provider** — docs_adr_0003_redis_para_memoria_curta_shortmemory, docs_adr_0004_mem0_e_pgvector_para_memoria_longa_longmemory, docs_adr_0006_langgraph_com_grafo_de_3_nos_stategraph_recall_agent_remember, docs_adr_0011_aws_cloud_alvo_terraform_nao_aplicada_por_padrao_llmprovider [INFERRED 0.85]
- **Fluxo de resposta: corrigir, agendar revisão, atualizar progresso** — docs_dominio_event_storming_ev_06_questaorespondida, docs_dominio_event_storming_po_02, docs_dominio_event_storming_ev_07_respostacorrigida, docs_dominio_event_storming_po_03, docs_dominio_event_storming_ev_08_revisaoagendada, docs_dominio_event_storming_ev_11_progressoatualizado [EXTRACTED 1.00]
- **Cadeia de dependência entre contextos delimitados** — docs_dominio_contextos_delimitados_bc_04_apresentacao, docs_dominio_contextos_delimitados_bc_02_conversa, docs_dominio_contextos_delimitados_bc_03_integracao, docs_dominio_contextos_delimitados_bc_01_estudo [EXTRACTED 1.00]
- **Garantias anti-vazamento de gabarito** — docs_dominio_glossario_campos_proibidos, docs_dominio_agregados_e_invariantes_inv_10, docs_dominio_contextos_delimitados_fn_01, docs_dominio_agregados_e_invariantes_inv_69, docs_dominio_glossario_questao_publica [INFERRED 0.85]
- **Guardas de acao A1-A3 contra escrita indevida do LLM** — docs_arquitetura_system_design_guarda_a1, docs_arquitetura_system_design_guarda_a2, docs_arquitetura_system_design_guarda_a3, docs_seguranca_threat_model_am_05, docs_arquitetura_system_design_questao_pendente [EXTRACTED 1.00]
- **Cadeia de chamadas frontend -> agent-api -> mcp-server -> study-api -> postgres** — docs_hld_frontend, docs_hld_agent_api, docs_hld_mcp_server, docs_hld_study_api, docs_hld_postgres [EXTRACTED 1.00]
- **Controle de custo da demonstracao AWS** — docs_arquitetura_cloud_aws_dc_01, docs_arquitetura_cloud_aws_aws_budgets, docs_arquitetura_cloud_aws_estrategia_custo, docs_arquitetura_cloud_aws_estado_terraform_local, docs_arquitetura_cloud_aws_custo_demonstracao [EXTRACTED 1.00]

## Communities (28 total, 11 thin omitted)

### Community 0 - "ADRs e campos proibidos"
Cohesion: 0.06
Nodes (73): ADR template, ADR-0001: Grading, selection, score and answer key outside the LLM, AnswerResult (forbidden fields released only after answer), Forbidden fields (correct_keys, explanation, why_wrong), ADR-0002: MCP as tools layer between Tutor and Study API, MCP streamable-http transport (FastMCP), ADR-0003: Redis for short-term memory, ShortMemory port (load, save) (+65 more)

### Community 1 - "Agregados do domínio"
Cohesion: 0.07
Nodes (27): AG-01 Aluno (User), AG-02 Questão (Question), AG-03 Tentativa (Attempt), AG-04 Estado de revisão (ReviewState), AG-05 Simulado (MockExam), AG-07 Memória longa do aluno (LongMemory port), INV-14 correct só pela função pura grade, INV-53 Prazo do simulado completo (+19 more)

### Community 2 - "System design e guardas"
Cohesion: 0.07
Nodes (31): System design: fluxos, falhas, latencia, consistencia e capacidade, Campos proibidos (correct_keys, explanation, why_wrong), Capacidade e custo (119 mil tokens por sessao), Contador simples em memoria para dependencias opcionais (PS-06), Consistencia e idempotencia (Attempt e ReviewState atomicos), Dados e estado por dono, Envio automatico do simulado pela agent-api (D-49, ADR-0014), Escalabilidade e o que mudaria para 100x (+23 more)

### Community 3 - "Cloud AWS e custos"
Cohesion: 0.07
Nodes (27): Cloud AWS: mapa de servicos, seguranca, regiao e custo, ALB restrito ao IP do operador, AWS Budgets com alerta, Bedrock Claude por perfil de inferencia global, CloudWatch Logs, Amazon Cognito (candidato, so se #55), Comparacao LLM: Bedrock, Ollama em EC2 GPU, API do Claude, Comparacao sa-east-1 vs us-east-1 (+19 more)

### Community 4 - "Threat model"
Cohesion: 0.09
Nodes (26): E3 Texto como dado, nao instrucao, S2 Filtro de gabarito so em modo de registro, Riscos de alto nivel HR-01 a HR-11, Threat model v1: Tutor AWS, AM-01 user_id de outro aluno digitado na tela, AM-04 Chamada direta ao mcp-server ou study-api, AM-05 LLM registra resposta em nome do aluno, AM-07 Injecao de prompt direta (+18 more)

### Community 5 - "Requisitos e prioridades"
Cohesion: 0.07
Nodes (30): Requisitos, Cenarios de qualidade QA-01 a QA-17, Priorizacao MoSCoW, Perguntas em aberto Q-01 a Q-11, RC-01 Stack decidida, RC-07 Sem autenticacao no MVP, RF-01 Cadastro e alteracao do aluno, RF-05 Selecao priorizada (pick_next_questions) (+22 more)

### Community 6 - "Contextos delimitados"
Cohesion: 0.10
Nodes (20): AG-06 Conversa (ShortMemory port), INV-41 domain sem fastapi/sqlalchemy/pydantic, INV-75 Reporte de questão não altera a questão, BC-01 Estudo (study-api), BC-02 Conversa (agent-api), BC-03 Integração (mcp-server, ACL), BC-04 Apresentação (frontend), Context Map (Apresentação → Conversa → Integração → Estudo) (+12 more)

### Community 7 - "Anti-vazamento e simulados"
Cohesion: 0.10
Nodes (17): INV-10 Anti-vazamento de gabarito, INV-59 Simulados não compartilham questões (exceção do completo), INV-69 Marcador de não pontuada não sai antes da submissão, INV-73 Contagem de questões repetidas, FN-01 Campos proibidos não saem do Estudo antes da resposta, EV-11 ProgressoAtualizado, Aviso de estimativa, Campos proibidos (correct_keys, explanation, why_wrong) (+9 more)

### Community 8 - "Estilo arquitetural"
Cohesion: 0.16
Nodes (12): Estilo arquitetural dos servicos, Criterios de decisao CR-01 a CR-07, Estrutura de pastas da agent-api, Estrutura de pastas do frontend (Next.js), Estrutura de pastas do mcp-server, Estrutura de pastas da study-api, Verificacao por ast/ESLint no-restricted-imports (D-24), Portas ShortMemory, LongMemory e LLMProvider (+4 more)

### Community 9 - "HLD e C4"
Cohesion: 0.22
Nodes (15): HLD: visao de alto nivel, agent-api (BC-02 Conversa, porta 8000), C4 nivel 2: Conteineres, C4 nivel 1: Contexto, Documentacao oficial da AWS (EX-03), Fluxo principal: pedir e responder questao, frontend (BC-04 Apresentacao, porta 3000), Langfuse v2 self-hosted (EX-02) (+7 more)

### Community 10 - "DAS e aprovação da fase"
Cohesion: 0.24
Nodes (8): DAS: Design Approval Sheet, ADRs 0001-0015 e RFC-0001 com status vigente, Aprovacao da Fase 0.5 (v1), Checklist de revisao da Fase 0.5, Indice reverso de issues, Matriz de rastreabilidade (requisito, ADR, componente, teste, status), Riscos aceitos e pendencias, Status por fase (Fase 0.5 aprovada em 2026-11-26)

### Community 11 - "Documentos de domínio"
Cohesion: 1.00
Nodes (6): Agregados candidatos e invariantes, Contextos delimitados e Context Map, Dúvidas de domínio em aberto e premissas, Event Storming (simplificado), Glossário (linguagem ubíqua), Domain Storytelling

### Community 12 - "Modo cadastro e user_id"
Cohesion: 0.40
Nodes (4): INV-46 user_id sobrescrito no nó de guarda, INV-58 Modo cadastro expõe só create_user, FN-04 user_id vem do sistema, nunca do modelo, Modo cadastro

### Community 13 - "Banco que cresce com qualidade"
Cohesion: 0.40
Nodes (4): Fluxo rascunho de questao ate o banco (ADR-0015), RF-03 Banco de questoes curado, RF-35 Reportar questao (report_question), RN-11 Criterio de qualidade da questao

### Community 17 - "Simulado e não pontuadas"
Cohesion: 0.67
Nodes (3): RF-09 Simulado proporcional aos pesos, RF-10 Correcao do simulado e resultado, RN-10 Questoes nao pontuadas (15 de 65)

### Community 18 - "Chat e memórias"
Cohesion: 0.67
Nodes (3): RF-15 Chat com agente (grafo recall-agent-remember), RF-17 Memoria curta (Redis), RF-18 Memoria longa (Mem0 e pgvector)

### Community 19 - "Recusa e sinais do banco"
Cohesion: 0.67
Nodes (3): RF-31 Banco insuficiente: recusa explicada, RF-32 Aviso de questoes repetidas, RF-33 Sinal de banco gasto (relatorio do banco)

## Knowledge Gaps
- **103 isolated node(s):** `Local LLM (Ollama) direction`, `Latency target p95 <= 10 s per turn (D-28)`, `Definition of Ready (all phases)`, `Definition of Done (all phases)`, `Phase 4: eval (E2E with BDD/Gherkin)` (+98 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 117 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Requisitos` connect `Requisitos e prioridades` to `System design e guardas`, `Cloud AWS e custos`, `Threat model`, `Estilo arquitetural`, `HLD e C4`, `DAS e aprovação da fase`, `Banco que cresce com qualidade`, `Regra de ouro`, `Premissas e trade-offs`, `Simulado e não pontuadas`, `Chat e memórias`, `Recusa e sinais do banco`, `Anti-vazamento nas questões`?**
  _High betweenness centrality (0.143) - this node is a cross-community bridge._
- **What connects `Local LLM (Ollama) direction`, `Latency target p95 <= 10 s per turn (D-28)`, `Definition of Ready (all phases)` to the rest of the system?**
  _103 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `ADRs e campos proibidos` be split into smaller, more focused modules?**
  _Cohesion score 0.055905220288781934 - nodes in this community are weakly interconnected._
- **Why does `Threat model v1: Tutor AWS` connect `Threat model` to `System design e guardas`, `Cloud AWS e custos`, `Requisitos e prioridades`, `HLD e C4`, `DAS e aprovação da fase`?**
  _High betweenness centrality (0.103) - this node is a cross-community bridge._
- **Should `Agregados do domínio` be split into smaller, more focused modules?**
  _Cohesion score 0.06585365853658537 - nodes in this community are weakly interconnected._
- **Why does `System design: fluxos, falhas, latencia, consistencia e capacidade` connect `System design e guardas` to `Cloud AWS e custos`, `Threat model`, `Estilo arquitetural`, `HLD e C4`, `Banco que cresce com qualidade`?**
  _High betweenness centrality (0.079) - this node is a cross-community bridge._
- **Should `System design e guardas` be split into smaller, more focused modules?**
  _Cohesion score 0.06923076923076923 - nodes in this community are weakly interconnected._