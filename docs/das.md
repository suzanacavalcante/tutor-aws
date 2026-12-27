# DAS: Design Approval Sheet

Registra a rastreabilidade das decisões de arquitetura e a aprovação formal de cada fase. Versão **v1** (issue #10, 2026-11-26): fecha a Fase 0.5, antes de qualquer código. Convenções em [README.md](README.md#convenções).

**Fonte única.** A coluna "Fase / issue" é copiada de [requisitos.md](requisitos.md) (seções 2, 3 e 5; códigos como F1-01 na [seção 8](requisitos.md#8-mapeamento-de-ids-de-issues)); se divergirem, vale `requisitos.md` e o DAS é corrigido. O DAS acrescenta o que `requisitos.md` não tem: decisão, componente, teste e status.

## 1. Matriz de rastreabilidade

Como ler as colunas:

- **ADR / RFC:** os ADRs cuja linha "Requisitos" cita o ID, mais os ADRs citados na própria linha do requisito; a RFC-0001 quando ela cita o ID. Status vigente de cada um na [seção 1.5](#15-adrs-e-rfc).
- **Outras decisões:** as dúvidas (D-), perguntas (Q-) e premissas (P-) citadas na linha do requisito, registradas em [duvidas-em-aberto.md](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) e em [requisitos.md, seção 9](requisitos.md#9-premissas-e-perguntas-em-aberto). Em RF-13, RF-21, RNF-12 e RNF-28, Must sem ADR nem D, aponta também o documento onde está a decisão de desenho.
- **Componente:** derivado das issues: Fase 1 e #76, `study-api`; Fase 2, `mcp-server`; Fase 3, `agent-api`; Fase 4, `eval`; Fase 5, `frontend`; Fase 6, Compose, configuração e segurança; Fase 7, README; Fase 8, `docs/`. Entre parênteses, o módulo quando o ROADMAP já o nomeia.
- **Teste:** "a definir" até a fase que o implementa; nos RNF, entre parênteses, o cenário de qualidade ([requisitos.md, seção 4](requisitos.md#4-cenários-de-qualidade)). O critério de verificação de cada requisito está em `requisitos.md`.
- **Status:** `planejado` (sem código), `implementado` (código no `main`, teste ainda não mostrado) ou `verificado` (teste executado, com a saída no PR da fase).

**RF-19 como uma linha** (encaminhamento da [seção 9.3 de requisitos.md](requisitos.md#93-encaminhamentos-para-outras-issues); proposta desta issue): as cláusulas do RF-19 não têm ID próprio, e a fase/issue (#39, #40, #42) e a verificação (typecheck, lint e build; busca por `dangerouslySetInnerHTML`; teste manual) valem para o conjunto. Dividir criaria IDs (RF-19a...) que não existem na fonte. Na Fase 5, a célula "Teste" lista um teste ou uma instrução manual por cláusula.

### 1.1 Requisitos funcionais

| Requisito | Prioridade | Fase / issue | ADR / RFC | Outras decisões | Componente | Teste | Status |
|---|---|---|---|---|---|---|---|
| RF-01 | Must | F1-03 (#13), F1-04 (#14), F1-09 (#19), F2-02 (#27), F4-01 (#36) | -- | D-02, D-47 | study-api, mcp-server, eval | parcial: `study-api/tests/integration/test_users_and_topics.py` (#19); demais a definir | planejado |
| RF-02 | Must | F1-01 (#11), F1-09 (#19), F2-02 (#27) | -- | D-12 | study-api, mcp-server | parcial: `study-api/tests/integration/test_users_and_topics.py` (#19); demais a definir | planejado |
| RF-03 | Must | F1-08 (#18), F1-13 (#23), F1-16 (#76) | ADR-0010, ADR-0015 | D-12, D-37, D-54, D-58, Q-04 | study-api (`seed/questions.json` e carregador) | `study-api/tests/integration/test_seed.py` (#18, #76 — 130 ativas, `bank_version` 2.0.0, upgrade 65→130), `study-api/tests/unit/test_seed_validation.py` (#23, #76 — 0 avisos); revisão factual humana das 130 questões pendente (ADR-0015, RN-11) | parcial |
| RF-04 | Must | F1-04 (#14), F1-10 (#20), F1-14 (#24), F2-02 (#27) | ADR-0001, RFC-0001 | D-12 | study-api, mcp-server | parcial: `study-api/tests/integration/test_study_endpoints.py` (#20), `study-api/tests/architecture/test_anti_leak.py` (#24); demais a definir | planejado |
| RF-05 | Must | F1-05 (#15) | -- | D-08 | study-api (`rules.py`: `pick_next_questions`) | `study-api/tests/unit/test_pick_next_questions.py` | verificado |
| RF-06 | Must | F1-07 (#17), F1-10 (#20) | ADR-0001, RFC-0001 | D-26 | study-api (`rules.py`: `grade`) | `study-api/tests/unit/test_exam_rules.py`, `study-api/tests/integration/test_study_endpoints.py` | verificado |
| RF-07 | Must | F1-10 (#20), F2-02 (#27), F4-01 (#36) | ADR-0001, ADR-0010, ADR-0013, RFC-0001 | D-26 | study-api, mcp-server, eval | parcial: `study-api/tests/integration/test_study_endpoints.py` (#20); demais a definir | planejado |
| RF-08 | Must | F1-06 (#16), F1-10 (#20), F2-02 (#27) | -- | D-04 | study-api (`rules.py`: `update_leitner`, `next_due`), mcp-server | parcial: `study-api/tests/unit/test_leitner.py` (#16), `study-api/tests/integration/test_study_endpoints.py` (#20); demais a definir | planejado |
| RF-09 | Must | F1-03 (#13), F1-04 (#14), F1-07 (#17), F1-11 (#21), F1-14 (#24), F2-02 (#27), F4-01 (#36) | ADR-0009 | D-07, D-08, D-11, D-51, D-57, D-58, Q-04 | study-api (`rules.py`: `mock_exam_composition`), mcp-server, eval | parcial: `study-api/tests/unit/test_exam_rules.py` (#17), `study-api/tests/architecture/test_anti_leak.py` (#24); demais a definir | planejado |
| RF-10 | Must | F1-04 (#14), F1-07 (#17), F1-10 (#20), F1-11 (#21), F2-02 (#27) | ADR-0009, ADR-0014 | D-03, D-07, D-08, D-09, D-10, D-13, D-49, D-51 | study-api (`rules.py`: `score_exam`), mcp-server | parcial: `study-api/tests/unit/test_exam_rules.py` (#17); demais a definir | planejado |
| RF-11 | Must | F1-12 (#22), F2-02 (#27) | -- | D-06, D-19, D-49, D-52 | study-api, mcp-server | parcial: `study-api/tests/integration/test_progress_endpoint.py` (#22), `study-api/tests/architecture/test_anti_leak.py` (#24), `mcp-server/tests/unit/test_mcp_server.py` (#27 — tool `get_progress`); integração real na #28 | planejado |
| RF-12 | Must | F1-07 (#17), F1-12 (#22) | -- | D-52 | study-api (`rules.py`: `readiness`, `GET /progress`) | `test_exam_rules.py`, `test_progress_endpoint.py` | verificado |
| RF-13 | Must | F1-04 (#14), F1-09 (#19), F1-10 (#20), F1-11 (#21), F1-14 (#24) | -- | [CT-01](dominio/contextos-delimitados.md#ct-01-estudo-httpjson-porta-8001) (erros 404, 422 e 409) | study-api | `test_schemas.py`, `test_users_and_topics.py`, `test_study_endpoints.py`, `test_mock_exam_endpoints.py`, `test_dependencies.py` | verificado |
| RF-14 | Must | F2-01 (#26), F2-02 (#27), F2-03 (#28) | ADR-0001, ADR-0002, ADR-0012, ADR-0013, ADR-0014, RFC-0001 | D-20, D-61 | mcp-server | `mcp-server/tests/unit/test_study_api_client.py` (#26), `test_mcp_server.py`, `test_validators.py` (#27), `test_mcp_tools_contract.py` e `tests/architecture/test_dependencies.py` (#28 — 205 passed, 96% cobertura); pendentes: build/run da imagem e integração real (Fase 6) | parcial |
| RF-15 | Must | F3-05 (#33), F3-06 (#34) | ADR-0006, ADR-0013 | D-01, D-44 | agent-api | parcial: `agent-api/tests/unit/test_tutor_graph.py` (#33 — `StateGraph` 3 nós `recall → agent → remember`, guardas A1/A2/S2, modo cadastro, `submit_mock_exam` montado pelo código, limites de iterações, chamadas e prazo, LLM fake sobre o `mcp-server` real); `test_http_api.py` (#34 — `/chat`, cadastro com vínculo único do `thread_id`, `404`, trava por thread); pendentes: LLM e Redis reais (Fase 6) | parcial |
| RF-16 | Must | F3-05 (#33), F4-01 (#36), F4-03 (#38) | ADR-0001, ADR-0006, RFC-0001 | D-15 | agent-api, eval | parcial: `agent-api/tests/unit/test_tutor_graph.py` (#33 — system prompt versionado `v1.2.0` em pt-BR, regras RF-31/RF-32/RF-35/RN-10, anti-injection e varredura AM-16); eval com LLM real na Fase 4 (#36, #38) | parcial |
| RF-17 | Must | F3-01 (#29), F3-06 (#34) | ADR-0003, ADR-0006 | D-22, D-44 | agent-api | parcial: `agent-api/tests/unit/test_short_memory.py` e `tests/architecture/test_dependencies.py` (#29 — `ShortMemory` Redis + fake, janela, TTL, INV-65, INV-59, DS-03; 69 passed, 93% cobertura); `test_http_api.py` (#34 — carga e gravação no `/chat`, posse `INV-65`, `/history`); pendente: Redis real (Fase 6) | parcial |
| RF-18 | Must | F3-02 (#30), F3-05 (#33) | ADR-0004, RFC-0001 | -- | agent-api | parcial: `agent-api/tests/unit/test_long_memory.py` e `tests/architecture/test_dependencies.py` (#30 — `LongMemory` Mem0 + fake, filtro `FN-02`, degradação `RNF-08`, manutenção `D-46`/`RNF-30`, prazos, `user_id` validado e smoke dos provedores; suíte da `agent-api`: 154 passed, 94% cobertura); integração no grafo na #33 e validação manual pt-BR (`Q-05`) | parcial |
| RF-19 | Must | F5-01 (#39), F5-02 (#40), #129, F5-05 (#131), F5-04 (#42) | -- | D-01, D-49, D-55 | frontend | parcial: `frontend/tests/chat-route.test.ts` (#39 — proxy `POST /api/chat`, cadastro sem `user_id` e repasse do devolvido) e `chat-state.test.ts`, `send-message.test.ts`, `chat-client.test.ts`, `user-storage.test.ts`, `chat-view.test.tsx` (#40 — cadastro grava o `user_id` no campo e no `localStorage`, aviso "anote seu código", thread, badges) e `signup.test.ts`, `login.test.ts`, `user-check.test.ts`, `suggestions.test.ts` e `chat-view.test.tsx` (#131 — painel com estado vazio, chips, abas, nome escapado) e `login-view.test.tsx` (#129 — formulário de primeiro acesso monta a mensagem delimitada e vai pelo chat, `user_id` devolvido gravado, entrada por código conferida); fluxo no navegador conferido com `agent-api` falsa, sem LLM real | parcial |
| RF-20 | Must | F5-03 (#41), F3-06 (#34, `GET /progress/{user_id}`) | ADR-0012 | D-05, D-19, D-52, D-53, D-56 | agent-api, frontend | parcial: `agent-api/tests/unit/test_http_api.py` (#34 — `GET /progress/{user_id}` pela tool MCP fora do LLM, `503` sem tools, tradução de erros e repasse do payload); `frontend/tests/progress-panel.test.tsx`, `progress-format.test.ts` e `load-progress.test.ts` (#41 — barras com texto, só pontuadas, contagem regressiva, tempo restante pelo `server_time`, fila, histórico de simulados com aviso de estimativa e repetidas, faixas, estados novo, sem data, passada e erro; mutação manual das regras de formatação); fluxo no navegador com a `study-api` real e a `agent-api` falsa; a sequência de dias de estudo ficou fora (o contrato não traz o dado) | parcial |
| RF-21 | Must | F4-01 (#36), F4-02 (#37), F4-03 (#38) | -- | [ROADMAP, Fase 4](../ROADMAP.md#fase-4-eval-e2e-com-bdd) | eval | parcial: `eval/dataset.json`, `eval/dataset.schema.json`, `eval/features/*.feature` e `eval/tests/test_dataset_validation.py` (#36 — 17 cenários + paridade Gherkin); `eval/scoring.py` e `eval/tests/test_scoring.py` (#37 — função pura, normalização Unicode, `forbid_tools`, vazamento de gabarito, RNF-02 e texto livre); runner `eval/run_eval.py`, `eval/tests/test_run_eval.py` e os campos aditivos do `/chat` (`agent-api/tests/unit/test_tool_trace.py` e `test_http_api.py`) (#38); execução com modelo real (Ollama/Bedrock), PostgreSQL, Redis e Langfuse reais e registro do cenário de pressão (`D-41`) **não atendidos**; cenários 10 e 16 não verificados (`setup` não aplicado) | parcial |
| RF-22 | Could | EXT-01 (#52) | -- | -- | extensão | a definir | planejado |
| RF-23 | Could | EXT-02 (#53) | -- | -- | extensão | a definir | planejado |
| RF-24 | Could | EXT-03 (#54) | -- | -- | extensão | a definir | planejado |
| RF-25 | Could | EXT-04 (#55) | -- | -- | extensão | a definir | planejado |
| RF-26 | Could | EXT-05 (#56) | -- | -- | extensão | a definir | planejado |
| RF-27 | Could | EXT-06 (#57) | -- | -- | extensão | a definir | planejado |
| RF-28 | Should (prioridade: premissa) | F1-03 (#13), F1-10 (#20), F1-12 (#22) | -- | D-26, D-53 | study-api | `test_study_endpoints.py`, `test_progress_endpoint.py` | verificado |
| RF-29 | Should (prioridade: premissa) | F1-03 (#13), F1-11 (#21), F3-06 (#34), F5-03 (#41) | ADR-0014 | D-07, D-49, D-50 | study-api, agent-api, frontend | parcial: `study-api/tests/integration/test_mock_exam_endpoints.py` (#21) e `agent-api/tests/unit/test_autosubmit.py` (#34 — tarefa periódica de 30 s com `Clock` injetável enviando rascunho completo vencido via MCP `finish_mode="automatic"`); frontend na #41 | parcial |
| RF-30 | Should (prioridade: premissa) | F1-11 (#21), F1-12 (#22), F5-03 (#41) | -- | D-09, D-13, D-49, D-51, D-56 | study-api, frontend | parcial: `study-api/tests/integration/test_mock_exam_endpoints.py` (#21), `test_progress_endpoint.py` e `test_progress_revisao_pr99.py` (#22); frontend (#41) a definir | planejado |
| RF-31 | Should (prioridade: premissa) | F1-08 (#18), F1-11 (#21), F1-13 (#23), F1-16 (#76), F2-02 (#27), F3-05 (#33), F4-01 (#36), F7-01 (#48) | -- | D-54, D-58, Q-04 | study-api, mcp-server, agent-api, eval, README | parcial: `test_seed.py` (#18, #76 — 130 ativas), `test_mock_exam_endpoints.py` (#21), `test_seed_validation.py` (#23, #76); demais a definir | planejado |
| RF-32 | Should (prioridade: premissa) | F1-07 (#17), F1-11 (#21), F1-12 (#22), F2-02 (#27), F3-05 (#33), F4-01 (#36), F5-03 (#41) | ADR-0009, ADR-0015 | D-51, D-59 | study-api, mcp-server, agent-api, eval, frontend | parcial: `study-api/tests/unit/test_exam_rules.py` (#17), `test_progress_endpoint.py` (#22); demais a definir | planejado |
| RF-33 | Should (prioridade: premissa) | F1-18 (#85), F7-01 (#48) | ADR-0015 | -- | study-api (`app/cli/bank_report.py`), README | parcial: `study-api/tests/integration/test_bank_report.py` e `test_bank_report_postgres.py` (#85; pula sem `DATABASE_URL` de PostgreSQL); README do sistema na #48. Estado parcial: para `verificado` faltam: revisão do tech lead e do QA sobre o PR #108 e a execução do teste em PostgreSQL 16 por quem revalida | planejado |
| RF-34 | Should (prioridade: premissa) | F1-18 (#85) | ADR-0015 | D-37, D-60 | study-api (`app/domain/rules.py`, `app/cli/bank_report.py`) | parcial: `study-api/tests/unit/test_bank_report_rules.py`, `study-api/tests/integration/test_bank_report.py` e `test_bank_report_postgres.py` (#85). Estado parcial: para `verificado` faltam: revisão do tech lead e do QA sobre o PR #108 e a execução do teste em PostgreSQL 16 por quem revalida | planejado |
| RF-35 | Should (prioridade: premissa) | F2-04 (#86), F3-05 (#33), F4-01 (#36) | ADR-0013, ADR-0017 | D-26, D-37, D-61 | study-api (`POST /users/{id}/question-reports`, `question_reports`, relatório do banco), mcp-server (`report_question`), agent-api, eval | parcial: `study-api/tests/integration/test_question_reports.py`, `test_anti_leak.py` e `mcp-server/tests/unit/test_mcp_tools_contract.py` (#86); system prompt na #33 e eval na #36 | planejado |
| RF-36 | Should (prioridade: premissa) | F1-17 (#84), F1-08 (#18), F1-16 (#76) | ADR-0010, ADR-0015 | D-37, D-54, D-63 | study-api, `tools/question-drafts/` (verificador de links fora dos serviços) | `tools/question-drafts/tests/test_source_checker.py` (#84, HTTP simulado: 200, 404, redirect, erro de rede) | verificado |
| RF-37 | Should (prioridade: premissa) | F5-07 (#133) | ADR-0018 | -- | study-api, frontend (passa pelo mcp-server e pela agent-api sem mudança) | `study-api/tests/unit/test_study_plan.py` (#133 — tabela de casos e mutação manual das regras), `study-api/tests/integration/test_study_plan_endpoint.py` (contrato: determinismo, muda com o progresso, sem campos proibidos), `mcp-server/tests/unit/test_study_plan_passthrough.py`, `frontend/tests/study-plan.test.tsx`; fluxo no navegador com a `study-api` real e a `agent-api` falsa | parcial |

### 1.2 Requisitos não funcionais

O RNF-22 e o RC-05 valem para os quatro serviços (D-39, ADR-0008).

| Requisito | Prioridade | Fase / issue | ADR / RFC | Outras decisões | Componente | Teste (cenário) | Status |
|---|---|---|---|---|---|---|---|
| RNF-01 | Must | F1-04 (#14), F1-14 (#24), F2-03 (#28), F4-01 (#36) | ADR-0001, ADR-0005, ADR-0008, RFC-0001 | -- | study-api, mcp-server, eval | parcial: `test_schemas.py` (#14), `test_anti_leak.py` (#24); `mcp-server` (#28) e `eval` (#36) a definir (QA-05) | planejado |
| RNF-02 | Must | F3-05 (#33), F4-01 (#36) | ADR-0001, ADR-0010, ADR-0013, ADR-0015, RFC-0001 | -- | agent-api, eval | a definir (QA-12) | planejado |
| RNF-03 | Must | F6-03 (#45), F6-04 (#46), F3-03 (#31) | ADR-0007, ADR-0011 | D-25 | agent-api, Compose e configuração, segurança (análise estática e auditoria) | a definir (QA-14) | planejado |
| RNF-04 | Must | F1-04 (#14), F3-06 (#34), F5-02 (#40), F5-04 (#42), F6-04 (#46) | RFC-0001 | -- | study-api, agent-api, frontend, segurança (análise estática e auditoria) | parcial: `frontend/tests/chat-view.test.tsx` (#40 — `reply`, mensagens, tools e `user_id` escapados, sem imagem, link nem HTML; sem Markdown); `frontend/tests/security-source.test.ts` (#42 — sem `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `<img>`, `<a>` nem `NEXT_PUBLIC_` no código; URL da agent-api só em código de servidor), `security-headers.test.ts` (CSP com nonce, sem `unsafe-inline`), `rate-limit.test.ts` e `rate-limit-routes.test.ts` (limite de tentativas), `security-wiring.test.ts` (CSP no `proxy.ts` e cabeçalhos no `next.config.ts`); cabeçalhos e CSP conferidos no navegador, sem violação; demais a definir (QA-01, QA-08, QA-17) | parcial |
| RNF-05 | Must | F3-05 (#33), F3-07 (#35), #9 (threat model) | ADR-0001, ADR-0002, ADR-0006, ADR-0012, ADR-0013, RFC-0001 | D-01, D-27, D-41 | threat model, agent-api | parcial: `agent-api/tests/unit/test_tutor_graph.py` (#33 — sobrescrita única de `user_id` no nó de guarda sob ataque de LLM fake, QA-06/AM-06) e `test_resilience.py` (#35 — o mesmo ataque na borda HTTP `/chat`); sem LLM real (Fase 4) | parcial |
| RNF-06 | Must | F1-08 (#18), F1-10 (#20), F1-11 (#21) | ADR-0008, ADR-0010, ADR-0013 | P-11 | study-api | `test_seed.py`, `test_study_endpoints.py`, `test_mock_exam_endpoints.py` (QA-11) | verificado |
| RNF-07 | Should | F5-01 (#39), F3-06 (#34) | ADR-0002, ADR-0011, ADR-0012, RFC-0001 | D-42 | agent-api, frontend | parcial: `frontend/tests/chat-route.test.ts` e `progress-route.test.ts` (#39 — só as duas rotas, sem CORS; bundle sem URL interna conferido por busca em `.next/static`, de novo na #42 com `server-only` e varredura do código-fonte em `security-source.test.ts`); portas no Compose na #44 | parcial |
| RNF-08 | Must | F3-02 (#30), F3-03 (#31), F3-07 (#35) | ADR-0004, ADR-0006, ADR-0007 | -- | agent-api | `agent-api/tests/unit/test_long_memory.py` (#30), `test_observability.py` (#31) e `test_resilience.py` (#35 — adaptadores reais com SDK falso levantando exceção: `/chat` responde `200`; QA-02, QA-03; sem servidores reais) | verificado |
| RNF-09 | Must | F2-01 (#26), F2-03 (#28), F3-07 (#35) | -- | P-03, Q-02 | mcp-server, agent-api | parcial: `mcp-server/tests/unit/test_study_api_client.py` (#26); demais a definir (QA-01) | planejado |
| RNF-10 | Must | F3-04 (#32), F3-07 (#35), F6-02 (#44) | ADR-0002, ADR-0005, ADR-0012 | D-20 | agent-api, Compose e configuração | parcial: `agent-api/tests/unit/test_mcp_tools_loader.py` (#32 — carga não bloqueante com retry/backoff contra `FastMCP` em processo, `tools_loaded` no `/health`, `503` em `/chat` e `/progress`, chamada direta fora do laço do LLM e recarga após queda); validação real entre containers no Compose na #44 (QA-04) | parcial |
| RNF-11 | Must | F3-01 (#29), F3-07 (#35) | ADR-0003, ADR-0014 | D-03, D-27, D-48, Q-03 | agent-api | `agent-api/tests/unit/test_short_memory.py` (#29) e `test_resilience.py` (#35 — Redis fora na borda HTTP: sem histórico, `next_questions`/`submit_answer`/`submit_mock_exam` fora da A1, `/history` 503; QA-07) | verificado |
| RNF-12 | Must | F3-06 (#34), F3-07 (#35) | -- | P-02, [system design, seções 4 e 5](arquitetura/system-design.md#5-falhas-e-degradação) | agent-api | `agent-api/tests/unit/test_http_api.py` (#34) e `test_resilience.py` (#35 — erro de LLM retorna `502` sem vazamento; timeout de turno devolve fallback amigável; QA-08) | verificado |
| RNF-13 | Must | F1-10 (#20), F1-12 (#22), F1-15 (#25) | -- | Q-04 | study-api | `test_study_endpoints.py`, `test_progress_revisao_pr99.py` (parcial: sem N+1 comprovado: 10 SELECT fixos com 3000 tentativas); p95 < 300 ms sob carga (QA-09) **não medido** | implementado |
| RNF-14 | Should | F3-05 (#33), F3-06 (#34), F3-03 (#31) | ADR-0006 | D-25, D-28 | agent-api | a definir (QA-10) | planejado |
| RNF-15 | Must | F1-02 (#12), F1-05 (#15) a F1-07 (#17), F1-14 (#24) | ADR-0005, ADR-0008, ADR-0009, RFC-0001 | -- | study-api | `test_dependencies.py` (#12, #24), `test_pick_next_questions.py`, `test_leitner.py`, `test_exam_rules.py` | verificado |
| RNF-16 | Should | F1-05 (#15), F1-15 (#25), F2-03 (#28), F3-07 (#35) | -- | -- | study-api, mcp-server, agent-api | `study-api`: 97% cobertura (#25/#85); `mcp-server`: 205 passed, 96% cobertura (#28); `agent-api`: 474 passed, 95% cobertura global (#35, Python 3.13 local) | verificado |
| RNF-17 | Must | F1-07 (#17), F2-03 (#28), F3-07 (#35) | ADR-0005, ADR-0015 | -- | study-api, mcp-server, agent-api | `study-api` (SQLite em memória), `mcp-server` (HTTP mockado, #28) e `agent-api` (fakes + `FastMCP` em processo via `ASGITransport`, sem serviços externos, #35) | verificado |
| RNF-18 | Must | F3-03 (#31) | ADR-0007 | -- | agent-api | parcial: `agent-api/tests/unit/test_observability.py` (#31, SDK real contra servidor HTTP local: `session_id`/`user_id`/tags, tokens, eventos `guard_blocked` e S2 no trace do turno, mascaramento e prazos); ligado no grafo e no `/chat` (#33, #34), com os callbacks do trace conferidos em `test_resilience.py` (#35); falta validar na UI do servidor v2 na Fase 6 (QA-03) | parcial |
| RNF-19 | Must | F1-09 (#19), F3-06 (#34), F6-02 (#44) | ADR-0002 | -- | study-api, agent-api, Compose e configuração | a definir (QA-04) | planejado |
| RNF-20 | Must | F6-01 (#43), F6-02 (#44), F6-03 (#45) | ADR-0005, ADR-0007, ADR-0011, ADR-0020 | D-21 | Compose e configuração, `infra/postgres-init/` | parcial: `infra/scripts/verify-postgres-init.sh` (#43 — Postgres novo com Docker: 3 bancos e usuários, `vector` só no `memory`, isolamento, idempotência, correção de desvios, entradas inválidas, `POSTGRES_DB` fora do padrão e senha fora do log, 104 verificações); Compose e `/health` na #44 (a definir, QA-14) | parcial |
| RNF-21 | Must | F1-01 (#11), F6-03 (#45) | ADR-0011 | -- | study-api (`exam_spec.py`, `.env.example`), Compose e configuração | `study-api/tests/unit/test_exam_spec.py` (parte de `exam_spec`); demais a definir (QA-14) | planejado |
| RNF-22 | Should | F1-02 (#12), F1-14 (#24), F1-15 (#25), F2-03 (#28), F3-02 (#30), F3-07 (#35), F5-04 (#42), F6-04 (#46) | ADR-0004, ADR-0008, ADR-0010 | D-24, D-39 | study-api, mcp-server, agent-api, frontend, segurança (análise estática e auditoria) | parcial: `study-api/tests/architecture/test_dependencies.py` (#12, #24), `mcp-server/tests/architecture/test_dependencies.py` (#28) e `agent-api/tests/architecture/test_dependencies.py` (#29–#35 — regra 4 do estilo arquitetural, exceção LangGraph só em `tutor_graph.py` e autotestes negativos); frontend: `no-restricted-imports` no `eslint.config.mjs` e `frontend/tests/architecture-lint.test.ts` (#42 — 70 casos com o ESLint real, inclusive `import()` dinâmico (qualquer profundidade, `..` no meio, template literal, argumento não literal) e import sem subcaminho: import proibido falha, permitido passa; raízes de composição no ADR-0019) | verificado |
| RNF-23 | Should | F6-04 (#46) | -- | -- | segurança (análise estática e auditoria) | a definir | planejado |
| RNF-24 | Should | F3-01 (#29), F3-02 (#30), F3-05 (#33) | ADR-0003, ADR-0004, ADR-0006, ADR-0014, RFC-0001 | D-48, Q-06 | agent-api | a definir (QA-13) | planejado |
| RNF-25 | Must | F1-08 (#18), F3-05 (#33), F4-01 (#36), F6-03 (#45) | ADR-0010 | -- | study-api, agent-api, eval, Compose e configuração | a definir (QA-15) | planejado |
| RNF-26 | Should | F6-01 (#43), F6-02 (#44) | ADR-0003, ADR-0005, ADR-0011, ADR-0020 | D-21 | Compose e configuração, `infra/postgres-init/` | parcial: init do Postgres idempotente e reexecutável (#43, `verify-postgres-init.sh`); o restante na #44 (a definir, QA-16) | parcial |
| RNF-27 | Must | F7-01 (#48) | ADR-0005, ADR-0009 | -- | README | a definir | planejado |
| RNF-28 | Must | F1-15 (#25), F2-03 (#28), F3-07 (#35), F5-04 (#42), F7-01 (#48) | -- | [DoD do ROADMAP](../ROADMAP.md#definition-of-done-dod-comum-a-todas-as-fases) | study-api, mcp-server, agent-api, frontend, README | parcial: DoD cumprido na Fase 1 (`study-api`, #25) e Fase 2 (`mcp-server`, #28); Fase 3 (`agent-api`, #35) implementada, aguardando aprovação; Fases 5 e 7 a definir | parcial |
| RNF-29 | Should | F6-05 (#47), F8-01 (#49), F8-03 (#51) | -- | -- | docs | a definir | planejado |
| RNF-30 | Should | F6-04 (#46), F7-01 (#48) | -- | D-43, D-53 | segurança (análise estática e auditoria), README | a definir | planejado |

### 1.3 Regras de negócio

As invariantes (INV-) não entram na matriz: o destino de cada uma está em [agregados-e-invariantes.md, seção 5](dominio/agregados-e-invariantes.md#5-invariantes-por-issue-da-fase-1).

| Regra | Fase / issue | ADR / RFC | Outras decisões | Componente | Teste | Status |
|---|---|---|---|---|---|---|
| RN-01 | F1-01 (#11) | ADR-0009 | -- | study-api (`exam_spec.py`) | `study-api/tests/unit/test_exam_spec.py` | verificado |
| RN-02 | F1-06 (#16) | -- | D-04 | study-api (`rules.py`: `update_leitner`) | `study-api/tests/unit/test_leitner.py` | verificado |
| RN-03 | F1-07 (#17) | ADR-0009 | D-09 | study-api (`rules.py`: `score_exam`) | `study-api/tests/unit/test_exam_rules.py` | verificado |
| RN-04 | F1-07 (#17) | -- | -- | study-api (`rules.py`: `grade`) | `study-api/tests/unit/test_exam_rules.py` | verificado |
| RN-05 | F1-07 (#17), F1-11 (#21) | -- | D-58, Q-04 | study-api (`rules.py`: `mock_exam_composition`) | `test_exam_rules.py`, `test_mock_exam_endpoints.py` | verificado |
| RN-06 | F1-10 (#20), F1-11 (#21) | -- | D-08 | study-api | `test_study_endpoints.py`, `test_mock_exam_endpoints.py` | verificado |
| RN-07 | F1-05 (#15) | -- | -- | study-api (`rules.py`: `pick_next_questions`) | `study-api/tests/unit/test_pick_next_questions.py` | verificado |
| RN-08 | F1-08 (#18), F3-05 (#33) | ADR-0010, ADR-0015 | -- | study-api, agent-api | a definir | planejado |
| RN-09 | F1-04 (#14), F1-10 (#20) | ADR-0001 | -- | study-api | `study-api/tests/unit/test_schemas.py`, `study-api/tests/integration/test_study_endpoints.py` | verificado |
| RN-10 | F1-01 (#11), F1-03 (#13), F1-04 (#14), F1-07 (#17), F1-08 (#18), F1-11 (#21), F1-12 (#22), F1-14 (#24), F1-16 (#76), F4-01 (#36) | ADR-0009 | D-04, D-05, D-11, D-13, D-51, D-52, D-57, D-58 | study-api, eval | parcial: `study-api/tests/unit/test_exam_rules.py` (#17), `test_progress_endpoint.py` e `test_progress_revisao_pr99.py` (#22), `study-api/tests/architecture/test_anti_leak.py` (#24); demais a definir | planejado |
| RN-11 | F1-08 (#18), F1-13 (#23), F1-16 (#76) | ADR-0015 | D-12 | study-api | parcial: `study-api/tests/unit/test_seed_validation.py` (#23, #76 — 130 ativas, itens 4, 6 e 7 + equilíbrio de letras); revisão factual humana das 130 questões (lotes 1 e 2) pendente | planejado |
| RN-12 | F1-08 (#18), F1-13 (#23), F1-16 (#76), F1-17 (#84) | ADR-0010, ADR-0015 | D-54 | study-api, `tools/question-drafts/` (fora dos serviços) | `test_seed.py` (#18), `test_seed_validation.py` (#23), `tools/question-drafts/tests/` (#84: `draft: true`, `.gitignore`, revisor só suspeitas) | verificado |

### 1.4 Restrições

| Restrição | Origem | ADR / RFC |
|---|---|---|
| RC-01 | Especificação do produto | ADR-0002, ADR-0003, ADR-0004, ADR-0005, ADR-0006, ADR-0007, ADR-0011 |
| RC-02 | Especificação; issue #18 | ADR-0010, ADR-0015, RFC-0001 |
| RC-03 | Especificação; issues #17, #41, #48, #73 | ADR-0009 |
| RC-04 | Especificação | ADR-0001, ADR-0009, ADR-0010, ADR-0013, ADR-0015, RFC-0001 |
| RC-05 | ROADMAP; ADR-0008 | ADR-0008 |
| RC-06 | Especificação | ADR-0005 |
| RC-07 | Especificação (autenticação é extensão); issue #46 | ADR-0011 |
| RC-08 | ROADMAP; [docs/README.md](README.md) | -- |

### 1.5 ADRs e RFC

Todos aceitos. Os trechos defasados por decisões posteriores estão em [README.md, Defasagens conhecidas](README.md#defasagens-conhecidas-de-documentos-aceitos); ADR aceito não se edita.

| Decisão | Status vigente | Requisitos (linha "Requisitos" do ADR) | Componentes | Defasagem registrada |
|---|---|---|---|---|
| [ADR-0001](adr/0001-correcao-e-gabarito-fora-do-llm.md) | aceito | RC-04, RF-04, RF-06, RF-07, RF-14, RF-16, RN-09, RNF-01, RNF-02, RNF-05 | study-api, mcp-server, agent-api | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0002](adr/0002-mcp-como-camada-de-tools.md) | aceito | RC-01, RF-14, RNF-05, RNF-07, RNF-10, RNF-19 | mcp-server, agent-api | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0003](adr/0003-redis-para-memoria-curta.md) | aceito | RC-01, RF-17, RNF-11, RNF-24, RNF-26 | agent-api, Redis | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0004](adr/0004-mem0-e-pgvector-para-memoria-longa.md) | aceito | RC-01, RF-18, RNF-08, RNF-22, RNF-24 | agent-api, Mem0, PostgreSQL (pgvector) | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0005](adr/0005-servicos-separados-com-contextos-delimitados.md) | aceito | RC-01, RC-06, RNF-01, RNF-10, RNF-15, RNF-17, RNF-20, RNF-26, RNF-27 | os quatro serviços | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0006](adr/0006-langgraph-com-grafo-de-3-nos.md) | aceito | RC-01, RF-15, RF-16, RF-17, RNF-05, RNF-08, RNF-14, RNF-24 | agent-api | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0007](adr/0007-observabilidade-com-langfuse.md) | aceito | RC-01, RNF-03, RNF-08, RNF-18, RNF-20 | agent-api, Langfuse | não |
| [ADR-0008](adr/0008-estilo-interno-clean-hexagonal.md) | aceito | RC-05, RNF-01, RNF-06, RNF-15, RNF-22 | os quatro serviços | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0009](adr/0009-nota-do-simulado-como-estimativa-linear.md) | aceito (2026-11-25) | RC-03, RC-04, RF-09, RF-10, RN-01, RN-03, RN-10, RNF-15, RNF-27 | study-api | não |
| [ADR-0010](adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md) | aceito | RC-02, RC-04, RF-03, RF-07, RN-08, RNF-02, RNF-06, RNF-22, RNF-25 | study-api (seed) | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0011](adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) | aceito | RC-01, RC-07, RNF-03, RNF-07, RNF-20, RNF-21, RNF-26 | Terraform (AWS), Compose | não |
| [ADR-0012](adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md) | aceito por delegação em 2026-11-25 (aprovado por quem responde pelo projeto em 2026-11-25) | RF-14, RF-20, RNF-05, RNF-07, RNF-10 | agent-api, mcp-server | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) | aceito por delegação em 2026-11-25 (aprovado por quem responde pelo projeto em 2026-11-25) | RC-04, RF-07, RF-15, RNF-02, RNF-05, RNF-06 | agent-api (nó de guarda) | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0014](adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md) | aceito por delegação em 2026-11-25 (aprovado por quem responde pelo projeto em 2026-11-25) | RF-10, RF-29, RNF-11, RNF-24 | agent-api, Redis | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0015](adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) | aceito (2026-11-26) | RC-02, RC-04, RF-03, RF-32, RF-33, RF-36, RN-08, RN-11, RN-12, RNF-02, RNF-17 | ferramenta de rascunhos (fora dos serviços), study-api (seed) | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |
| [ADR-0018](adr/0018-cronograma-calculado-pela-study-api-dentro-do-progresso.md) | proposto (2026-12-21) | RF-37, RF-11, RNF-01, RNF-07, RNF-22, FN-06 | study-api, frontend | não |
| [ADR-0020](adr/0020-init-do-postgres-por-script-shell-idempotente.md) | proposto (2026-12-25) | RNF-20, RNF-26, RNF-03, RNF-21, D-21, D-32, AM-19 | infra (Postgres) | não |
| [ADR-0021](adr/0021-compose-com-duas-redes-ollama-por-perfil-e-langfuse-fixado.md) | proposto (2026-12-26) | RNF-20, RNF-19, RNF-07, RNF-26, RNF-03, RNF-21, D-21, D-32, D-42, AM-04, AM-27, AM-29 | infra (Compose), `infra/scripts/verify-compose.sh` | não |
| [ADR-0019](adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md) | proposto (2026-12-25), aguardando aprovação | RNF-04, RNF-07, RNF-22, RNF-28, D-24, D-38, AM-22 | frontend | não |
| [ADR-0016](adr/0016-consistencia-e-concorrencia-na-study-api.md) | aceito (2026-12-02), pendente de conferência por quem responde pelo projeto na aprovação do fechamento da Fase 1 | RF-10, RF-12, RF-13, RNF-13, RNF-28, INV-54 | study-api | não |
| [RFC-0001](rfc/0001-llm-como-componente-nao-confiavel.md) | aceita por delegação em 2026-11-25 (aprovada por quem responde pelo projeto em 2026-11-25); registro no ADR-0013 | (citados) RC-02, RC-04, RF-04, RF-06, RF-07, RF-14, RF-16, RF-18, RNF-01, RNF-02, RNF-04, RNF-05, RNF-07, RNF-15, RNF-24 | agent-api, mcp-server, study-api | [sim](README.md#defasagens-conhecidas-de-documentos-aceitos) |

### 1.6 Issues

Índice reverso da matriz: para cada issue, os requisitos cuja coluna "Fase / issue" a cita. As issues da Fase 0.5 entregam documentos, não requisitos.

| Issue | Código | Requisitos que a citam (RF, RNF, RN) | Observação |
|---|---|---|---|
| #1 | F0.5-01 | -- | Fase 0.5 (concluída): estrutura de `docs/` e templates |
| #2 | F0.5-02 | -- | Fase 0.5 (concluída): [requisitos.md](requisitos.md) |
| #3 | F0.5-03 | -- | Fase 0.5 (concluída): [domínio](dominio/README.md) (storytelling, Event Storming, glossário) |
| #4 | F0.5-04 | -- | Fase 0.5 (concluída): [contextos delimitados](dominio/contextos-delimitados.md) |
| #5 | F0.5-05 | -- | Fase 0.5 (concluída): [estilo arquitetural](arquitetura/estilo-arquitetural.md), ADR-0008 |
| #6 | F0.5-06 | -- | Fase 0.5 (concluída): [HLD](hld.md) |
| #7 | F0.5-07 | -- | Fase 0.5 (concluída): ADR-0001 a ADR-0011 |
| #8 | F0.5-08 | -- | Fase 0.5 (concluída): RFC-0001, ADR-0012 a ADR-0014 |
| #9 | F0.5-09 | RNF-05 | Fase 0.5 (concluída): [threat model](seguranca/threat-model.md) |
| #10 | F0.5-10 | -- | Fase 0.5 (aberta): este DAS |
| #11 | F1-01 | RF-02, RNF-21, RN-01, RN-10 |  |
| #12 | F1-02 | RNF-15, RNF-22 |  |
| #13 | F1-03 | RF-01, RF-09, RF-28, RF-29, RN-10 |  |
| #14 | F1-04 | RF-01, RF-04, RF-09, RF-10, RF-13, RNF-01, RNF-04, RN-09, RN-10 |  |
| #15 | F1-05 | RF-05, RNF-15, RNF-16, RN-07 |  |
| #16 | F1-06 | RF-08, RNF-15, RN-02 |  |
| #17 | F1-07 | RF-06, RF-09, RF-10, RF-12, RF-32, RNF-15, RNF-17, RN-03, RN-04, RN-05, RN-10 |  |
| #18 | F1-08 | RF-03, RF-31, RF-36, RNF-06, RNF-25, RN-08, RN-10, RN-11, RN-12 |  |
| #19 | F1-09 | RF-01, RF-02, RF-13, RNF-19 |  |
| #20 | F1-10 | RF-04, RF-06, RF-07, RF-08, RF-10, RF-13, RF-28, RNF-06, RNF-13, RN-06, RN-09 |  |
| #21 | F1-11 | RF-09, RF-10, RF-13, RF-29, RF-30, RF-31, RF-32, RNF-06, RN-05, RN-06, RN-10 |  |
| #22 | F1-12 | RF-11, RF-12, RF-28, RF-30, RF-32, RNF-13, RN-10 |  |
| #23 | F1-13 | RF-03, RF-31, RN-11, RN-12 |  |
| #24 | F1-14 | RF-04, RF-09, RF-13, RNF-01, RNF-15, RNF-22, RN-10 |  |
| #25 | F1-15 | RNF-13, RNF-16, RNF-22, RNF-28 |  |
| #26 | F2-01 | RF-14, RNF-09 |  |
| #27 | F2-02 | RF-01, RF-02, RF-04, RF-07, RF-08, RF-09, RF-10, RF-11, RF-14, RF-31, RF-32, RF-35 |  |
| #28 | F2-03 | RF-14, RNF-01, RNF-09, RNF-16, RNF-17, RNF-22, RNF-28 |  |
| #29 | F3-01 | RF-17, RNF-11, RNF-24 |  |
| #30 | F3-02 | RF-18, RNF-08, RNF-22, RNF-24 |  |
| #31 | F3-03 | RNF-03, RNF-08, RNF-14, RNF-18 |  |
| #32 | F3-04 | RNF-10 |  |
| #33 | F3-05 | RF-15, RF-16, RF-18, RF-31, RF-32, RF-35, RNF-02, RNF-05, RNF-14, RNF-24, RNF-25, RN-08 |  |
| #34 | F3-06 | RF-15, RF-17, RF-20, RF-29, RNF-04, RNF-07, RNF-12, RNF-14, RNF-19 |  |
| #35 | F3-07 | RNF-05, RNF-08, RNF-09, RNF-10, RNF-11, RNF-12, RNF-16, RNF-17, RNF-22, RNF-28 |  |
| #36 | F4-01 | RF-01, RF-07, RF-09, RF-16, RF-21, RF-31, RF-32, RF-35, RNF-01, RNF-02, RNF-25, RN-10 |  |
| #37 | F4-02 | RF-21 |  |
| #38 | F4-03 | RF-16, RF-21 |  |
| #39 | F5-01 | RF-19, RNF-07 |  |
| #40 | F5-02 | RF-19, RNF-04 |  |
| #41 | F5-03 | RF-20, RF-29, RF-30, RF-32 |  |
| #133 | F5-07 | RF-37 |  |
| #42 | F5-04 | RF-19, RNF-04, RNF-07, RNF-22, RNF-28 | ADR-0019 |
| #43 | F6-01 | RNF-20, RNF-26, RNF-03, RNF-21 | ADR-0020: `infra/postgres-init/` (script e README) e `infra/scripts/verify-postgres-init.sh` |
| #44 | F6-02 | RNF-10, RNF-19, RNF-20, RNF-26, RNF-07, RNF-03, RNF-21 | ADR-0021: `docker-compose.yml`, `.env.example` e [execucao-compose.md](execucao-compose.md) |
| #45 | F6-03 | RNF-03, RNF-20, RNF-21, RNF-25 |  |
| #46 | F6-04 | RNF-03, RNF-04, RNF-22, RNF-23, RNF-30 |  |
| #47 | F6-05 | RNF-29 |  |
| #48 | F7-01 | RF-31, RF-33, RNF-27, RNF-28, RNF-30 |  |
| #49 | F8-01 | RNF-29 |  |
| #50 | F8-02 | -- | desenho de evolução (Won't desta versão, seção 6 de requisitos.md) |
| #51 | F8-03 | RNF-29 |  |
| #52 | EXT-01 | RF-22 | extensão (Could) |
| #53 | EXT-02 | RF-23 | extensão (Could) |
| #54 | EXT-03 | RF-24 | extensão (Could) |
| #55 | EXT-04 | RF-25 | extensão (Could) |
| #56 | EXT-05 | RF-26 | extensão (Could) |
| #57 | EXT-06 | RF-27 | extensão (Could) |
| #63 | F0.5-11 | -- | Fase 0.5 (concluída): [system design](arquitetura/system-design.md) |
| #64 | F0.5-12 | -- | Fase 0.5 (concluída): [cloud AWS](arquitetura/cloud-aws.md), ADR-0011 |
| #65 | F6.5-01 | -- | ADR-0011; sem RF/RNF próprio |
| #66 | F6.5-02 | -- | ADR-0011; sem RF/RNF próprio |
| #67 | F6.5-03 | -- | ADR-0011; sem RF/RNF próprio |
| #73 | F0.5-13 | -- | Fase 0.5 (concluída): RN-10, RF-31, ADR-0009 revisto |
| #76 | F1-16 | RF-03, RF-31, RF-36, RN-10, RN-11, RN-12 |  |
| #80 | F0.5-14 | -- | Fase 0.5 (concluída): RF-32 a RF-36, RN-11, RN-12, ADR-0015 |
| #84 | F1-17 | RF-36, RN-11, RN-12, RC-02, RNF-03, RNF-17 | Ferramenta local de rascunhos, revisor Bedrock/Ollama e verificador de fontes (`tools/question-drafts/`) |
| #85 | F1-18 | RF-33, RF-34, RNF-07, RNF-30, RC-07 | Relatório do banco somente leitura via CLI (`python -m app.cli.bank_report`) |
| a abrir | -- | RF-33, RF-34, RF-35, RF-36, RN-12 | issues previstas em requisitos.md (relatório do banco, reporte, ferramenta de rascunhos e fontes) |

### 1.7 Critérios de aceite da matriz

| Critério (issue #10) | Resultado |
|---|---|
| Nenhum requisito Must sem decisão ou componente | Atendido: todo Must tem ADR, D/Q/P ou documento de desenho e ao menos um componente. Sem ADR, só com D/Q/P ou documento: RF-01, RF-02, RF-05, RF-08, RF-11, RF-12, RF-13, RF-19, RF-21, RNF-09, RNF-12, RNF-13 e RNF-28 (nenhum exige ADR: são regras de domínio, contratos ou critérios de fase) |
| Todo ADR (0001 a 0016) em ao menos uma linha, com status vigente | Atendido: [seção 1.5](#15-adrs-e-rfc); cada ADR também aparece nas linhas dos requisitos da sua linha "Requisitos" |
| P-10 com desfecho | [Seção 2](#2-trade-offs-t-01-a-t-08-p-10) |
| Fase 0.5 aprovada antes de qualquer issue da Fase 1 | Pendente: [seção 7](#7-aprovação-por-fase) |

## 2. Trade-offs T-01 a T-08 (P-10)

A P-10 de [requisitos.md](requisitos.md#91-premissas-assumidas) dizia que os trade-offs da seção 6 ficavam "a confirmar nas ADRs". Conferência contra os ADRs aceitos:

| Trade-off | Desfecho | Onde |
|---|---|---|
| T-01 Segurança x desempenho | Confirmado | [ADR-0001](adr/0001-correcao-e-gabarito-fora-do-llm.md) (ida e volta a mais por questão), [ADR-0002](adr/0002-mcp-como-camada-de-tools.md), [ADR-0005](adr/0005-servicos-separados-com-contextos-delimitados.md) |
| T-02 Resiliência x memória | Confirmado | [ADR-0004](adr/0004-mem0-e-pgvector-para-memoria-longa.md) (memória longa de melhor esforço, RNF-08); [ADR-0007](adr/0007-observabilidade-com-langfuse.md) (Langfuse opcional) |
| T-03 Custo x qualidade da conversa | Confirmado | [ADR-0003](adr/0003-redis-para-memoria-curta.md) (janela) e [ADR-0006](adr/0006-langgraph-com-grafo-de-3-nos.md) (`AGENT_MAX_ITERATIONS`); valores da P-04, confirmados como iniciais (Q-02) |
| T-04 Observabilidade x privacidade | Confirmado | [ADR-0007](adr/0007-observabilidade-com-langfuse.md) (self-hosted, dados na máquina); retenção e exclusão no RNF-30 (D-43) |
| T-05 Testabilidade x simplicidade | Confirmado | [ADR-0008](adr/0008-estilo-interno-clean-hexagonal.md) (portas só onde há borda externa ou regra) |
| T-06 Portabilidade x primeiro uso | Mantido como premissa | O ADR-0004 registra a consequência (imagem maior ou atraso), mas não escolhe entre pré-baixar o modelo na build ou em volume; decisão na #45 |
| T-07 Idioma x recall | Confirmado fora de ADR | Q-05 (por delegação, 2026-11-25) e [débito técnico](debito-tecnico.md); o ADR-0004 ainda diz "não resolvida" (defasagem registrada em [README.md](README.md#defasagens-conhecidas-de-documentos-aceitos)) |
| T-08 Desempenho x simplicidade na Study API | Mantido como premissa, sem ADR | Vem da issue #22 (agregação em SQL, sem N+1) e do RNF-13; não pede decisão arquitetural |

O texto de `requisitos.md` (P-10 e a frase depois da tabela da seção 6) foi corrigido para este desfecho pela [D-65](dominio/duvidas-em-aberto.md#1-perguntas-em-aberto), decidida por quem responde pelo projeto em 2026-11-26.

## 3. Status por fase

<!-- Atualize ao concluir cada fase. Status: não iniciada | em andamento | concluída | aprovada. -->

| Fase | Escopo | Status | Data | Observações |
|---|---|---|---|---|
| 0 | Fundação | concluída | | Repositório, `.gitignore` e README provisório |
| 0.5 | Arquitetura e Domínio | aprovada | 2026-11-26 | DAS v1 (#10); aprovada por quem responde pelo projeto ([seção 7](#7-aprovação-por-fase)) |
| 1 | study-api | concluída | 2026-12-02 | Aguardando aprovação. Implementada e testada: 556 testes passando, 10 de PostgreSQL pulados no SQLite (566 com PostgreSQL; medido após a #85), cobertura de 96% medida no fechamento de 2026-12-02 e 97% com ramos após a #85 ([LLD, seção 9](lld/study-api.md#9-fechamento-da-fase-1-cobertura-e-análise-estática-issue-25)). A aprovação em [seção 7](#7-aprovação-por-fase) segue pendente (revisão factual das 130 questões do seed e conferência do ADR-0016). A coluna Status da matriz ainda não foi revisada requisito a requisito |
| 2 | mcp-server | concluída com ressalvas | 2026-12-05 | Aguardando aprovação. Implementado e testado: 205 testes passando (unitários, contrato das 11 tools com `report_question` da #86 / ADR-0017, defesa em profundidade anti-vazamento e fitness functions AST), cobertura de 96%, `ruff`/`bandit`/`pip-audit` limpos e `Dockerfile` não-root, sem `docker build`/`run` nem integração real com a `study-api` (Fase 6) ([LLD, seção 5](lld/mcp-server.md#5-fechamento-da-fase-2-testes-cobertura-e-análise-estática-issue-28)). A aprovação em [seção 7](#7-aprovação-por-fase) segue pendente |
| 3 | agent-api | em andamento | 2026-12-07 | Iniciada pela #29 (memória curta com Redis, vínculo `INV-65`, estado A1 e rascunho de simulado `ADR-0014`/`INV-59`): 69 testes passando e 93% de cobertura após a revisão do PR #113, sem Redis real |
| 4 | eval (E2E com BDD) | não iniciada | | |
| 5 | frontend | em andamento | 2026-12-25 | #39 a #42, #129, #131 e #133: scaffold e rotas de proxy, chat, login, tela principal, cronograma, painel de progresso e fechamento (camadas por lint, cabeçalhos de segurança e CSP, limite de tentativas) entregues; 461 testes, `lint`, `typecheck`, `build` e `npm audit` sem achados ([LLD](lld/frontend.md)); pendentes a aprovação do [ADR-0019](adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md) e a validação manual da seção 9 do LLD |
| 6 | docker-compose e segurança | não iniciada | | |
| 6.5 | Infra como código (AWS, não aplicada) | não iniciada | | |
| 7 | README | não iniciada | | |
| 8 | Revisão e evolução | não iniciada | | |

## 4. Regra de atualização

Proposta da #10, em vigor desde a aprovação da Fase 0.5 em 2026-11-26 (seção 7). Detalha o item "DAS atualizado" da [DoD do ROADMAP](../ROADMAP.md#definition-of-done-dod-comum-a-todas-as-fases):

1. Uma fase só é "Done" com o DAS atualizado no PR da última issue da fase; a #51 faz o DAS final.
2. Nesse PR: a coluna "Teste" de cada requisito da fase recebe o caminho do teste ou "manual: <instrução>" (RNF-28); o status passa a `verificado` só com a saída do teste mostrada no PR.
3. ADR novo entra na seção 1.5 e nas linhas dos requisitos que ele cita; requisito novo ou alterado em `requisitos.md` entra aqui no mesmo PR.
4. A seção 3 recebe o status da fase; a seção 7, a aprovação, registrada só por quem responde pelo projeto.

## 5. Checklist de revisão da Fase 0.5

| Item | Como foi conferido | Resultado |
|---|---|---|
| Documentos da Fase 0.5 existem e estão no [índice](README.md#índice): requisitos (#2), domínio (#3, #4), estilo (#5), HLD (#6), ADRs (#7, #73, #80), RFC (#8), threat model (#9), system design (#63), cloud AWS (#64), DAS (#10) | Script: links relativos e âncoras de todos os `.md` versionados | Sem link quebrado, fora os dois exemplos do [template de ADR](adr/0000-template.md), que apontam para arquivos fictícios de propósito |
| Todo RF, RNF, RN e RC de `requisitos.md` tem linha na matriz; todo ID citado no DAS existe | Script | Sem falta e sem ID inexistente |
| Trechos defasados de documentos aceitos | Leitura dos ADRs contra as decisões posteriores | Listados em [README.md](README.md#defasagens-conhecidas-de-documentos-aceitos); esta issue acrescentou o ADR-0004, linha 49 (T-07) |
| (1) O RNF-22 diz que a #24 verifica "as quatro regras"; o [estilo arquitetural](arquitetura/estilo-arquitetural.md#6-regra-de-dependência) diz "regras 1 a 3" na study-api (a regra 4 é dos outros serviços) | Leitura | Corrigida no RNF-22 (D-65, 2026-11-26) |
| (2) A P-03 chama `questions/next` de "só leitura", mas desde a D-26 ele cria ou renova o registro de questão servida | Leitura | Corrigida na P-03; o retry continua seguro (D-65, 2026-11-26) |
| (3) O glossário ainda lista `ANTHROPIC_MODEL` e `ANTHROPIC_API_KEY`, e a D-25 tira o nome do provedor dos requisitos | Leitura | Corrigida no glossário: variáveis do provedor do LLM, nomes na #45 (D-65, 2026-11-26) |
| (4) O RF-09 dizia "limitado ao tamanho do banco" | Leitura | Resolvida no PR #78 (RF-09 e RN-05: o total vem do `exam_spec`) |
| P-10 | Seção 2 | Desfecho registrado; texto de `requisitos.md` corrigido (D-65, 2026-11-26) |
| Histórias 1 a 3 e glossário lidos por quem responde pelo projeto (D-18) | Declaração de quem aprova | Na seção 7 |

## 6. Riscos aceitos e pendências

- **Riscos aceitos:** todos no [débito técnico](debito-tecnico.md): RA-01 a RA-11 do [threat model](seguranca/threat-model.md#10-riscos-aceitos), Langfuse v2 em fim de vida (ADR-0007), domínio sem oficina nem aluno real (PD-01, D-18), `user_id` perdido (D-55), embedder voltado ao inglês (Q-05) e avisos do `pip-audit` na `agent-api` para a linha 0.3 do LangChain e para o LangGraph 0.6 (aceitos em 2026-12-08, com as funções afetadas bloqueadas contra uso acidental, não é sandbox; [LLD, 5.7 e 7.6](lld/agent-api.md)).
- **Pendência que passa ao débito técnico:** as decisões da Fase 0.5 marcadas como "encaminhamento pendente" ainda não estão no corpo das issues de destino (linha nova no [débito técnico](debito-tecnico.md)).
- **Observação da #26 sobre a P-03 e o RNF-09 (requisito inalterado):** o timeout do `httpx` é por fase; o cliente confere também um prazo total na leitura do corpo. O pior caso é 3,2 s quando o servidor não responde (timeout por fase). Se o corpo é gotejado, o prazo total só é conferido quando chega cada pedaço, então cada tentativa pode passar de 1,5 s (medido: 3,8 a 5,8 s no total com 1 retry; teórico ~6,2 s). Cabeçalhos gotejados não têm limite no cliente síncrono (medido: dezenas de segundos até 207 s com servidor de teste). O RNF-09 de 3 s por tool não é garantido contra servidor malicioso ou degradado; o prazo total real (cliente assíncrono com `asyncio.timeout`/`anyio.fail_after`) fica para a #27. Integração real e medição ficam para a #28 e a #35 (a #35 não as fez; seguem pendentes). Detalhes no [LLD do mcp-server](lld/mcp-server.md#3-política-de-resiliência-e-tradução-de-erros-p-03-q-02-rnf-09).
- **Premissas que seguem:** T-06 e T-08 (seção 2); P-01 a P-11 de [requisitos.md](requisitos.md#91-premissas-assumidas).

## 7. Aprovação por fase

A aprovação é registrada só por quem responde pelo projeto; quem escreve o DAS não assina por ele.

| Fase | Versão do DAS | Aprovador | Papel | Data | Decisão | Observações |
|---|---|---|---|---|---|---|
| 0.5 | v1 | quem responde pelo projeto | quem responde pelo projeto | 2026-11-26 | aprovada | Resposta "Aprovo" à pergunta "aprova a Fase 0.5 e as correções de texto da D-65?"; cobre (a) leitura das histórias 1 a 3 e do glossário (D-18); (b) a regra de atualização da seção 4 e a linha única do RF-19; (c) a D-65, decidida e aplicada |
