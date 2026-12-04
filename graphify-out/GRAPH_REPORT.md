# Graph Report - AIEngineerAWS-grafo  (2026-12-04)

## Corpus Check
- 72 files · ~232,429 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2453 nodes · 6146 edges · 139 communities (96 shown, 43 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 545 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Simulado: não pontuadas e tempo
- Dependências HTTP e ids de caminho
- Concorrência e testes Postgres
- Entidades e erros de domínio
- Casos de uso de simulado
- ADRs e campos proibidos (anti-vazamento)
- Requisitos e cenários de qualidade
- Testes de resiliência do cliente MCP
- Totais e histórico de simulados
- Camada de aplicação e portas
- Modelos ORM
- Testes de endurecimento (rascunhos)
- Portas, retry e stdlib
- Config e health check
- Router de progresso e relógio
- Cloud AWS e custo
- Verificador e buscador de fontes
- Gerador e revisor de rascunhos
- Logging e correlation id (MCP)
- Cliente HTTP da Study API
- Revisor, schemas e clientes LLM
- Threat model e riscos
- Settings e testes de usuários
- CLI de rascunhos e verificação de fontes
- System design e campos proibidos
- Casos de uso e questão
- Seleção de questões e pontos fracos
- Relatório do banco: caso de uso e portas
- Gerador, caminhos e config de rascunhos
- Regras de simulado, nota e faixas
- Caso de uso de progresso
- Schema do rascunho e testes de sobrevivência
- Repositório de tentativas (testes)
- UPDATE condicional
- CLI e testes do relatório do banco
- exam_spec e seus testes
- Testes anti-vazamento
- Schemas públicos de questão e aluno
- Config, logging e ids do mcp-server
- Questões servidas (guarda A3)
- CLI do relatório: erros e UTF-8
- Repositório de tentativas
- Cliente Bedrock e testes de segredos
- Prompts e testes do gerador e revisor
- Repositório de simulados
- Erros padronizados da API
- Gateway da Study API e casos de uso MCP
- Documentação da ferramenta de rascunhos
- Porta StudyApiClient (MCP)
- Item de simulado e testes de progresso
- Roadmap e DAS (fases)
- Relatório do banco: formatação
- Contextos delimitados
- Entrada de submit do simulado
- Fixtures de teste
- Relatório de verificação de fontes
- Resultado do simulado
- Endpoints e casos de uso da Study API
- HLD, índice e ADRs
- Fitness functions de dependências
- Fitness functions: imports e camadas
- Resultado do simulado (2)
- Router de simulados
- Erros padronizados da API (2)
- Health e protocolos
- Feedback de resposta e Leitner
- Aluno: persistência
- Testes de health
- Fitness functions: response_model
- LLD, READMEs e regra de ouro
- Camada de aplicação e portas (2)
- Router de progresso e relógio (2)
- Testes de health (2)
- Pureza do rules.py (fitness function)
- Estilo arquitetural (Clean/Hexagonal)
- LLD do mcp-server e C4 nível 2
- Agregados e invariantes
- Somente leitura e snapshot do relatório
- Router de simulados (2)
- Faixas de uso das questões (D-60)
- Schemas públicos de questão e aluno (2)
- Health e protocolos (2)
- Débito técnico e ADR-0016
- Logging estruturado
- Config e health check (2)
- Agregados de Conversa e Memória
- Erros padronizados da API (3)
- Testes de ids de caminho
- Health e protocolos (3)
- Health e protocolos (4)
- Cliente Ollama
- Injeção de dependências FastAPI
- Camada de aplicação e portas (3)
- Casos de uso e questão (2)
- Campos proibidos e fronteira de confiança
- Agregados e invariantes (2)
- Relógio e concorrência
- Middleware de correlação
- CLI do relatório e snapshot do progress
- Aluno, simulado e decisões D-15 e D-47
- Invariantes e concorrência (D-52, INV-63)
- Processo do banco de questões
- Invariantes de arquitetura
- Decisões D-03, D-07 e D-08
- Repositório de tentativas (2)
- exam_spec e seus testes (2)
- Repositório de tentativas (3)
- Aluno: persistência (2)
- Base ORM e itens de simulado
- Camada de aplicação e portas (4)
- Erros padronizados do mcp-server
- System design e campos proibidos (2)
- Domínio: dúvidas e event storming
- Camada de aplicação e portas (5)
- ADRs e campos proibidos (anti-vazamento) (2)
- Serviço mcp-server
- Ferramenta question-drafts
- Serviço study-api

## God Nodes (most connected - your core abstractions)
1. `Requisitos` - 61 edges
2. `UnitOfWork` - 55 edges
3. `ValidationError` - 52 edges
4. `SQLAlchemyQuestionRepository` - 47 edges
5. `SQLAlchemyAttemptRepository` - 47 edges
6. `Settings` - 43 edges
7. `Clock` - 42 edges
8. `Threat model v1: Tutor AWS` - 37 edges
9. `ConflictError` - 37 edges
10. `SQLAlchemyMockExamRepository` - 37 edges

## Surprising Connections (you probably didn't know these)
- `Conteudo da fonte e dado, nao instrucao (AM-33)` --semantically_similar_to--> `Provedor de LLM (EX-01), componente nao confiavel`  [INFERRED] [semantically similar]
  tools/question-drafts/README.md → docs/hld.md
- `Risco aceito: modelo pode dizer o gabarito em texto (RA-02)` --conceptually_related_to--> `Regra de ouro: LLM nunca inventa perguntas, respostas nem correcoes`  [INFERRED]
  docs/debito-tecnico.md → README.md
- `test_cli_bank_report_executa_sem_http_e_nao_existe_rota_administrativa()` --uses--> `Settings`  [INFERRED]
  study-api/tests/integration/test_bank_report.py → mcp-server/app/config.py
- `test_lifespan_carrega_seed_automaticamente_no_startup()` --uses--> `Settings`  [INFERRED]
  study-api/tests/integration/test_seed.py → mcp-server/app/config.py
- `test_fila_de_revisao_exclui_questao_inativa()` --uses--> `Settings`  [INFERRED]
  study-api/tests/integration/test_study_endpoints.py → mcp-server/app/config.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Cadeia de contextos Apresentacao, Conversa, Integracao e Estudo** — docs_dominio_contextos_delimitados_bc_04_apresentacao, docs_dominio_contextos_delimitados_bc_02_conversa, docs_dominio_contextos_delimitados_bc_03_integracao, docs_dominio_contextos_delimitados_bc_01_estudo, docs_dominio_contextos_delimitados_context_map [EXTRACTED 0.95]
- **Pipeline de rascunhos de questoes: gerar, revisar, promover, verificar fontes** — tools_question_drafts_readme_comando_generate, tools_question_drafts_readme_comando_review, tools_question_drafts_readme_comando_promote_stats, tools_question_drafts_readme_comando_check_sources, docs_banco_de_questoes_checklist_rn_11 [EXTRACTED 0.95]
- **Mecanismos de consistencia e concorrencia da study-api (ADR-0016)** — docs_adr_0016_consistencia_e_concorrencia_na_study_api_serve_many_ordenado_on_conflict, docs_adr_0016_consistencia_e_concorrencia_na_study_api_indice_unico_parcial_inv_54, docs_adr_0016_consistencia_e_concorrencia_na_study_api_snapshot_repeatable_read, docs_adr_0016_consistencia_e_concorrencia_na_study_api_run_with_retry [EXTRACTED 0.95]
- **Action guards protecting student answer registration (A1, A2, A3, S2)** — docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a1_exposicao_por_estado, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a2_no_de_guarda, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_a3_questao_servida, docs_adr_0013_guardas_de_acao_e_envio_do_simulado_montado_pelo_codigo_s2_filtro_de_saida, docs_rfc_0001_llm_como_componente_nao_confiavel_fronteira_de_confianca [EXTRACTED 1.00]
- **Controle de custo da demonstracao AWS** — docs_arquitetura_cloud_aws_dc_01, docs_arquitetura_cloud_aws_aws_budgets, docs_arquitetura_cloud_aws_estrategia_custo, docs_arquitetura_cloud_aws_estado_terraform_local, docs_arquitetura_cloud_aws_custo_demonstracao [EXTRACTED 1.00]
- **Fluxo de resposta: corrigir, agendar revisão, atualizar progresso** — docs_dominio_event_storming_ev_06_questaorespondida, docs_dominio_event_storming_po_02, docs_dominio_event_storming_ev_07_respostacorrigida, docs_dominio_event_storming_po_03, docs_dominio_event_storming_ev_08_revisaoagendada, docs_dominio_event_storming_ev_11_progressoatualizado [EXTRACTED 1.00]
- **Guardas de acao A1-A3 contra escrita indevida do LLM** — docs_arquitetura_system_design_guarda_a1, docs_arquitetura_system_design_guarda_a2, docs_arquitetura_system_design_guarda_a3, docs_seguranca_threat_model_am_05, docs_arquitetura_system_design_questao_pendente [EXTRACTED 1.00]
- **agent-api turn orchestration: short memory, long memory, LangGraph, LLM provider** — docs_adr_0003_redis_para_memoria_curta_shortmemory, docs_adr_0004_mem0_e_pgvector_para_memoria_longa_longmemory, docs_adr_0006_langgraph_com_grafo_de_3_nos_stategraph_recall_agent_remember, docs_adr_0011_aws_cloud_alvo_terraform_nao_aplicada_por_padrao_llmprovider [INFERRED 0.85]
- **Anti-vazamento de gabarito (regra de ouro, FN-01, INV-10, schemas)** — docs_dominio_glossario_regra_de_ouro, docs_dominio_contextos_delimitados_fn_01_campos_proibidos, docs_dominio_agregados_e_invariantes_inv_10_anti_vazamento, docs_arquitetura_system_design_campos_proibidos [INFERRED 0.85]
- **Camadas Clean/Hexagonal e regra de dependencia** — docs_arquitetura_estilo_arquitetural_quatro_pastas, docs_arquitetura_estilo_arquitetural_regra_de_dependencia, docs_arquitetura_estilo_arquitetural_verificacao_por_ast, roadmap_fitness_functions [INFERRED 0.85]

## Communities (139 total, 43 thin omitted)

### Community 0 - "Simulado: não pontuadas e tempo"
Cohesion: 0.07
Nodes (48): test_bloqueia_vazamento_operacional(), test_nao_barra_texto_de_dominio_legitimo(), full_mock_exam_targets(), test_user_update_rejeita_null_em_nome_e_nivel_e_aceita_null_na_data(), _active_count_by_domain(), _bad_chars(), _check_lengths(), _check_services() (+40 more)

### Community 1 - "Dependências HTTP e ids de caminho"
Cohesion: 0.05
Nodes (21): get_clock(), get_db_session(), get_uow_factory(), is_valid_path_id(), valid_mock_exam_id(), valid_user_id(), next_questions(), review_queue() (+13 more)

### Community 2 - "Concorrência e testes Postgres"
Cohesion: 0.05
Nodes (26): SystemClock, create_session_factory(), init_db(), SQLAlchemyUnitOfWork, lifespan(), engine(), _new_user(), _outcome() (+18 more)

### Community 3 - "Entidades e erros de domínio"
Cohesion: 0.06
Nodes (25): _validate_exam_date_not_past(), Attempt, has_control_characters(), MockExam, MockExamItem, ReviewState, ServedQuestion, User (+17 more)

### Community 4 - "Casos de uso de simulado"
Cohesion: 0.08
Nodes (18): run_with_retry(), _build_result_data(), expire_abandoned_mock_exams(), GetMockExamResultUseCase, _is_expired(), MockExamResultData, QuestionFeedbackItem, release_expired_mock_exams() (+10 more)

### Community 5 - "ADRs e campos proibidos (anti-vazamento)"
Cohesion: 0.07
Nodes (53): ADR-0001: Grading, selection, score and answer key outside the LLM, AnswerResult (forbidden fields released only after answer), Forbidden fields (correct_keys, explanation, why_wrong), ADR-0002: MCP as tools layer between Tutor and Study API, MCP streamable-http transport (FastMCP), ADR-0003: Redis for short-term memory, ShortMemory port (load, save), ADR-0004: Mem0 and pgvector for long-term memory (+45 more)

### Community 6 - "Requisitos e cenários de qualidade"
Cohesion: 0.05
Nodes (49): Fluxo rascunho de questao ate o banco (ADR-0015), Requisitos, Cenarios de qualidade QA-01 a QA-17, Priorizacao MoSCoW, Perguntas em aberto Q-01 a Q-11, Premissas P-01 a P-11, RC-01 Stack decidida, RC-04 Correcao, selecao e nota fora do LLM (+41 more)

### Community 7 - "Testes de resiliência do cliente MCP"
Cohesion: 0.08
Nodes (26): _client(), _Clock, _Dripping, _settings(), test_409_valida_reason_e_shortages(), test_4xx_com_corpo_json_que_nao_e_objeto_usa_fallback(), test_4xx_nao_mapeados_tem_codigo_e_mensagem_proprios(), test_backoff_linear_no_ramo_de_timeout_e_5xx_em_next_questions() (+18 more)

### Community 8 - "Totais e histórico de simulados"
Cohesion: 0.12
Nodes (22): SQLAlchemyProgressQueryRepository, _Clock, _count_statements(), _due(), env(), Env, finished_exam(), test_acerto_geral_e_prontidao_ignoram_nao_pontuadas() (+14 more)

### Community 9 - "Camada de aplicação e portas"
Cohesion: 0.14
Nodes (26): _exam(), _gabarito(), _status(), test_abandono_perdido_para_outra_requisicao_nao_vira_409(), test_answers_libera_a_questao_quando_o_simulado_vence(), test_criacao_com_leitura_velha_perde_no_indice_unico_e_vira_409_padronizado(), test_criar_abandona_o_completo_somente_apos_90_mais_2_minutos(), test_criar_abandona_o_de_dominio_somente_apos_7_dias() (+18 more)

### Community 10 - "Modelos ORM"
Cohesion: 0.12
Nodes (26): Base, AttemptORM, MockExamItemORM, MockExamORM, ReviewStateORM, ServedQuestionORM, UserORM, _assert_flush_violates() (+18 more)

### Community 11 - "Testes de endurecimento (rascunhos)"
Cohesion: 0.12
Nodes (25): FakeLLM, test_gerador_descarta_saidas_invalidas_preco_vazamento_e_duplicata(), test_gerador_grava_rascunho_valido_sempre_com_draft_true(), test_gerador_recusa_lote_acima_de_20_dominio_topico_url_ou_pasta_seed(), _valid_question_dict(), _generate(), _make_drafts_file(), _review() (+17 more)

### Community 12 - "Portas, retry e stdlib"
Cohesion: 0.09
Nodes (6): DomainCatalogItem, TopicCatalogItem, TopicsCatalog, DomainError, InconsistentDataError, Domain

### Community 13 - "Config e health check"
Cohesion: 0.09
Nodes (13): _collect_json_keys(), _make_multi_select_question(), _MutableClock, test_fila_de_revisao_exclui_questao_inativa(), test_fluxo_completo_anti_vazamento_tempo_leitner_e_fila_de_revisao(), test_inv_12_multipla_escolha_erros_404_422_e_d_12_lista_vazia(), test_inv_15_atomicidade_falha_no_review_state_faz_rollback_de_attempt(), test_inv_17_e_inv_36_trava_de_simulado_em_andamento_e_liberacao() (+5 more)

### Community 14 - "Router de progresso e relógio"
Cohesion: 0.10
Nodes (12): get_progress(), ActiveMockExamOut, DomainProgressOut, HealthResponse, MockExamHistoryItem, ProgressOut, ReviewQueueItem, ReviewQueueOut (+4 more)

### Community 15 - "Cloud AWS e custo"
Cohesion: 0.07
Nodes (27): Cloud AWS: mapa de servicos, seguranca, regiao e custo, ALB restrito ao IP do operador, AWS Budgets com alerta, Bedrock Claude por perfil de inferencia global, CloudWatch Logs, Amazon Cognito (candidato, so se #55), Comparacao LLM: Bedrock, Ollama em EC2 GPU, API do Claude, Comparacao sa-east-1 vs us-east-1 (+19 more)

### Community 16 - "Verificador e buscador de fontes"
Cohesion: 0.09
Nodes (10): fetch_aws_doc_text(), html_to_plain_text(), _HTMLTextExtractor, _read_capped(), _client(), test_fetcher_propaga_erro_http_como_httpx_error(), test_fetcher_recusa_corpo_acima_do_teto_e_content_type_nao_textual(), test_fetcher_segue_redirect_relativo_dentro_da_aws_e_limita_saltos() (+2 more)

### Community 17 - "Gerador e revisor de rascunhos"
Cohesion: 0.09
Nodes (8): DraftGenerator, extract_json_payload(), LLMClient, _code_span(), _md_escape(), ReviewReport, test_gerador_descarta_json_quebrado_sem_executar_nada(), test_extract_json_payload_cerca_e_aninhamento_profundo()

### Community 18 - "Logging e correlation id (MCP)"
Cohesion: 0.08
Nodes (12): configure_logging(), JsonFormatter, set_correlation_id(), _make_client(), _make_settings(), test_log_nao_contem_corpo_nome_gabarito_nem_base_url(), test_config_padroes_p03_e_validacao_url(), test_propaga_correlation_id_no_header_e_no_log_json() (+4 more)

### Community 19 - "Cliente HTTP da Study API"
Cohesion: 0.16
Nodes (6): _domain_detail(), _encode_segment(), _guard_ids(), HttpxStudyApiClient, _Reply, _valid_shortages()

### Community 20 - "Revisor, schemas e clientes LLM"
Cohesion: 0.11
Nodes (11): DraftReviewer, DraftReviewItem, ReviewSuspicion, _review(), ScriptedLLM, test_erro_do_revisor_tambem_e_escapado(), test_falhas_externas_por_rascunho_mantem_relatorio_parcial(), test_modelos_do_revisor_proibem_campos_extras() (+3 more)

### Community 21 - "Threat model e riscos"
Cohesion: 0.08
Nodes (26): E2 user_id vem do codigo, E3 Texto como dado, nao instrucao, S2 Filtro de gabarito so em modo de registro, RNF-05 Resistencia a prompt injection e abuso de tools, Threat model v1: Tutor AWS, AM-01 user_id de outro aluno digitado na tela, AM-04 Chamada direta ao mcp-server ou study-api, AM-06 Abuso de tools com user_id ou question_id alheio (+18 more)

### Community 22 - "Settings e testes de usuários"
Cohesion: 0.17
Nodes (21): Settings, test_config_aceita_http_e_https_com_porta_e_prefixo(), client(), _all_keys(), _client_with_clock(), _create(), _FakeClock, test_404_tem_corpo_padronizado_sem_stack_trace() (+13 more)

### Community 23 - "CLI de rascunhos e verificação de fontes"
Cohesion: 0.10
Nodes (13): sanitize_message(), _build_llm_client(), _build_parser(), _expected_errors(), main(), _run(), _short_error(), DraftToolSettings (+5 more)

### Community 24 - "System design e campos proibidos"
Cohesion: 0.09
Nodes (24): System design: fluxos, falhas, latencia, consistencia e capacidade, Capacidade e custo (119 mil tokens por sessao), Contador simples em memoria para dependencias opcionais (PS-06), Consistencia e idempotencia (Attempt e ReviewState atomicos), Dados e estado por dono, Envio automatico do simulado pela agent-api (D-49, ADR-0014), Escalabilidade e o que mudaria para 100x, Fluxo POST /chat (recall, LLM, tool, Study API, remember) (+16 more)

### Community 25 - "Casos de uso e questão"
Cohesion: 0.16
Nodes (13): SQLAlchemyQuestionRepository, _to_question(), test_rf_31_inv_71_recusa_explicada_e_log_estruturado(), test_inv_64_questao_inativa_sai_da_selecao_mas_mantem_tentativas(), test_carregador_atualiza_texto_em_reexecucao_e_loga_warning_abaixo_do_minimo(), test_carregador_valida_entrada_e_recusa_mudanca_de_gabarito_d37(), test_distribuicao_equilibrada_das_letras_do_gabarito(), test_inv_09_carregador_idempotente_nao_duplica_nem_apaga_tentativas() (+5 more)

### Community 26 - "Seleção de questões e pontos fracos"
Cohesion: 0.17
Nodes (20): DomainAccuracy, pick_next_questions(), _q(), test_d_52_questao_nao_pontuada_nao_altera_prioridade_por_dominio(), test_determinismo_independente_da_ordem_de_entrada(), test_dominio_sem_tentativa_conta_como_zero_e_vem_antes_de_acerto_positivo(), test_empate_em_zero_por_cento_resolvido_pelo_id_do_dominio(), test_filtros_de_dominio_e_topico_sao_respeitados() (+12 more)

### Community 27 - "Relatório do banco: caso de uso e portas"
Cohesion: 0.08
Nodes (10): ActiveQuestionMetadata, BankReportQueryRepository, FinishedFullMockRepeatedStats, FirstAttemptGroup, GenerateBankReportUseCase, _validated_correct_keys(), test_caso_de_uso_abre_o_snapshot_antes_de_qualquer_consulta(), test_dominio_desconhecido_vira_erro_de_dados_com_o_id_da_questao() (+2 more)

### Community 28 - "Gerador, caminhos e config de rascunhos"
Cohesion: 0.11
Nodes (8): _load_study_api_exam_spec(), validate_domain_and_topic(), DiscardedDraft, GenerationResult, checked_output_dir(), checked_output_file(), _reject_seed(), _require_inside_drafts_dir()

### Community 29 - "Regras de simulado, nota e faixas"
Cohesion: 0.13
Nodes (18): mock_exam_composition(), readiness(), select_mock_exam_items(), _make_full_bank(), _q(), test_d_11_selecao_prefere_menos_vistas_e_usa_tentativa_mais_recente(), test_d_51_simulado_de_dominio_10_questoes_todas_pontuadas_ou_todas_disponiveis(), test_inv_13_grade_unica_multipla_ordem_duplicatas_vazia_e_chave_invalida() (+10 more)

### Community 30 - "Caso de uso de progresso"
Cohesion: 0.12
Nodes (13): DueReviewPreviewRow, DomainBreakdown, ActiveMockExamData, DomainProgressData, GetProgressUseCase, MockExamHistoryData, ProgressData, TopicProgressData (+5 more)

### Community 31 - "Schema do rascunho e testes de sobrevivência"
Cohesion: 0.13
Nodes (11): _check_hygiene(), coerce_draft_payload(), DraftQuestion, is_official_aws_https_url(), _base(), test_campo_extra_e_recusado_no_rascunho(), test_correct_key_fora_das_opcoes_e_recusada(), test_host_que_apenas_termina_com_o_dominio_nao_e_oficial() (+3 more)

### Community 32 - "Repositório de tentativas (testes)"
Cohesion: 0.25
Nodes (17): SQLAlchemyAttemptRepository, _attempt(), _question(), _report(), _seed(), test_cli_gabarito_invalido_informa_a_questao_e_sai_com_2(), test_cli_nenhuma_saida_traz_nome_ou_id_de_aluno(), test_cli_questao_corrompida_informa_qual_e_sai_com_2() (+9 more)

### Community 33 - "UPDATE condicional"
Cohesion: 0.09
Nodes (3): _conditional_update(), translate_transient_errors(), _violates_index()

### Community 34 - "CLI e testes do relatório do banco"
Cohesion: 0.11
Nodes (6): _fail(), run_bank_report(), engine(), test_agregacao_em_sql_e_cli_com_database_url(), test_sessao_do_relatorio_e_repeatable_read_somente_leitura(), test_cli_bank_report_executa_sem_http_e_nao_existe_rota_administrativa()

### Community 35 - "exam_spec e seus testes"
Cohesion: 0.09
Nodes (3): test_consultas_sao_somente_leitura(), test_exam_spec_importa_so_biblioteca_padrao(), test_ids_de_dominio_e_topico_nao_aparecem_como_string_fora_do_exam_spec()

### Community 36 - "Testes anti-vazamento"
Cohesion: 0.13
Nodes (10): _collect_schema_properties(), find_leaks_in_payload(), _FixedClock, _normalize_key(), test_autoteste_mensagem_de_falha_nao_imprime_texto_vazado(), test_autoteste_varredura_falha_com_chave_proibida(), test_autoteste_varredura_falha_com_lista_igual_a_correct_keys_sob_chave_inocente(), test_autoteste_varredura_falha_com_texto_de_explicacao_ou_questao_na_previa() (+2 more)

### Community 37 - "Schemas públicos de questão e aluno"
Cohesion: 0.19
Nodes (16): _to_mock_exam_result(), DomainResultOut, MockExamQuestionFeedback, MockExamResult, _collect_schema_keys(), _domain_result(), _domain_result_overrides(), _feedback() (+8 more)

### Community 38 - "Config, logging e ids do mcp-server"
Cohesion: 0.11
Nodes (5): get_settings(), _InvalidIdError, _request_id(), get_correlation_id(), test_get_settings_le_do_ambiente()

### Community 39 - "Questões servidas (guarda A3)"
Cohesion: 0.20
Nodes (7): SQLAlchemyServedQuestionRepository, _to_served_question(), test_inv_63_e_inv_66_questao_servida_e_tempo_exato(), test_inv_63_mark_answered_duas_vezes_conflita_na_segunda(), test_inv_63_mark_answered_usa_update_condicional(), test_serve_many_grava_em_ordem_deterministica_de_question_id(), test_serve_many_renova_existentes_e_zera_answered_at()

### Community 40 - "CLI do relatório: erros e UTF-8"
Cohesion: 0.17
Nodes (12): main(), _use_utf8_output(), file_db(), test_cli_banco_inacessivel_nao_vaza_url_e_sai_com_2(), test_cli_documenta_codigos_de_saida_no_help(), test_cli_erros_inesperados_viram_mensagem_curta_sem_o_texto_original(), test_cli_sem_database_url_explica_e_sai_com_2(), test_cli_url_com_porta_invalida_e_configuracao_invalida_sem_vazar_url() (+4 more)

### Community 41 - "Repositório de tentativas"
Cohesion: 0.14
Nodes (7): QuestionORM, _collect_json_keys(), _MutableClock, _q(), test_inv_29_submissao_atomica_faz_rollback_em_falha(), test_inv_53_prazo_manual_automatico_e_abandono_sob_demanda(), test_simulado_completo_fluxo_anti_vazamento_nao_pontuadas_e_releitura()

### Community 42 - "Cliente Bedrock e testes de segredos"
Cohesion: 0.13
Nodes (8): BedrockClient, test_bedrock_client_cria_runtime_com_timeout_e_retries_limitados(), fake_client(), test_bedrock_client_expoe_identidade_e_nao_guarda_credenciais(), test_bedrock_client_resposta_vazia_e_boto3_ausente(), test_modelo_bedrock_padrao_e_configuravel_por_ambiente(), test_segredos_do_ambiente_nao_aparecem_em_saida_nem_relatorio(), test_bedrock_client_com_runtime_fake_sem_rede()

### Community 43 - "Prompts e testes do gerador e revisor"
Cohesion: 0.16
Nodes (8): build_generator_messages(), build_reviewer_messages(), neutralize_delimiters(), format_approval_stats(), test_prompt_gerador_delimita_dados_proibe_dumps_e_nao_aceita_reportes_am36(), test_prompt_do_gerador_resiste_a_fonte_com_tag_de_fechamento(), test_format_approval_stats_calcula_proporcao_e_valida_limites(), test_prompt_revisor_nao_aceita_reportes_de_alunos_am36()

### Community 44 - "Repositório de simulados"
Cohesion: 0.22
Nodes (5): SQLAlchemyMockExamRepository, _to_mock_exam(), _make_question(), test_relatorio_do_banco_rf33_rf34_primeira_tentativa_inativa_e_sem_nome_aluno(), test_inv_53_e_inv_68_simulado_completo_e_marcador_imutavel()

### Community 45 - "Erros padronizados da API"
Cohesion: 0.15
Nodes (11): UserCreate, UserUpdate, error_client(), test_rf_13_data_futura_passa(), test_rf_13_entrada_invalida_vira_422_em_pt_br_sem_input_nem_ctx(), test_rf_13_json_malformado_e_campo_ausente(), test_rf_13_patch_com_exam_date_null_continua_valido(), test_inv_01_nivel_do_aluno_aceita_so_iniciante_e_intermediario() (+3 more)

### Community 47 - "Documentação da ferramenta de rascunhos"
Cohesion: 0.12
Nodes (17): Checklist de qualidade RN-11 (7 itens), Como adicionar e corrigir questoes no banco, Correcao de questao publicada (is_active false e id novo, D-37), Fluxo de rascunhos por LLM: gerar, revisar, promover, verificar fontes, seed/questions.json e bank_version, Debito: questoes do lote 1 defasadas (bp-008, cc-012), exam_spec.py (valores oficiais CLF-C02), pick_next_questions (selecao de questoes) (+9 more)

### Community 49 - "Item de simulado e testes de progresso"
Cohesion: 0.26
Nodes (10): _collect_keys(), _create_user(), _make_client(), MutableClock, _selected(), test_progresso_dias_ate_a_prova_hoje_futura_e_passada(), test_progresso_historico_simulados_taxa_aprovacao_rf32_e_isolamento(), test_progresso_nao_pontuadas_tempo_medio_e_previa_revisao() (+2 more)

### Community 50 - "Roadmap e DAS (fases)"
Cohesion: 0.14
Nodes (18): Aprovacao por fase (Fase 0.5 aprovada em 2026-11-26), DAS: Design Approval Sheet, Regra de atualizacao do DAS, Status por fase, Trade-offs T-01 a T-08 (P-10), Definition of Done (DoD), Definition of Ready (DoR), 10 tools MCP do RF-14 (+10 more)

### Community 51 - "Relatório do banco: formatação"
Cohesion: 0.15
Nodes (5): bank_report_to_dict(), BankReport, DomainBankReportItem, format_bank_report_text(), QuestionBankReportItem

### Community 52 - "Contextos delimitados"
Cohesion: 0.15
Nodes (13): Invariantes de arquitetura INV-41 a INV-43 (fitness functions), Contextos delimitados e Context Map, Banco que cresce com qualidade (relatorio, reporte, rascunhos), BC-01 Estudo (study-api), BC-02 Conversa (agent-api), BC-03 Integracao (mcp-server, camada anticorrupcao), BC-04 Apresentacao (frontend), Context Map (RL-01 a RL-06) (+5 more)

### Community 53 - "Entrada de submit do simulado"
Cohesion: 0.13
Nodes (7): AnswerRequest, AnswerResult, MockExamSubmit, _validate_option_keys(), _validate_user_name(), test_answer_request_e_answer_result_apos_resposta(), test_mock_exam_submit_aceita_em_branco_e_valida_chaves()

### Community 54 - "Fixtures de teste"
Cohesion: 0.19
Nodes (5): app(), client(), db_engine(), db_session(), settings()

### Community 55 - "Relatório de verificação de fontes"
Cohesion: 0.19
Nodes (3): _printable(), SourceCheckEntry, SourceCheckReport

### Community 56 - "Resultado do simulado"
Cohesion: 0.21
Nodes (6): _filter_eligible(), _pick_by_weakest_domain(), _pick_weighted_by_exam_spec(), _rank_least_seen(), _ordered_for_domain(), summarize_scored_attempts()

### Community 57 - "Endpoints e casos de uso da Study API"
Cohesion: 0.15
Nodes (16): Deadlock em /questions/next (PR #97), run_with_retry e translate_transient_errors, serve_many ordenado com ON CONFLICT e retry, RNF-13: p95 sob carga nao medido, Fluxo principal: pedir questao e responder, Abandono sob demanda de simulados vencidos (D-50), POST /answers (SubmitAnswerUseCase), GET /progress (GetProgressUseCase, 10 SELECTs fixos) (+8 more)

### Community 58 - "HLD, índice e ADRs"
Cohesion: 0.17
Nodes (16): Indice reverso de issues, Matriz de rastreabilidade (requisito, ADR, componente, teste), C4 nivel 1: Contexto, Fronteira de confianca (campos proibidos so na study-api), HLD: visao de alto nivel, Implantacao na AWS (proposta, nao aplicada), Provedor de LLM (EX-01), componente nao confiavel, Riscos de alto nivel HR-01 a HR-11 (+8 more)

### Community 59 - "Fitness functions de dependências"
Cohesion: 0.19
Nodes (8): find_application_violations(), find_domain_violations(), _permitido_no_domain(), test_application_nao_importa_framework_nem_bordas(), test_autoteste_pureza_rules_detecta_io_e_estado_global(), test_autoteste_regra_1_detecta_import_proibido_no_domain(), test_autoteste_regra_2_detecta_import_proibido_na_application(), test_domain_so_importa_stdlib_e_o_proprio_domain()

### Community 60 - "Fitness functions: imports e camadas"
Cohesion: 0.16
Nodes (8): find_api_violations(), find_infrastructure_violations(), _imports_in_file(), _imports_in_source(), _package_of(), test_api_nao_importa_infrastructure_fora_de_dependencies(), test_autoteste_regra_3_detecta_acoplamento_api_e_infrastructure(), test_infrastructure_nao_importa_api()

### Community 61 - "Resultado do simulado (2)"
Cohesion: 0.16
Nodes (9): DomainBandResult, evaluate_domain_band(), evaluate_full_mock_exam(), ExamScore, score_exam(), test_grade_strip_score_arredondamento_e_comparacao_bruta(), test_inv_31_score_exam_limites_arredondamento_e_erros(), test_inv_55_faixa_por_dominio_nos_limites() (+1 more)

### Community 62 - "Router de simulados"
Cohesion: 0.16
Nodes (5): _check_repeated_contract(), estimate_warning_for(), MockExamCreate, NextQuestionsRequest, test_inv_51_next_questions_e_mock_create_usam_exam_spec()

### Community 63 - "Erros padronizados da API (2)"
Cohesion: 0.20
Nodes (10): register_exception_handlers(), handle_conflict(), handle_mock_exam_refused(), handle_not_found(), handle_request_validation(), handle_validation(), DomainShortage, ErrorResponse (+2 more)

### Community 64 - "Health e protocolos"
Cohesion: 0.14
Nodes (3): AttemptTotals, FinishedMockExamRow, ProgressQueryRepository

### Community 65 - "Feedback de resposta e Leitner"
Cohesion: 0.24
Nodes (8): next_due(), update_leitner(), _validate_leitner_box(), test_d_04_primeira_resposta_sem_estado_anterior_parte_de_caixa_inicial(), test_inv_18_acertou_sobe_uma_caixa_ate_o_teto(), test_inv_19_errou_volta_para_caixa_1_inclusive_no_teto(), test_inv_20_box_fora_de_1_a_5_lanca_erro_claro(), test_inv_21_next_due_deterministico_com_now_injetado()

### Community 66 - "Aluno: persistência"
Cohesion: 0.23
Nodes (6): SQLAlchemyUserRepository, _to_user(), _make_question(), test_inv_16_attempt_repo_nao_expoe_update_nem_delete_e_acrescenta(), test_inv_20_check_constraint_impede_box_fora_de_1_a_5(), test_user_criar_ler_e_alterar_perfil()

### Community 67 - "Testes de health"
Cohesion: 0.21
Nodes (8): JsonLogFormatter, _BrokenHealthChecker, test_health_checker_real_falha_e_loga_aviso_sem_url(), test_health_gera_x_request_id_quando_ausente(), test_health_propaga_x_request_id_recebido(), test_health_retorna_200_e_banco_ok(), test_health_retorna_503_quando_banco_indisponivel(), test_middleware_emite_log_json_com_correlation_id()

### Community 68 - "Fitness functions: response_model"
Cohesion: 0.15
Nodes (6): _collect_api_routes(), find_routes_without_response_model(), _is_pydantic_response_model(), test_autoteste_response_model_aceita_anotacao_de_retorno_pydantic(), test_autoteste_response_model_detecta_rota_sem_contrato(), test_todo_endpoint_declara_response_model()

### Community 69 - "LLD, READMEs e regra de ouro"
Cohesion: 0.16
Nodes (13): Componentes C4 nivel 3 da study-api, Eventos de dominio somente documentados (D-16), Fechamento da Fase 1: cobertura e analise estatica, LLD: study-api, Schemas Pydantic anti-vazamento (QuestionPublic, AnswerResult), Tratamento de erros 404, 409, 422, Guardrails: o LLM propoe e o codigo decide, Tutor AWS (README) (+5 more)

### Community 70 - "Camada de aplicação e portas (2)"
Cohesion: 0.30
Nodes (3): SQLAlchemyReviewStateRepository, _to_review_state(), test_upsert_de_revisao_e_atomico_e_atualiza_linha_existente()

### Community 71 - "Router de progresso e relógio (2)"
Cohesion: 0.19
Nodes (5): list_topics(), DomainTopicsOut, TopicOut, TopicsOut, ListTopicsUseCase

### Community 72 - "Testes de health (2)"
Cohesion: 0.19
Nodes (6): get_settings(), Settings, test_config_carrega_variaveis_de_ambiente(), test_config_sem_database_url_falha(), test_create_app_com_banco_inacessivel_falha_no_startup(), test_create_app_sem_database_url_encerra_com_mensagem_clara()

### Community 73 - "Pureza do rules.py (fitness function)"
Cohesion: 0.15
Nodes (6): _dotted(), find_rules_purity_violations(), _import_aliases(), _seed_e_none(), test_autoteste_pureza_rules_aceita_codigo_puro_com_seed_e_now_injetados(), test_rules_py_puro_sem_io_relogio_ou_random_global()

### Community 74 - "Estilo arquitetural (Clean/Hexagonal)"
Cohesion: 0.18
Nodes (12): Clean Architecture, Criterios de decisao CR-01 a CR-07, Estilo arquitetural dos servicos, Hexagonal (Ports & Adapters), Excecao D-38: application da agent-api importa LangGraph, Onion Architecture, Quatro pastas: domain, application, infrastructure, api, Regra de dependencia (setas para dentro) (+4 more)

### Community 75 - "LLD do mcp-server e C4 nível 2"
Cohesion: 0.17
Nodes (13): Langfuse v2 em fim de vida, C4 nivel 2: Conteineres, Langfuse v2 self-hosted (EX-02), mcp-server como camada anticorrupcao (ACL), Mem0 e pgvector: memoria longa, Redis: memoria curta e rascunho do simulado, HttpxStudyApiClient (infrastructure/study_api_client.py), LLD: mcp-server (+5 more)

### Community 76 - "Agregados e invariantes"
Cohesion: 0.18
Nodes (10): AG-04 Estado de revisao (ReviewState), EV-05 QuestaoApresentada, EV-07 RespostaCorrigida, EV-08 RevisaoAgendada, EV-11 ProgressoAtualizado, EV-12 FatoMemorizado, Caixa de Leitner (revisao espacada), História 2: o aluno responde uma questão e é corrigido (+2 more)

### Community 77 - "Somente leitura e snapshot do relatório"
Cohesion: 0.21
Nodes (4): SQLAlchemyBankReportQueryRepository, _fake_session(), test_postgres_abre_transacao_repeatable_read_somente_leitura(), test_sqlite_ignora_o_comando_de_snapshot()

### Community 78 - "Router de simulados (2)"
Cohesion: 0.18
Nodes (4): get_mock_exam_result(), start_mock_exam(), submit_mock_exam(), MockExamPublic

### Community 79 - "Faixas de uso das questões (D-60)"
Cohesion: 0.21
Nodes (6): classify_question_usage_flags(), test_gabarito_vazio_na_regra_de_dominio_falha_alto(), test_abaixo_da_amostra_minima_nao_classifica_faixa_d60(), test_classifica_pelas_contagens_exatas_sem_arredondar_antes_do_corte(), test_distrator_mais_escolhido_que_gabarito_e_combinacoes(), test_limites_exatos_de_baixa_e_alta_acuracia()

### Community 80 - "Schemas públicos de questão e aluno (2)"
Cohesion: 0.21
Nodes (8): QuestionPublic, _collect_dump_keys(), _public_keys(), _public_samples(), _question_public(), test_inv_10_e_inv_69_schemas_publicos_nao_declaram_campos_proibidos(), test_inv_10_progress_e_preview_sem_campos_proibidos_nem_texto_de_questao(), test_inv_10_question_public_rejeita_campos_extras_proibidos()

### Community 82 - "Débito técnico e ADR-0016"
Cohesion: 0.23
Nodes (11): ADR-0016 Consistencia e concorrencia na study-api, Indice unico parcial uq_mock_exams_user_full_in_progress (INV-54), Debito tecnico (registro vivo), Debito: finish_mode vem do cliente, Risco aceito: modelo pode dizer o gabarito em texto (RA-02), Risco aceito: sem autenticacao (RA-01), Debito: sem CI, Debito: sem migracao de banco (create_all) (+3 more)

### Community 84 - "Config e health check (2)"
Cohesion: 0.20
Nodes (3): get_health_checker(), SQLAlchemyHealthChecker, create_app()

### Community 85 - "Agregados de Conversa e Memória"
Cohesion: 0.22
Nodes (5): AG-03 Tentativa (Attempt), AG-06 e AG-07 Conversa e Memoria longa (candidatos fracos, portas), EV-06 QuestaoRespondida, Memoria curta (Redis) e memoria longa (Mem0), Tutor (agente LLM, grafo recall-agent-remember)

### Community 86 - "Erros padronizados da API (3)"
Cohesion: 0.27
Nodes (3): _field_label(), format_validation_errors(), _message_pt()

### Community 87 - "Testes de ids de caminho"
Cohesion: 0.29
Nodes (3): _forbid_database(), test_id_de_caminho_invalido_devolve_404_padronizado(), test_is_valid_path_id()

### Community 90 - "Cliente Ollama"
Cohesion: 0.29
Nodes (3): OllamaClient, test_ollama_client_resposta_malformada_vira_value_error(), test_ollama_client_com_mock_transport_sem_rede()

### Community 93 - "Casos de uso e questão (2)"
Cohesion: 0.22
Nodes (3): load_seed(), _parse_and_validate_question(), SeedReport

### Community 94 - "Campos proibidos e fronteira de confiança"
Cohesion: 0.29
Nodes (6): Campos proibidos (correct_keys, explanation, why_wrong), Fluxo pedir questao, S1 Schemas sem campos proibidos, RF-04 Aplicar questoes sem campos proibidos, RNF-01 Anti-vazamento de gabarito, AM-12 Campos proibidos chegam ao LLM, log ou trace

### Community 95 - "Agregados e invariantes (2)"
Cohesion: 0.29
Nodes (7): Agregados candidatos e invariantes, AG-02 Questao (Question), AG-05 Simulado (MockExam), Invariantes por issue da Fase 1, CM-10 SubmeterSimulado, EV-10 SimuladoFinalizado, História 3: o aluno faz um simulado e vê o resultado por domínio

### Community 96 - "Relógio e concorrência"
Cohesion: 0.36
Nodes (3): create_db_engine(), _emit_sqlite_begin(), _enable_sqlite_foreign_keys()

### Community 98 - "CLI do relatório e snapshot do progress"
Cohesion: 0.29
Nodes (6): Snapshot REPEATABLE READ READ ONLY em /progress, CLI app.cli.bank_report (relatorio do banco), Sinais de cobertura e banco gasto (RF-31, RF-33), CLI bank_report (RF-33, RF-34), Snapshot unico em progress (begin_snapshot), Relatorio do banco de questoes (CLI)

### Community 99 - "Aluno, simulado e decisões D-15 e D-47"
Cohesion: 0.33
Nodes (4): AG-01 Aluno (User), EV-04 AlunoCadastrado, EV-13 PerfilAlterado, História 1: o aluno se cadastra e define a data da prova

### Community 100 - "Invariantes e concorrência (D-52, INV-63)"
Cohesion: 0.29
Nodes (4): Nota estimada (100 a 1000, mapeamento linear), Questao nao pontuada (15 do simulado completo), Questao repetida (RF-32), Simulado completo (65 questoes, 90 minutos)

### Community 101 - "Processo do banco de questões"
Cohesion: 0.33
Nodes (3): Banco de questoes (seed/questions.json), Rascunho de questao (LLM, nunca carregado pelo seed), Rascunho do simulado (Redis)

### Community 102 - "Invariantes de arquitetura"
Cohesion: 0.29
Nodes (7): CT-01 Modelo publicado do Estudo (HTTP/JSON, 12 endpoints), CT-02 Modelo publicado da Integracao (10 tools MCP), CT-03 Modelo publicado da Conversa (4 endpoints), Glossario (linguagem ubiqua), Gabarito (correct_keys), Nomes dos contratos (tools, endpoints e schemas), Termos ambiguos (dominio, resposta, gabarito, historico, nivel, nota, sessao, memoria, rascunho)

### Community 105 - "exam_spec e seus testes (2)"
Cohesion: 0.29
Nodes (5): Topic, topics_of(), test_ha_19_topicos_distribuidos_4_4_8_3(), test_todo_dominio_tem_ao_menos_um_topico(), test_topics_of_dominio_desconhecido_e_erro()

### Community 112 - "Domínio: dúvidas e event storming"
Cohesion: 1.00
Nodes (3): Dúvidas de domínio em aberto e premissas, Event Storming (simplificado), Domain Storytelling

## Knowledge Gaps
- **121 isolated node(s):** `CloudWatch Logs`, `Amazon Cognito (candidato, so se #55)`, `Comparacao LLM: Bedrock, Ollama em EC2 GPU, API do Claude`, `ECR`, `ECS Fargate` (+116 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 838 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **43 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Campos proibidos (correct_keys, explanation, why_wrong)` connect `Campos proibidos e fronteira de confiança` to `System design e campos proibidos`, `Invariantes de arquitetura`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Are the 24 inferred relationships involving `UnitOfWork` (e.g. with `get_uow_factory()` and `get_mock_exam_result()`) actually correct?**
  _`UnitOfWork` has 24 INFERRED edges - model-reasoned connections that need verification._
- **What connects `CloudWatch Logs`, `Amazon Cognito (candidato, so se #55)`, `Comparacao LLM: Bedrock, Ollama em EC2 GPU, API do Claude` to the rest of the system?**
  _121 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Simulado: não pontuadas e tempo` be split into smaller, more focused modules?**
  _Cohesion score 0.06982456140350878 - nodes in this community are weakly interconnected._
- **Why does `System design: fluxos, falhas, latencia, consistencia e capacidade` connect `System design e campos proibidos` to `Requisitos e cenários de qualidade`, `System design e campos proibidos (2)`, `Cloud AWS e custo`, `Threat model e riscos`, `Campos proibidos e fronteira de confiança`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._
- **Should `Dependências HTTP e ids de caminho` be split into smaller, more focused modules?**
  _Cohesion score 0.05297297297297297 - nodes in this community are weakly interconnected._
- **Why does `Tutor AWS (README)` connect `LLD, READMEs e regra de ouro` to `ADRs e campos proibidos (anti-vazamento)`, `Estilo arquitetural (Clean/Hexagonal)`, `Débito técnico e ADR-0016`, `Roadmap e DAS (fases)`, `HLD, índice e ADRs`?**
  _High betweenness centrality (0.019) - this node is a cross-community bridge._