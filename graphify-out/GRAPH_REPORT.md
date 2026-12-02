# Graph Report - AIEngineerAWS-grafo  (2026-12-02)

## Corpus Check
- 71 files · ~185,148 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1612 nodes · 4380 edges · 86 communities (54 shown, 32 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 472 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Camada de aplicação e portas
- ADRs e campos proibidos (anti-vazamento)
- Totais e histórico de simulados
- Dependências HTTP e ids de caminho
- Requisitos e cenários de qualidade
- Seleção de questões e pontos fracos
- System design e campos proibidos
- Portas, retry e stdlib
- Erros padronizados da API
- Repositório de tentativas
- Aluno: entidade e repositório
- Casos de uso e questão
- Schemas públicos de questão e aluno
- Router de progresso e relógio
- Cloud AWS e custo
- Threat model e riscos
- Router de simulados
- Regras de simulado, nota e faixas
- Config e health check
- Modelos ORM
- Health e protocolos
- Settings e testes de usuários
- Repositório de simulados
- Relógio e concorrência
- Simulado: não pontuadas e tempo
- Dependências SQLAlchemy
- Injeção de dependências FastAPI
- Questões servidas (guarda A3)
- Logging estruturado
- Router de estudo (/next, /answers)
- Item de simulado e testes de progresso
- Agregados e invariantes
- Contextos delimitados
- exam_spec e seus testes
- Estilo arquitetural
- Aluno, simulado e decisões D-15 e D-47
- Caso de uso de progresso
- Feedback de resposta e Leitner
- Dívida técnica
- Fixtures de teste
- Teste de arquitetura (imports)
- Entrada de submit do simulado
- Resultado do simulado
- Testes de health
- Base ORM e itens de simulado
- Invariantes e concorrência (D-52, INV-63)
- HLD e C4
- Processo do banco de questões
- Router de tópicos
- DAS (aprovação)
- Middleware de correlação
- Abandono de simulado vencido
- Catálogo de domínios e tópicos
- UPDATE condicional
- Decisões D-03, D-07 e D-08
- Invariantes de arquitetura
- Criação de simulado
- Entradas de /next e /mock-exams
- Ordem determinística de gravação
- Outros: APIRoute
- Outros: ast
- Outros: Falhar fechado nas escritas, degradar na
- Outros: Dúvidas de domínio em aberto e premissas
- Outros: IntegrityError
- Outros: Documentation conventions (ADR/RFC numbe
- Outros: study-api
- Outros: Latency target p95 <= 10 s per turn (D-2

## God Nodes (most connected - your core abstractions)
1. `Requisitos` - 63 edges
2. `ValidationError` - 61 edges
3. `Question` - 60 edges
4. `MockExam` - 57 edges
5. `UnitOfWork` - 55 edges
6. `create_app()` - 54 edges
7. `Attempt` - 53 edges
8. `create_session_factory()` - 53 edges
9. `Settings` - 51 edges
10. `ReviewState` - 46 edges

## Surprising Connections (you probably didn't know these)
- `Golden rule: LLM never invents questions, answers or grading` --semantically_similar_to--> `ADR-0001: Grading, selection, score and answer key outside the LLM`  [INFERRED] [semantically similar]
  README.md → docs/adr/0001-correcao-e-gabarito-fora-do-llm.md
- `Fitness functions (teste de arquitetura)` --semantically_similar_to--> `Invariantes de arquitetura INV-41 a INV-43 (fitness functions)`  [INFERRED] [semantically similar]
  ROADMAP.md → docs/dominio/agregados-e-invariantes.md
- `Local LLM (Ollama) direction` --conceptually_related_to--> `LLMProvider port (Ollama / Bedrock)`  [INFERRED]
  README.md → docs/adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md
- `Regra de ouro: LLM nunca decide questao, correcao nem nota (RC-04)` --semantically_similar_to--> `Regra de ouro (invariante de todo o sistema)`  [INFERRED] [semantically similar]
  docs/hld.md → docs/requisitos.md
- `Guardrails: LLM propoe, codigo deterministico decide` --semantically_similar_to--> `Limitar o alcance em vez de confiar na deteccao`  [INFERRED] [semantically similar]
  docs/arquitetura/system-design.md → docs/seguranca/threat-model.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Action guards protecting student answer registration (A1, A2, A3, S2)** — docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a1_exposicao_por_estado, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a2_no_de_guarda, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a3_questao_servida, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_s2_filtro_de_saida, docs_rfc_0001_llm_como_componente_nao_confiavel_fronteira_de_confianca [EXTRACTED 1.00]
- **Cadeia de chamadas frontend -> agent-api -> mcp-server -> study-api -> postgres** — docs_hld_frontend, docs_hld_agent_api, docs_hld_mcp_server, docs_hld_study_api, docs_hld_postgres [EXTRACTED 1.00]
- **Controle de custo da demonstracao AWS** — docs_arquitetura_cloud_aws_dc_01, docs_arquitetura_cloud_aws_aws_budgets, docs_arquitetura_cloud_aws_estrategia_custo, docs_arquitetura_cloud_aws_estado_terraform_local, docs_arquitetura_cloud_aws_custo_demonstracao [EXTRACTED 1.00]
- **Fluxo de resposta: corrigir, agendar revisão, atualizar progresso** — docs_dominio_event_storming_ev_06_questaorespondida, docs_dominio_event_storming_po_02, docs_dominio_event_storming_ev_07_respostacorrigida, docs_dominio_event_storming_po_03, docs_dominio_event_storming_ev_08_revisaoagendada, docs_dominio_event_storming_ev_11_progressoatualizado [EXTRACTED 1.00]
- **Four services, one per bounded context (Estudo, Conversa, Integracao, Apresentacao)** — readme_study_api, readme_agent_api, readme_mcp_server, readme_frontend, docs_adr_0005_servicos_separados_com_contextos_delimitados_adr_0005 [EXTRACTED 1.00]
- **Guardas de acao A1-A3 contra escrita indevida do LLM** — docs_arquitetura_system_design_guarda_a1, docs_arquitetura_system_design_guarda_a2, docs_arquitetura_system_design_guarda_a3, docs_seguranca_threat_model_am_05, docs_arquitetura_system_design_questao_pendente [EXTRACTED 1.00]
- **agent-api turn orchestration: short memory, long memory, LangGraph, LLM provider** — docs_adr_0003_redis_para_memoria_curta_shortmemory, docs_adr_0004_mem0_e_pgvector_para_memoria_longa_longmemory, docs_adr_0006_langgraph_com_grafo_de_3_nos_stategraph_recall_agent_remember, docs_adr_0011_aws_cloud_alvo_terraform_nao_aplicada_por_padrao_llmprovider [INFERRED 0.85]
- **Anti-vazamento de gabarito (regra de ouro, FN-01, INV-10, schemas)** — docs_dominio_glossario_regra_de_ouro, docs_dominio_contextos_delimitados_fn_01_campos_proibidos, docs_dominio_agregados_e_invariantes_inv_10_anti_vazamento, docs_lld_study_api_contratos_schemas, docs_arquitetura_system_design_campos_proibidos [INFERRED 0.85]
- **Cadeia de contextos Apresentacao, Conversa, Integracao e Estudo** — docs_dominio_contextos_delimitados_bc_04_apresentacao, docs_dominio_contextos_delimitados_bc_02_conversa, docs_dominio_contextos_delimitados_bc_03_integracao, docs_dominio_contextos_delimitados_bc_01_estudo, docs_dominio_contextos_delimitados_context_map [EXTRACTED 0.95]
- **Controle de concorrencia da study-api (upsert ordenado, indice parcial, snapshot, retry)** — docs_lld_study_api_serve_many_upsert, docs_lld_study_api_indice_unico_parcial_completo, docs_lld_study_api_snapshot_unico_progresso, docs_lld_study_api_retry_transient_errors [EXTRACTED 0.95]

## Communities (86 total, 32 thin omitted)

### Community 0 - "Camada de aplicação e portas"
Cohesion: 0.07
Nodes (40): ReviewStateRepository, ReviewState, TransientConflictError, create_session_factory(), SQLAlchemyReviewStateRepository, _to_review_state(), translate_transient_errors(), clock() (+32 more)

### Community 1 - "ADRs e campos proibidos (anti-vazamento)"
Cohesion: 0.07
Nodes (55): ADR template, ADR-0001: Grading, selection, score and answer key outside the LLM, AnswerResult (forbidden fields released only after answer), Forbidden fields (correct_keys, explanation, why_wrong), ADR-0002: MCP as tools layer between Tutor and Study API, MCP streamable-http transport (FastMCP), ADR-0003: Redis for short-term memory, ShortMemory port (load, save) (+47 more)

### Community 2 - "Totais e histórico de simulados"
Cohesion: 0.09
Nodes (25): AttemptTotals, FinishedMockExamRow, QuestionORM, SQLAlchemyProgressQueryRepository, _Clock, _count_statements(), _due(), env() (+17 more)

### Community 3 - "Dependências HTTP e ids de caminho"
Cohesion: 0.07
Nodes (17): is_valid_path_id(), valid_mock_exam_id(), valid_user_id(), Clock, UnitOfWork, GetMockExamResultUseCase, SubmitMockExamUseCase, NextQuestionsUseCase (+9 more)

### Community 4 - "Requisitos e cenários de qualidade"
Cohesion: 0.05
Nodes (48): Fluxo rascunho de questao ate o banco (ADR-0015), Requisitos, Cenarios de qualidade QA-01 a QA-17, Priorizacao MoSCoW, Perguntas em aberto Q-01 a Q-11, Premissas P-01 a P-11, RC-01 Stack decidida, RC-04 Correcao, selecao e nota fora do LLM (+40 more)

### Community 5 - "Seleção de questões e pontos fracos"
Cohesion: 0.11
Nodes (28): detect_weak_points(), DomainAccuracy, _filter_eligible(), _pick_by_weakest_domain(), pick_next_questions(), _pick_weighted_by_exam_spec(), _rank_least_seen(), _ordered_for_domain() (+20 more)

### Community 6 - "System design e campos proibidos"
Cohesion: 0.07
Nodes (32): System design: fluxos, falhas, latencia, consistencia e capacidade, Campos proibidos (correct_keys, explanation, why_wrong), Capacidade e custo (119 mil tokens por sessao), Contador simples em memoria para dependencias opcionais (PS-06), Consistencia e idempotencia (Attempt e ReviewState atomicos), Dados e estado por dono, Envio automatico do simulado pela agent-api (D-49, ADR-0014), Escalabilidade e o que mudaria para 100x (+24 more)

### Community 7 - "Portas, retry e stdlib"
Cohesion: 0.12
Nodes (4): run_with_retry(), ConflictError, MockExamRefusedDomainError, Domain

### Community 8 - "Erros padronizados da API"
Cohesion: 0.07
Nodes (17): _field_label(), format_validation_errors(), _message_pt(), register_exception_handlers(), handle_conflict(), handle_not_found(), handle_request_validation(), handle_validation() (+9 more)

### Community 9 - "Repositório de tentativas"
Cohesion: 0.09
Nodes (14): AttemptRepository, Attempt, SQLAlchemyAttemptRepository, _to_attempt(), _collect_json_keys(), _MutableClock, _q(), test_inv_29_submissao_atomica_faz_rollback_em_falha() (+6 more)

### Community 10 - "Aluno: entidade e repositório"
Cohesion: 0.10
Nodes (17): User, SQLAlchemyUserRepository, _to_user(), SQLAlchemyUnitOfWork, uow_factory(), test_user_criar_ler_e_alterar_perfil(), _add_attempts(), _attempt() (+9 more)

### Community 11 - "Casos de uso e questão"
Cohesion: 0.11
Nodes (14): Question, full_mock_exam_targets(), SQLAlchemyQuestionRepository, _to_question(), load_seed(), _parse_and_validate_question(), SeedReport, test_distribuicao_equilibrada_das_letras_do_gabarito() (+6 more)

### Community 12 - "Schemas públicos de questão e aluno"
Cohesion: 0.11
Nodes (26): QuestionPublic, UserCreate, UserUpdate, _collect_dump_keys(), _collect_schema_keys(), _domain_result(), _domain_result_overrides(), _feedback() (+18 more)

### Community 13 - "Router de progresso e relógio"
Cohesion: 0.10
Nodes (13): handle_mock_exam_refused(), get_progress(), ActiveMockExamOut, DomainProgressOut, DomainShortage, HealthResponse, MockExamHistoryItem, MockExamRefusedError (+5 more)

### Community 14 - "Cloud AWS e custo"
Cohesion: 0.07
Nodes (27): Cloud AWS: mapa de servicos, seguranca, regiao e custo, ALB restrito ao IP do operador, AWS Budgets com alerta, Bedrock Claude por perfil de inferencia global, CloudWatch Logs, Amazon Cognito (candidato, so se #55), Comparacao LLM: Bedrock, Ollama em EC2 GPU, API do Claude, Comparacao sa-east-1 vs us-east-1 (+19 more)

### Community 15 - "Threat model e riscos"
Cohesion: 0.09
Nodes (25): E3 Texto como dado, nao instrucao, S2 Filtro de gabarito so em modo de registro, Riscos de alto nivel HR-01 a HR-11, Threat model v1: Tutor AWS, AM-01 user_id de outro aluno digitado na tela, AM-04 Chamada direta ao mcp-server ou study-api, AM-07 Injecao de prompt direta, AM-08 Injecao de prompt indireta pela memoria longa (+17 more)

### Community 16 - "Router de simulados"
Cohesion: 0.10
Nodes (11): get_mock_exam_result(), start_mock_exam(), submit_mock_exam(), _to_mock_exam_result(), _check_repeated_contract(), DomainResultOut, estimate_warning_for(), MockExamPublic (+3 more)

### Community 17 - "Regras de simulado, nota e faixas"
Cohesion: 0.11
Nodes (22): evaluate_domain_band(), grade(), mock_exam_composition(), readiness(), select_mock_exam_items(), _make_full_bank(), _q(), test_d_11_selecao_prefere_menos_vistas_e_usa_tentativa_mais_recente() (+14 more)

### Community 18 - "Config e health check"
Cohesion: 0.09
Nodes (13): get_settings(), SQLAlchemyHealthChecker, create_app(), _collect_json_keys(), _MutableClock, test_fila_de_revisao_exclui_questao_inativa(), test_fluxo_completo_anti_vazamento_tempo_leitner_e_fila_de_revisao(), test_inv_15_atomicidade_falha_no_review_state_faz_rollback_de_attempt() (+5 more)

### Community 19 - "Modelos ORM"
Cohesion: 0.15
Nodes (22): AttemptORM, ReviewStateORM, UserORM, _assert_flush_violates(), _attempt_row(), _create_domain_exam(), _make_question(), _seed_user_and_questions() (+14 more)

### Community 20 - "Health e protocolos"
Cohesion: 0.07
Nodes (5): health(), DatabaseHealthChecker, ProgressQueryRepository, QuestionRepository, UserRepository

### Community 21 - "Settings e testes de usuários"
Cohesion: 0.21
Nodes (20): Settings, client(), _all_keys(), _client_with_clock(), _create(), _FakeClock, test_404_tem_corpo_padronizado_sem_stack_trace(), test_data_da_prova_usa_o_dia_de_sao_paulo_do_clock_no_post_e_no_patch() (+12 more)

### Community 22 - "Repositório de simulados"
Cohesion: 0.14
Nodes (8): MockExamRepository, MockExam, MockExamORM, SQLAlchemyMockExamRepository, _to_mock_exam(), _finish(), test_inv_53_e_inv_68_simulado_completo_e_marcador_imutavel(), test_inv_17_e_inv_36_trava_de_simulado_em_andamento_e_liberacao()

### Community 23 - "Relógio e concorrência"
Cohesion: 0.13
Nodes (11): SystemClock, init_db(), lifespan(), engine(), _new_user(), _outcome(), _race(), test_criacao_simultanea_do_completo_tem_exatamente_um_vencedor() (+3 more)

### Community 24 - "Simulado: não pontuadas e tempo"
Cohesion: 0.15
Nodes (18): ValidationError, _attempt(), _domain(), _full(), test_ag05_abandon_transiciona_no_agregado_e_recusa_segunda_vez(), test_ag05_estados_validos_sao_aceitos(), test_ag05_finish_transiciona_no_agregado_e_recusa_segunda_vez(), test_ag05_simulado_completo_recusa_estado_inconsistente() (+10 more)

### Community 25 - "Dependências SQLAlchemy"
Cohesion: 0.11
Nodes (4): TopicAggregate, create_db_engine(), _emit_sqlite_begin(), _enable_sqlite_foreign_keys()

### Community 26 - "Injeção de dependências FastAPI"
Cohesion: 0.09
Nodes (8): get_clock(), get_db_session(), get_health_checker(), get_uow_factory(), create_user(), get_user(), update_user(), UserOut

### Community 27 - "Questões servidas (guarda A3)"
Cohesion: 0.15
Nodes (8): ServedQuestionRepository, ServedQuestion, SQLAlchemyServedQuestionRepository, _to_served_question(), test_inv_63_e_inv_66_questao_servida_e_tempo_exato(), test_inv_63_mark_answered_duas_vezes_conflita_na_segunda(), test_inv_63_mark_answered_usa_update_condicional(), test_serve_many_renova_existentes_e_zera_answered_at()

### Community 28 - "Logging estruturado"
Cohesion: 0.15
Nodes (9): configure_logging(), CorrelationIdFilter, JsonLogFormatter, test_health_checker_real_falha_e_loga_aviso_sem_url(), test_middleware_emite_log_json_com_correlation_id(), test_carregador_atualiza_texto_em_reexecucao_e_loga_warning_abaixo_do_minimo(), test_carregador_valida_entrada_e_recusa_mudanca_de_gabarito_d37(), test_inv_74_rascunho_nunca_e_carregado_e_gera_log_com_id() (+1 more)

### Community 29 - "Router de estudo (/next, /answers)"
Cohesion: 0.13
Nodes (9): next_questions(), review_queue(), submit_answer(), to_question_public(), AnswerRequest, AnswerResult, ReviewQueueItem, ReviewQueueOut (+1 more)

### Community 30 - "Item de simulado e testes de progresso"
Cohesion: 0.21
Nodes (11): MockExamItem, _collect_keys(), _create_user(), _make_client(), MutableClock, _selected(), test_progresso_dias_ate_a_prova_hoje_futura_e_passada(), test_progresso_historico_simulados_taxa_aprovacao_rf32_e_isolamento() (+3 more)

### Community 31 - "Agregados e invariantes"
Cohesion: 0.11
Nodes (14): Agregados candidatos e invariantes, AG-02 Questao (Question), AG-03 Tentativa (Attempt), AG-04 Estado de revisao (ReviewState), AG-06 e AG-07 Conversa e Memoria longa (candidatos fracos, portas), EV-06 QuestaoRespondida, EV-08 RevisaoAgendada, Glossario (linguagem ubiqua) (+6 more)

### Community 32 - "Contextos delimitados"
Cohesion: 0.13
Nodes (18): Contextos delimitados e Context Map, BC-02 Conversa (agent-api), BC-03 Integracao (mcp-server, camada anticorrupcao), BC-04 Apresentacao (frontend), Context Map (RL-01 a RL-06), Mapeamento dos servicos do docker-compose aos contextos, Mesma palavra, contextos diferentes (TM-01 a TM-10), RL-01 Conformist (Apresentacao sobre Conversa) (+10 more)

### Community 34 - "Estilo arquitetural"
Cohesion: 0.16
Nodes (12): Estilo arquitetural dos servicos, Criterios de decisao CR-01 a CR-07, Estrutura de pastas da agent-api, Estrutura de pastas do frontend (Next.js), Estrutura de pastas do mcp-server, Estrutura de pastas da study-api, Verificacao por ast/ESLint no-restricted-imports (D-24), Portas ShortMemory, LongMemory e LLMProvider (+4 more)

### Community 35 - "Aluno, simulado e decisões D-15 e D-47"
Cohesion: 0.13
Nodes (14): AG-01 Aluno (User), AG-05 Simulado (MockExam), CM-10 SubmeterSimulado, EV-04 AlunoCadastrado, EV-05 QuestaoApresentada, EV-07 RespostaCorrigida, EV-10 SimuladoFinalizado, EV-11 ProgressoAtualizado (+6 more)

### Community 36 - "Caso de uso de progresso"
Cohesion: 0.18
Nodes (10): DueReviewPreviewRow, DomainBreakdown, ActiveMockExamData, DomainProgressData, GetProgressUseCase, MockExamHistoryData, ProgressData, TopicProgressData (+2 more)

### Community 37 - "Feedback de resposta e Leitner"
Cohesion: 0.19
Nodes (9): AnswerFeedback, next_due(), update_leitner(), _validate_leitner_box(), test_d_04_primeira_resposta_sem_estado_anterior_parte_de_caixa_inicial(), test_inv_18_acertou_sobe_uma_caixa_ate_o_teto(), test_inv_19_errou_volta_para_caixa_1_inclusive_no_teto(), test_inv_20_box_fora_de_1_a_5_lanca_erro_claro() (+1 more)

### Community 38 - "Dívida técnica"
Cohesion: 0.17
Nodes (13): Debito tecnico (registro vivo), Dependencias transitivas da study-api nao fixadas, finish_mode do submit vem do cliente, Ids no corpo da requisicao sem rejeitar caracteres de controle, Sem autenticacao: user_id nao prova quem e o aluno (RA-01), Sem migracao de banco (create_all), LLD study-api, Abandono sob demanda de simulados vencidos (D-50) (+5 more)

### Community 39 - "Fixtures de teste"
Cohesion: 0.19
Nodes (5): app(), client(), db_engine(), db_session(), settings()

### Community 40 - "Teste de arquitetura (imports)"
Cohesion: 0.18
Nodes (7): _imports_in_file(), _package_of(), _permitido_no_domain(), test_api_nao_importa_infrastructure_fora_de_dependencies(), test_application_nao_importa_framework_nem_bordas(), test_domain_so_importa_stdlib_e_o_proprio_domain(), test_infrastructure_nao_importa_api()

### Community 41 - "Entrada de submit do simulado"
Cohesion: 0.14
Nodes (5): MockExamSubmit, _validate_option_keys(), _validate_user_name(), has_control_characters(), test_mock_exam_submit_aceita_em_branco_e_valida_chaves()

### Community 42 - "Resultado do simulado"
Cohesion: 0.17
Nodes (9): _build_result_data(), MockExamResultData, QuestionFeedbackItem, DomainBandResult, evaluate_full_mock_exam(), ExamScore, score_exam(), test_inv_31_score_exam_limites_arredondamento_e_erros() (+1 more)

### Community 43 - "Testes de health"
Cohesion: 0.18
Nodes (9): _BrokenHealthChecker, test_config_carrega_variaveis_de_ambiente(), test_config_sem_database_url_falha(), test_create_app_com_banco_inacessivel_falha_no_startup(), test_create_app_sem_database_url_encerra_com_mensagem_clara(), test_health_gera_x_request_id_quando_ausente(), test_health_propaga_x_request_id_recebido(), test_health_retorna_200_e_banco_ok() (+1 more)

### Community 44 - "Base ORM e itens de simulado"
Cohesion: 0.18
Nodes (4): Base, MockExamItemORM, ServedQuestionORM, UTCDateTime

### Community 45 - "Invariantes e concorrência (D-52, INV-63)"
Cohesion: 0.16
Nodes (11): Upsert de Leitner sobrescreve em envios simultaneos, Nota estimada (100 a 1000, mapeamento linear), Questao nao pontuada (15 do simulado completo), Questao repetida (RF-32), Simulado completo (65 questoes, 90 minutos), POST /users/{id}/answers (SubmitAnswerUseCase), exam_spec.py (valores do CLF-C02), update_leitner e next_due (+3 more)

### Community 46 - "HLD e C4"
Cohesion: 0.22
Nodes (15): HLD: visao de alto nivel, agent-api (BC-02 Conversa, porta 8000), C4 nivel 2: Conteineres, C4 nivel 1: Contexto, Documentacao oficial da AWS (EX-03), Fluxo principal: pedir e responder questao, frontend (BC-04 Apresentacao, porta 3000), Langfuse v2 self-hosted (EX-02) (+7 more)

### Community 47 - "Processo do banco de questões"
Cohesion: 0.21
Nodes (10): Como adicionar e corrigir questoes no banco, bank_version (SemVer por lote), Processo de adicao por lote (RN-11), Rascunhos gerados por LLM com revisao humana (ADR-0015), Sinais de cobertura e banco gasto, Banco que cresce com qualidade (relatorio, reporte, rascunhos), Banco de questoes (seed/questions.json), Rascunho de questao (LLM, nunca carregado pelo seed) (+2 more)

### Community 48 - "Router de tópicos"
Cohesion: 0.19
Nodes (5): list_topics(), DomainTopicsOut, TopicOut, TopicsOut, ListTopicsUseCase

### Community 49 - "DAS (aprovação)"
Cohesion: 0.20
Nodes (8): DAS Design Approval Sheet, ADRs 0001 a 0015 e RFC-0001 (status vigente), Aprovacao por fase (Fase 0.5 aprovada em 2026-11-26), Matriz de rastreabilidade requisito-ADR-componente-teste, Trade-offs T-01 a T-08 (P-10), Langfuse v2 em fim de vida, Invariantes por issue da Fase 1, Fase 0.5 Arquitetura e Dominio

### Community 51 - "Abandono de simulado vencido"
Cohesion: 0.25
Nodes (3): expire_abandoned_mock_exams(), _is_expired(), release_expired_mock_exams()

### Community 52 - "Catálogo de domínios e tópicos"
Cohesion: 0.18
Nodes (8): DomainCatalogItem, TopicCatalogItem, TopicsCatalog, Topic, topics_of(), test_ha_19_topicos_distribuidos_4_4_8_3(), test_todo_dominio_tem_ao_menos_um_topico(), test_topics_of_dominio_desconhecido_e_erro()

### Community 55 - "Invariantes de arquitetura"
Cohesion: 0.25
Nodes (7): Invariantes de arquitetura INV-41 a INV-43 (fitness functions), BC-01 Estudo (study-api), CT-01 Modelo publicado do Estudo (HTTP/JSON, 12 endpoints), CT-02 Modelo publicado da Integracao (10 tools MCP), CT-03 Modelo publicado da Conversa (4 endpoints), Tratamento de erros padronizado (404, 409, 422), Fase 1 study-api (porta 8001)

### Community 58 - "Entradas de /next e /mock-exams"
Cohesion: 0.40
Nodes (3): MockExamCreate, NextQuestionsRequest, test_inv_51_next_questions_e_mock_create_usam_exam_spec()

### Community 63 - "Outros: Dúvidas de domínio em aberto e premissas"
Cohesion: 1.00
Nodes (3): Dúvidas de domínio em aberto e premissas, Event Storming (simplificado), Domain Storytelling

## Knowledge Gaps
- **90 isolated node(s):** `AnswerResult (forbidden fields released only after answer)`, `MCP streamable-http transport (FastMCP)`, `Modular monolith (rejected alternative)`, `Mandatory migration trigger to Langfuse v4`, `exam_spec.py (exam values single source)` (+85 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 506 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **32 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Question` connect `Casos de uso e questão` to `Dependências HTTP e ids de caminho`, `Seleção de questões e pontos fracos`, `Portas, retry e stdlib`, `Repositório de tentativas`, `Resultado do simulado`, `Aluno: entidade e repositório`, `Regras de simulado, nota e faixas`, `Config e health check`, `Abandono de simulado vencido`, `Health e protocolos`, `Modelos ORM`, `Relógio e concorrência`, `Criação de simulado`, `Simulado: não pontuadas e tempo`, `Router de estudo (/next, /answers)`, `Dependências SQLAlchemy`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Are the 28 inferred relationships involving `ValidationError` (e.g. with `register_exception_handlers()` and `StartMockExamUseCase`) actually correct?**
  _`ValidationError` has 28 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AnswerResult (forbidden fields released only after answer)`, `MCP streamable-http transport (FastMCP)`, `Modular monolith (rejected alternative)` to the rest of the system?**
  _90 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Camada de aplicação e portas` be split into smaller, more focused modules?**
  _Cohesion score 0.0680672268907563 - nodes in this community are weakly interconnected._
- **Why does `ValidationError` connect `Simulado: não pontuadas e tempo` to `Camada de aplicação e portas`, `Dependências HTTP e ids de caminho`, `Portas, retry e stdlib`, `Erros padronizados da API`, `Repositório de tentativas`, `Aluno: entidade e repositório`, `Casos de uso e questão`, `Regras de simulado, nota e faixas`, `Repositório de simulados`, `Questões servidas (guarda A3)`, `Logging estruturado`, `Item de simulado e testes de progresso`, `Caso de uso de progresso`, `Feedback de resposta e Leitner`, `Entrada de submit do simulado`, `Resultado do simulado`, `Criação de simulado`, `Estado do simulado`, `Outros: .__post_init__()`?**
  _High betweenness centrality (0.026) - this node is a cross-community bridge._
- **Are the 21 inferred relationships involving `Question` (e.g. with `to_question_public()` and `QuestionRepository`) actually correct?**
  _`Question` has 21 INFERRED edges - model-reasoned connections that need verification._
- **Should `ADRs e campos proibidos (anti-vazamento)` be split into smaller, more focused modules?**
  _Cohesion score 0.07272727272727272 - nodes in this community are weakly interconnected._