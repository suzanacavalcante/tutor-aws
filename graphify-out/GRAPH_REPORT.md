# Graph Report - AIEngineerAWS  (2026-12-02)

## Corpus Check
- 5 files · ~189,279 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1705 nodes · 4598 edges · 85 communities (63 shown, 22 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 468 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Simulado: não pontuadas e tempo
- Camada de aplicação e portas
- ADRs e campos proibidos (anti-vazamento)
- Portas, retry e stdlib
- Requisitos e cenários de qualidade
- exam_spec e seus testes
- Dependências HTTP e ids de caminho
- Modelos ORM
- Health e protocolos
- Router de progresso e relógio
- Erros padronizados da API
- Router de simulados
- Regras de simulado, nota e faixas
- Repositório de simulados
- Schemas públicos de questão e aluno
- Totais e histórico de simulados
- Cloud AWS e custo
- Injeção de dependências FastAPI
- System design e campos proibidos
- Threat model e riscos
- UPDATE condicional
- Settings e testes de usuários
- Config e health check
- Relógio e concorrência
- Casos de uso e questão
- Seleção de questões e pontos fracos
- Dependências SQLAlchemy
- Repositório de tentativas
- Contextos delimitados
- Entrada de submit do simulado
- Caso de uso de progresso
- Testes de health
- Aluno: entidade e repositório
- Estilo arquitetural
- Questões servidas (guarda A3)
- Item de simulado e testes de progresso
- Feedback de resposta e Leitner
- Resultado do simulado
- Criação de simulado
- Fixtures de teste
- Agregados e invariantes
- Outros: Persistência de AG-01 Aluno.
- DAS (aprovação)
- HLD e C4
- Router de estudo (/next, /answers)
- Outros: _build_result_data()
- Processo do banco de questões
- Outros: DomainId
- Invariantes e concorrência (D-52, INV-63)
- Logging estruturado
- Dívida técnica
- Invariantes de arquitetura
- Decisões D-03, D-07 e D-08
- Abandono de simulado vencido
- Aluno, simulado e decisões D-15 e D-47
- Outros: test_path_ids.py
- Outros: ADR-0011 AWS cloud alvo, Terraform nao a
- Outros: Upsert de Leitner em envios simultaneos 
- Outros: AG-06 e AG-07 Conversa e Memoria longa (
- Outros: GET /users/{id}/progress (GetProgressUse
- Outros: AttemptRepository
- Middleware de correlação
- Outros: Campos proibidos (correct_keys, explanat
- Outros: ADR-0014 Rascunho do simulado no Redis e
- Outros: DAS: Design Approval Sheet
- Outros: ADR-0009 Nota do simulado como estimativ
- Base ORM e itens de simulado
- Outros: E2 user_id vem do codigo
- Outros: Dúvidas de domínio em aberto e premissas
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
- `Guardrails: LLM propoe, codigo deterministico decide` --semantically_similar_to--> `Limitar o alcance em vez de confiar na deteccao`  [INFERRED] [semantically similar]
  docs/arquitetura/system-design.md → docs/seguranca/threat-model.md
- `Fase 3 agent-api (porta 8000)` --implements--> `BC-02 Conversa (agent-api)`  [EXTRACTED]
  ROADMAP.md → docs/dominio/contextos-delimitados.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Cadeia de contextos Apresentacao, Conversa, Integracao e Estudo** — docs_dominio_contextos_delimitados_bc_04_apresentacao, docs_dominio_contextos_delimitados_bc_02_conversa, docs_dominio_contextos_delimitados_bc_03_integracao, docs_dominio_contextos_delimitados_bc_01_estudo, docs_dominio_contextos_delimitados_context_map [EXTRACTED 0.95]
- **Action guards protecting student answer registration (A1, A2, A3, S2)** — docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a1_exposicao_por_estado, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a2_no_de_guarda, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a3_questao_servida, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_s2_filtro_de_saida, docs_rfc_0001_llm_como_componente_nao_confiavel_fronteira_de_confianca [EXTRACTED 1.00]
- **Cadeia de chamadas frontend -> agent-api -> mcp-server -> study-api -> postgres** — docs_hld_frontend, docs_hld_agent_api, docs_hld_mcp_server, docs_hld_study_api, docs_hld_postgres [EXTRACTED 1.00]
- **Controle de custo da demonstracao AWS** — docs_arquitetura_cloud_aws_dc_01, docs_arquitetura_cloud_aws_aws_budgets, docs_arquitetura_cloud_aws_estrategia_custo, docs_arquitetura_cloud_aws_estado_terraform_local, docs_arquitetura_cloud_aws_custo_demonstracao [EXTRACTED 1.00]
- **Fluxo de resposta: corrigir, agendar revisão, atualizar progresso** — docs_dominio_event_storming_ev_06_questaorespondida, docs_dominio_event_storming_po_02, docs_dominio_event_storming_ev_07_respostacorrigida, docs_dominio_event_storming_po_03, docs_dominio_event_storming_ev_08_revisaoagendada, docs_dominio_event_storming_ev_11_progressoatualizado [EXTRACTED 1.00]
- **Four services, one per bounded context (Estudo, Conversa, Integracao, Apresentacao)** — readme_study_api, readme_agent_api, readme_mcp_server, readme_frontend, docs_adr_0005_servicos_separados_com_contextos_delimitados_adr_0005 [EXTRACTED 1.00]
- **Guardas de acao A1-A3 contra escrita indevida do LLM** — docs_arquitetura_system_design_guarda_a1, docs_arquitetura_system_design_guarda_a2, docs_arquitetura_system_design_guarda_a3, docs_seguranca_threat_model_am_05, docs_arquitetura_system_design_questao_pendente [EXTRACTED 1.00]
- **Debitos ligados a ausencia de autenticacao (RC-07)** — docs_debito_tecnico_sem_autenticacao_ra_01, docs_debito_tecnico_finish_mode_do_cliente, docs_debito_tecnico_sem_limite_de_taxa_ra_04, docs_debito_tecnico_infra_aws_nao_aplicada_ra_06 [INFERRED 0.75]
- **agent-api turn orchestration: short memory, long memory, LangGraph, LLM provider** — docs_adr_0003_redis_para_memoria_curta_shortmemory, docs_adr_0004_mem0_e_pgvector_para_memoria_longa_longmemory, docs_adr_0006_langgraph_com_grafo_de_3_nos_stategraph_recall_agent_remember, docs_adr_0011_aws_cloud_alvo_terraform_nao_aplicada_por_padrao_llmprovider [INFERRED 0.85]
- **Anti-vazamento de gabarito (regra de ouro, FN-01, INV-10, schemas)** — docs_dominio_glossario_regra_de_ouro, docs_dominio_contextos_delimitados_fn_01_campos_proibidos, docs_dominio_agregados_e_invariantes_inv_10_anti_vazamento, docs_lld_study_api_contratos_schemas, docs_arquitetura_system_design_campos_proibidos [INFERRED 0.85]
- **Salvaguardas de concorrencia da study-api** — docs_lld_study_api_endpoint_questions_next, docs_lld_study_api_indice_unico_parcial_completo, docs_lld_study_api_retry_e_conflitos_transitorios, docs_lld_study_api_snapshot_unico [INFERRED 0.85]

## Communities (85 total, 22 thin omitted)

### Community 0 - "Simulado: não pontuadas e tempo"
Cohesion: 0.06
Nodes (56): _attempt(), _domain(), _full(), test_ag05_abandon_transiciona_no_agregado_e_recusa_segunda_vez(), test_ag05_estados_validos_sao_aceitos(), test_ag05_finish_transiciona_no_agregado_e_recusa_segunda_vez(), test_ag05_simulado_completo_recusa_estado_inconsistente(), test_ag05_simulado_de_dominio_nao_tem_nota_estimada() (+48 more)

### Community 1 - "Camada de aplicação e portas"
Cohesion: 0.07
Nodes (38): ReviewStateRepository, ReviewState, create_session_factory(), SQLAlchemyReviewStateRepository, _to_review_state(), clock(), _exam(), _gabarito() (+30 more)

### Community 2 - "ADRs e campos proibidos (anti-vazamento)"
Cohesion: 0.07
Nodes (55): ADR template, ADR-0001: Grading, selection, score and answer key outside the LLM, AnswerResult (forbidden fields released only after answer), Forbidden fields (correct_keys, explanation, why_wrong), ADR-0002: MCP as tools layer between Tutor and Study API, MCP streamable-http transport (FastMCP), ADR-0003: Redis for short-term memory, ShortMemory port (load, save) (+47 more)

### Community 3 - "Portas, retry e stdlib"
Cohesion: 0.07
Nodes (9): get_uow_factory(), expire_abandoned_mock_exams(), _is_expired(), release_expired_mock_exams(), DomainCatalogItem, ListTopicsUseCase, TopicCatalogItem, TopicsCatalog (+1 more)

### Community 4 - "Requisitos e cenários de qualidade"
Cohesion: 0.05
Nodes (48): Fluxo rascunho de questao ate o banco (ADR-0015), Requisitos, Cenarios de qualidade QA-01 a QA-17, Priorizacao MoSCoW, Perguntas em aberto Q-01 a Q-11, Premissas P-01 a P-11, RC-01 Stack decidida, RC-04 Correcao, selecao e nota fora do LLM (+40 more)

### Community 5 - "exam_spec e seus testes"
Cohesion: 0.05
Nodes (17): Topic, topics_of(), _collect_api_routes(), _imports_in_file(), _package_of(), _permitido_no_domain(), test_api_nao_importa_infrastructure_fora_de_dependencies(), test_application_nao_importa_framework_nem_bordas() (+9 more)

### Community 6 - "Dependências HTTP e ids de caminho"
Cohesion: 0.07
Nodes (12): create_user(), get_user(), update_user(), UserOut, UnitOfWork, GetMockExamResultUseCase, SubmitAnswerUseCase, CreateUserUseCase (+4 more)

### Community 7 - "Modelos ORM"
Cohesion: 0.10
Nodes (27): Base, AttemptORM, MockExamItemORM, ReviewStateORM, ServedQuestionORM, _assert_flush_violates(), _attempt_row(), _create_domain_exam() (+19 more)

### Community 8 - "Health e protocolos"
Cohesion: 0.05
Nodes (7): AttemptTotals, DueReviewPreviewRow, FinishedMockExamRow, MockExamRepository, ProgressQueryRepository, ServedQuestionRepository, TopicAggregate

### Community 9 - "Router de progresso e relógio"
Cohesion: 0.07
Nodes (17): get_progress(), list_topics(), ActiveMockExamOut, AnswerRequest, AnswerResult, DomainProgressOut, DomainTopicsOut, MockExamCreate (+9 more)

### Community 10 - "Erros padronizados da API"
Cohesion: 0.08
Nodes (19): _field_label(), format_validation_errors(), _message_pt(), register_exception_handlers(), handle_conflict(), handle_mock_exam_refused(), handle_not_found(), handle_request_validation() (+11 more)

### Community 11 - "Router de simulados"
Cohesion: 0.09
Nodes (14): get_clock(), get_mock_exam_result(), start_mock_exam(), submit_mock_exam(), _to_mock_exam_result(), to_question_public(), _check_repeated_contract(), DomainResultOut (+6 more)

### Community 12 - "Regras de simulado, nota e faixas"
Cohesion: 0.10
Nodes (21): ValidationError, grade(), mock_exam_composition(), score_exam(), select_mock_exam_items(), _make_full_bank(), _q(), test_d_11_selecao_prefere_menos_vistas_e_usa_tentativa_mais_recente() (+13 more)

### Community 13 - "Repositório de simulados"
Cohesion: 0.10
Nodes (9): MockExam, MockExamORM, SQLAlchemyMockExamRepository, _to_mock_exam(), _violates_index(), test_inv_53_e_inv_68_simulado_completo_e_marcador_imutavel(), test_inv_17_e_inv_36_trava_de_simulado_em_andamento_e_liberacao(), test_mock_exam_completo_tem_prazo_do_exam_spec_e_separa_pontuadas() (+1 more)

### Community 14 - "Schemas públicos de questão e aluno"
Cohesion: 0.11
Nodes (24): MockExamHistoryItem, MockExamQuestionFeedback, QuestionPublic, ReviewQueueItem, ReviewQueueOut, _collect_dump_keys(), _collect_schema_keys(), _domain_result() (+16 more)

### Community 15 - "Totais e histórico de simulados"
Cohesion: 0.18
Nodes (21): _Clock, _count_statements(), _due(), env(), Env, finished_exam(), test_acerto_geral_e_prontidao_ignoram_nao_pontuadas(), test_begin_snapshot_nao_faz_nada_no_sqlite() (+13 more)

### Community 16 - "Cloud AWS e custo"
Cohesion: 0.07
Nodes (27): Cloud AWS: mapa de servicos, seguranca, regiao e custo, ALB restrito ao IP do operador, AWS Budgets com alerta, Bedrock Claude por perfil de inferencia global, CloudWatch Logs, Amazon Cognito (candidato, so se #55), Comparacao LLM: Bedrock, Ollama em EC2 GPU, API do Claude, Comparacao sa-east-1 vs us-east-1 (+19 more)

### Community 17 - "Injeção de dependências FastAPI"
Cohesion: 0.08
Nodes (10): get_db_session(), get_health_checker(), is_valid_path_id(), valid_mock_exam_id(), valid_user_id(), health(), HealthResponse, DatabaseHealthChecker (+2 more)

### Community 18 - "System design e campos proibidos"
Cohesion: 0.09
Nodes (24): System design: fluxos, falhas, latencia, consistencia e capacidade, Capacidade e custo (119 mil tokens por sessao), Contador simples em memoria para dependencias opcionais (PS-06), Consistencia e idempotencia (Attempt e ReviewState atomicos), Dados e estado por dono, Envio automatico do simulado pela agent-api (D-49, ADR-0014), Escalabilidade e o que mudaria para 100x, Fluxo POST /chat (recall, LLM, tool, Study API, remember) (+16 more)

### Community 19 - "Threat model e riscos"
Cohesion: 0.09
Nodes (25): E3 Texto como dado, nao instrucao, S2 Filtro de gabarito so em modo de registro, Riscos de alto nivel HR-01 a HR-11, Threat model v1: Tutor AWS, AM-01 user_id de outro aluno digitado na tela, AM-04 Chamada direta ao mcp-server ou study-api, AM-07 Injecao de prompt direta, AM-08 Injecao de prompt indireta pela memoria longa (+17 more)

### Community 20 - "UPDATE condicional"
Cohesion: 0.07
Nodes (5): _conditional_update(), SQLAlchemyProgressQueryRepository, translate_transient_errors(), SQLAlchemyUnitOfWork, uow_factory()

### Community 21 - "Settings e testes de usuários"
Cohesion: 0.19
Nodes (21): get_settings(), Settings, client(), _all_keys(), _client_with_clock(), _create(), _FakeClock, test_404_tem_corpo_padronizado_sem_stack_trace() (+13 more)

### Community 22 - "Config e health check"
Cohesion: 0.09
Nodes (14): create_app(), _collect_json_keys(), _make_multi_select_question(), _MutableClock, test_fila_de_revisao_exclui_questao_inativa(), test_fluxo_completo_anti_vazamento_tempo_leitner_e_fila_de_revisao(), test_inv_12_multipla_escolha_erros_404_422_e_d_12_lista_vazia(), test_inv_15_atomicidade_falha_no_review_state_faz_rollback_de_attempt() (+6 more)

### Community 23 - "Relógio e concorrência"
Cohesion: 0.13
Nodes (12): create_db_engine(), _emit_sqlite_begin(), _enable_sqlite_foreign_keys(), init_db(), engine(), _new_user(), _outcome(), _race() (+4 more)

### Community 24 - "Casos de uso e questão"
Cohesion: 0.15
Nodes (13): full_mock_exam_targets(), load_seed(), _parse_and_validate_question(), SeedReport, lifespan(), test_carregador_atualiza_texto_em_reexecucao_e_loga_warning_abaixo_do_minimo(), test_carregador_valida_entrada_e_recusa_mudanca_de_gabarito_d37(), test_distribuicao_equilibrada_das_letras_do_gabarito() (+5 more)

### Community 25 - "Seleção de questões e pontos fracos"
Cohesion: 0.17
Nodes (21): DomainAccuracy, pick_next_questions(), summarize_scored_attempts(), _q(), test_d_52_questao_nao_pontuada_nao_altera_prioridade_por_dominio(), test_determinismo_independente_da_ordem_de_entrada(), test_dominio_sem_tentativa_conta_como_zero_e_vem_antes_de_acerto_positivo(), test_empate_em_zero_por_cento_resolvido_pelo_id_do_dominio() (+13 more)

### Community 26 - "Dependências SQLAlchemy"
Cohesion: 0.12
Nodes (4): MockExamItem, ConflictError, DomainError, TransientConflictError

### Community 27 - "Repositório de tentativas"
Cohesion: 0.13
Nodes (10): QuestionORM, SQLAlchemyAttemptRepository, _to_attempt(), _collect_json_keys(), _MutableClock, test_inv_29_submissao_atomica_faz_rollback_em_falha(), test_inv_53_prazo_manual_automatico_e_abandono_sob_demanda(), test_inv_59_excecao_do_completo_e_inv_73_questoes_repetidas() (+2 more)

### Community 28 - "Contextos delimitados"
Cohesion: 0.11
Nodes (19): Contextos delimitados e Context Map, BC-02 Conversa (agent-api), BC-03 Integracao (mcp-server, camada anticorrupcao), BC-04 Apresentacao (frontend), Context Map (RL-01 a RL-06), Mapeamento dos servicos do docker-compose aos contextos, Mesma palavra, contextos diferentes (TM-01 a TM-10), RL-01 Conformist (Apresentacao sobre Conversa) (+11 more)

### Community 29 - "Entrada de submit do simulado"
Cohesion: 0.11
Nodes (11): MockExamSubmit, UserCreate, UserUpdate, _validate_option_keys(), _validate_user_name(), has_control_characters(), test_inv_01_nivel_do_aluno_aceita_so_iniciante_e_intermediario(), test_inv_02_nome_ate_50_caracteres_com_trim_e_sem_so_espacos() (+3 more)

### Community 30 - "Caso de uso de progresso"
Cohesion: 0.15
Nodes (12): DomainBreakdown, ActiveMockExamData, DomainProgressData, GetProgressUseCase, MockExamHistoryData, ProgressData, TopicProgressData, readiness() (+4 more)

### Community 31 - "Testes de health"
Cohesion: 0.15
Nodes (12): JsonLogFormatter, _BrokenHealthChecker, test_config_carrega_variaveis_de_ambiente(), test_config_sem_database_url_falha(), test_create_app_com_banco_inacessivel_falha_no_startup(), test_create_app_sem_database_url_encerra_com_mensagem_clara(), test_health_checker_real_falha_e_loga_aviso_sem_url(), test_health_gera_x_request_id_quando_ausente() (+4 more)

### Community 32 - "Aluno: entidade e repositório"
Cohesion: 0.15
Nodes (10): _add_attempts(), _attempt(), _consistent(), _question(), test_escrita_entre_consultas_nao_aparece_na_mesma_resposta(), _insert_after_totals(), test_leitores_concorrentes_com_escritor_nao_veem_somas_divergentes(), _read() (+2 more)

### Community 33 - "Estilo arquitetural"
Cohesion: 0.16
Nodes (12): Estilo arquitetural dos servicos, Criterios de decisao CR-01 a CR-07, Estrutura de pastas da agent-api, Estrutura de pastas do frontend (Next.js), Estrutura de pastas do mcp-server, Estrutura de pastas da study-api, Verificacao por ast/ESLint no-restricted-imports (D-24), Portas ShortMemory, LongMemory e LLMProvider (+4 more)

### Community 34 - "Questões servidas (guarda A3)"
Cohesion: 0.23
Nodes (8): ServedQuestion, SQLAlchemyServedQuestionRepository, _to_served_question(), test_inv_63_e_inv_66_questao_servida_e_tempo_exato(), test_inv_63_mark_answered_duas_vezes_conflita_na_segunda(), test_inv_63_mark_answered_usa_update_condicional(), test_serve_many_renova_existentes_e_zera_answered_at(), test_oito_next_concorrentes_do_mesmo_aluno_nao_falham()

### Community 35 - "Item de simulado e testes de progresso"
Cohesion: 0.26
Nodes (10): _collect_keys(), _create_user(), _make_client(), MutableClock, _selected(), test_progresso_dias_ate_a_prova_hoje_futura_e_passada(), test_progresso_historico_simulados_taxa_aprovacao_rf32_e_isolamento(), test_progresso_nao_pontuadas_tempo_medio_e_previa_revisao() (+2 more)

### Community 36 - "Feedback de resposta e Leitner"
Cohesion: 0.19
Nodes (9): AnswerFeedback, next_due(), update_leitner(), _validate_leitner_box(), test_d_04_primeira_resposta_sem_estado_anterior_parte_de_caixa_inicial(), test_inv_18_acertou_sobe_uma_caixa_ate_o_teto(), test_inv_19_errou_volta_para_caixa_1_inclusive_no_teto(), test_inv_20_box_fora_de_1_a_5_lanca_erro_claro() (+1 more)

### Community 37 - "Resultado do simulado"
Cohesion: 0.17
Nodes (8): detect_weak_points(), ExamScore, _filter_eligible(), _pick_by_weakest_domain(), _pick_weighted_by_exam_spec(), _rank_least_seen(), _ordered_for_domain(), test_inv_52_ponto_fraco_nos_limites_ordenacao_e_corte_em_3()

### Community 38 - "Criação de simulado"
Cohesion: 0.18
Nodes (4): QuestionRepository, StartMockExamUseCase, Question, _q()

### Community 39 - "Fixtures de teste"
Cohesion: 0.19
Nodes (5): app(), client(), db_engine(), db_session(), settings()

### Community 40 - "Agregados e invariantes"
Cohesion: 0.15
Nodes (12): Agregados candidatos e invariantes, AG-02 Questao (Question), AG-03 Tentativa (Attempt), AG-04 Estado de revisao (ReviewState), Invariantes por issue da Fase 1, EV-05 QuestaoApresentada, EV-06 QuestaoRespondida, EV-07 RespostaCorrigida (+4 more)

### Community 41 - "Outros: Persistência de AG-01 Aluno."
Cohesion: 0.25
Nodes (6): UserRepository, User, UserORM, SQLAlchemyUserRepository, _to_user(), test_user_criar_ler_e_alterar_perfil()

### Community 42 - "DAS (aprovação)"
Cohesion: 0.18
Nodes (14): ADR-0001 Correcao e gabarito fora do LLM, ADR-0007 Observabilidade com Langfuse, ADR-0008 Estilo interno Clean/Hexagonal, ADR-0010 Banco de questoes curado e original com source_ref, ADR-0015 Rascunhos de questoes por LLM com revisao humana, Matriz de rastreabilidade (requisitos, ADRs, componentes, testes, status), RF-03 Banco de questoes (seed), RFC-0001 LLM como componente nao confiavel (+6 more)

### Community 43 - "HLD e C4"
Cohesion: 0.22
Nodes (15): HLD: visao de alto nivel, agent-api (BC-02 Conversa, porta 8000), C4 nivel 2: Conteineres, C4 nivel 1: Contexto, Documentacao oficial da AWS (EX-03), Fluxo principal: pedir e responder questao, frontend (BC-04 Apresentacao, porta 3000), Langfuse v2 self-hosted (EX-02) (+7 more)

### Community 44 - "Router de estudo (/next, /answers)"
Cohesion: 0.14
Nodes (5): next_questions(), review_queue(), submit_answer(), DueReviewEntry, GetReviewQueueUseCase

### Community 45 - "Outros: _build_result_data()"
Cohesion: 0.22
Nodes (8): _build_result_data(), MockExamResultData, QuestionFeedbackItem, DomainBandResult, evaluate_domain_band(), evaluate_full_mock_exam(), test_inv_55_faixa_por_dominio_nos_limites(), test_inv_70_nao_pontuadas_nunca_alteram_nota_nem_resultado_por_dominio()

### Community 46 - "Processo do banco de questões"
Cohesion: 0.21
Nodes (9): Como adicionar e corrigir questoes no banco, bank_version (SemVer por lote), Processo de adicao por lote (RN-11), Rascunhos gerados por LLM com revisao humana (ADR-0015), Sinais de cobertura e banco gasto, Banco que cresce com qualidade (relatorio, reporte, rascunhos), Banco de questoes (seed/questions.json), Rascunho de questao (LLM, nunca carregado pelo seed) (+1 more)

### Community 47 - "Outros: DomainId"
Cohesion: 0.23
Nodes (4): SQLAlchemyQuestionRepository, _to_question(), test_rf_31_inv_71_recusa_explicada_e_log_estruturado(), test_inv_64_questao_inativa_sai_da_selecao_mas_mantem_tentativas()

### Community 48 - "Invariantes e concorrência (D-52, INV-63)"
Cohesion: 0.20
Nodes (8): AG-05 Simulado (MockExam), CM-10 SubmeterSimulado, EV-10 SimuladoFinalizado, Nota estimada (100 a 1000, mapeamento linear), Questao nao pontuada (15 do simulado completo), Questao repetida (RF-32), Simulado completo (65 questoes, 90 minutos), História 3: o aluno faz um simulado e vê o resultado por domínio

### Community 50 - "Dívida técnica"
Cohesion: 0.20
Nodes (10): Ids no corpo sem rejeitar caracteres de controle (NUL vira 500), Sem migracao de banco (create_all) e indice unico parcial, LLD: study-api, Contratos e schemas Pydantic anti-vazamento, Indice unico parcial uq_mock_exams_user_full_in_progress (INV-54), Modelo de dados (ORM SQLAlchemy, mock_exam_items, served_questions), Logs JSON com X-Request-ID e correlation_id, Validacao de ids de caminho (valid_user_id, valid_mock_exam_id) (+2 more)

### Community 51 - "Invariantes de arquitetura"
Cohesion: 0.22
Nodes (8): Invariantes de arquitetura INV-41 a INV-43 (fitness functions), BC-01 Estudo (study-api), CT-01 Modelo publicado do Estudo (HTTP/JSON, 12 endpoints), CT-02 Modelo publicado da Integracao (10 tools MCP), CT-03 Modelo publicado da Conversa (4 endpoints), Nomes dos contratos (tools, endpoints e schemas), Fase 0.5 Arquitetura e Dominio, Fase 1 study-api (porta 8001)

### Community 54 - "Aluno, simulado e decisões D-15 e D-47"
Cohesion: 0.28
Nodes (5): AG-01 Aluno (User), EV-04 AlunoCadastrado, EV-12 FatoMemorizado, EV-13 PerfilAlterado, História 1: o aluno se cadastra e define a data da prova

### Community 55 - "Outros: test_path_ids.py"
Cohesion: 0.33
Nodes (3): _forbid_database(), test_id_de_caminho_invalido_devolve_404_padronizado(), test_is_valid_path_id()

### Community 56 - "Outros: ADR-0011 AWS cloud alvo, Terraform nao a"
Cohesion: 0.25
Nodes (8): ADR-0011 AWS cloud alvo, Terraform nao aplicada, Debito tecnico (registro vivo), Dados pessoais sem retencao automatica (RA-05), Dependencias transitivas da study-api nao fixadas, Embedder bge-small-en para fatos em pt-BR, Infraestrutura AWS nao aplicada (RA-06), Injecao de prompt sem prevencao infalivel (RA-09), Sem limite de taxa nem cota (RA-04)

### Community 57 - "Outros: Upsert de Leitner em envios simultaneos "
Cohesion: 0.25
Nodes (6): Upsert de Leitner em envios simultaneos sobrescreve caixa, Caixa de Leitner (revisao espacada), Abandono sob demanda de simulados vencidos (D-50), POST /users/{id}/answers (SubmitAnswerUseCase, guarda A3), GET /users/{id}/review-queue, Revisao espacada Leitner (update_leitner, next_due)

### Community 58 - "Outros: AG-06 e AG-07 Conversa e Memoria longa ("
Cohesion: 0.29
Nodes (6): AG-06 e AG-07 Conversa e Memoria longa (candidatos fracos, portas), Glossario (linguagem ubiqua), Gabarito (correct_keys), Memoria curta (Redis) e memoria longa (Mem0), Termos ambiguos (dominio, resposta, gabarito, historico, nivel, nota, sessao, memoria, rascunho), Tutor (agente LLM, grafo recall-agent-remember)

### Community 59 - "Outros: GET /users/{id}/progress (GetProgressUse"
Cohesion: 0.29
Nodes (8): GET /users/{id}/progress (GetProgressUseCase, 10 SELECT), POST /users/{id}/questions/next (serve_many, upsert, deadlock), Regras das nao pontuadas (RN-10, D-52), pick_next_questions (selecao de questoes), Pontos fracos, repetidas e prontidao (readiness), Retry e translate_transient_errors (deadlock 40P01, 40001), rules.py (regras puras de dominio), Snapshot unico REPEATABLE READ no progresso

### Community 62 - "Outros: Campos proibidos (correct_keys, explanat"
Cohesion: 0.33
Nodes (5): Campos proibidos (correct_keys, explanation, why_wrong), Fluxo pedir questao, S1 Schemas sem campos proibidos, Fronteira de confianca (campos proibidos so na study-api e postgres), AM-12 Campos proibidos chegam ao LLM, log ou trace

### Community 63 - "Outros: ADR-0014 Rascunho do simulado no Redis e"
Cohesion: 0.33
Nodes (7): ADR-0014 Rascunho do simulado no Redis e envio automatico, RF-31 Recusa do simulado completo com banco insuficiente, Threat model (riscos aceitos RA-01 a RA-11), finish_mode do submit vem do cliente, Lote 1 do banco: questoes obsoletas, dificuldade e vies de formato, Sem autenticacao: user_id nao prova o aluno (RA-01), Endpoints de simulado (/mock-exams, submit, GET)

### Community 64 - "Outros: DAS: Design Approval Sheet"
Cohesion: 0.33
Nodes (6): DAS: Design Approval Sheet, Aprovacao por fase, Fase 0.5 Arquitetura e Dominio (aprovada 2026-11-26), Fases 0 a 8 do projeto (status por fase), Regra de atualizacao do DAS, requisitos.md (fonte unica dos requisitos)

### Community 65 - "Outros: ADR-0009 Nota do simulado como estimativ"
Cohesion: 0.33
Nodes (6): ADR-0009 Nota do simulado como estimativa linear, Allowlist de services do teste do seed estatica, exam_spec.py (valores do CLF-C02, fonte unica), grade, score_exam e faixas por dominio, Composicao e selecao do simulado (maior resto), Seed do banco de questoes e carregador idempotente (load_seed)

### Community 67 - "Outros: E2 user_id vem do codigo"
Cohesion: 0.67
Nodes (3): E2 user_id vem do codigo, RNF-05 Resistencia a prompt injection e abuso de tools, AM-06 Abuso de tools com user_id ou question_id alheio

### Community 68 - "Outros: Dúvidas de domínio em aberto e premissas"
Cohesion: 1.00
Nodes (3): Dúvidas de domínio em aberto e premissas, Event Storming (simplificado), Domain Storytelling

## Knowledge Gaps
- **105 isolated node(s):** `study-api`, `AnswerResult (forbidden fields released only after answer)`, `MCP streamable-http transport (FastMCP)`, `Modular monolith (rejected alternative)`, `Mandatory migration trigger to Langfuse v4` (+100 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 539 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `MockExam` connect `Repositório de simulados` to `Simulado: não pontuadas e tempo`, `Camada de aplicação e portas`, `Portas, retry e stdlib`, `Item de simulado e testes de progresso`, `Criação de simulado`, `Modelos ORM`, `Health e protocolos`, `Regras de simulado, nota e faixas`, `Outros: _build_result_data()`, `Dependências SQLAlchemy`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._
- **Are the 28 inferred relationships involving `ValidationError` (e.g. with `register_exception_handlers()` and `StartMockExamUseCase`) actually correct?**
  _`ValidationError` has 28 INFERRED edges - model-reasoned connections that need verification._
- **What connects `study-api`, `AnswerResult (forbidden fields released only after answer)`, `MCP streamable-http transport (FastMCP)` to the rest of the system?**
  _105 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Simulado: não pontuadas e tempo` be split into smaller, more focused modules?**
  _Cohesion score 0.05938375350140056 - nodes in this community are weakly interconnected._
- **Why does `Requisitos` connect `Requisitos e cenários de qualidade` to `Outros: DAS: Design Approval Sheet`, `Estilo arquitetural`, `Outros: E2 user_id vem do codigo`, `HLD e C4`, `Cloud AWS e custo`, `System design e campos proibidos`, `Threat model e riscos`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._
- **Are the 21 inferred relationships involving `Question` (e.g. with `to_question_public()` and `QuestionRepository`) actually correct?**
  _`Question` has 21 INFERRED edges - model-reasoned connections that need verification._
- **Should `Camada de aplicação e portas` be split into smaller, more focused modules?**
  _Cohesion score 0.07191358024691358 - nodes in this community are weakly interconnected._