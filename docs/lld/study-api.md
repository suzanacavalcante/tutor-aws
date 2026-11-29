# LLD: study-api

- **Status:** rascunho (em construção, issue a issue da Fase 1; o fechamento é da #25)
- **Data:** 2026-11-27
- **Bounded context:** Estudo (BC-01; ver [contextos-delimitados.md](../dominio/contextos-delimitados.md))
- **Requisitos atendidos até agora:** RN-01, RNF-21 (parte de `exam_spec`), INV-51 (issue #11); estrutura Clean/Hexagonal, config, DB, `/health` e logs estruturados (issue #12); modelo de domínio, ORM SQLAlchemy 2, repositórios e Unit of Work (issue #13); schemas Pydantic públicos anti-vazamento e erros padronizados (issue #14); `rules.py` completo com TDD e 100% cobertura de ramos (issues #15, #16, #17); banco de questões lote 1 e carregador idempotente (issue #18); endpoints `/users`, `/topics` e `/health` (issue #19); endpoints `/questions/next`, `/answers` e `/review-queue` (issue #20); endpoints de simulado (`/mock-exams`, `/submit`, `GET /mock-exams/{id}`, abandono sob demanda, recusa `RF-31` e repetidas `RF-32`, issue #21); endpoint de progresso (`GET /users/{id}/progress`, agregações SQL sem N+1, pontos fracos, prontidão, prévia da fila, histórico e regras das não pontuadas `RN-10`, issue #22). Os demais entram nas issues seguintes.

## 1. Responsabilidade do serviço

Regras de estudo e fonte única da verdade (questões, correção, progresso), na porta 8001. Estilo interno Clean/Hexagonal ([ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md)). Esta versão do LLD cobre as issues #11 a #22. As demais seções serão preenchidas pelas issues seguintes e fechadas na #25.

## 2. Componentes (C4 nível 3)

```mermaid
flowchart TB
    subgraph StudyAPI["study-api (:8001)"]
        Main["main.py<br/>raiz de composição e lifespan"]
        Config["config.py<br/>Settings (pydantic-settings)"]
        Log["logging.py<br/>JSON + correlation_id"]

        subgraph API["api/"]
            MW["middleware.py<br/>X-Request-ID"]
            Health["routers/health.py<br/>GET /health"]
            Schemas["schemas.py<br/>HealthResponse"]
            Deps["dependencies.py<br/>raiz de composição"]
        end

        subgraph App["application/"]
            Ports["ports.py<br/>DatabaseHealthChecker"]
            UC["use_cases/<br/>(a preencher)"]
        end

        subgraph Domain["domain/ (só stdlib)"]
            Spec["exam_spec.py<br/>valores do CLF-C02"]
        end

        subgraph Infra["infrastructure/"]
            DB["db.py<br/>SQLAlchemy 2 + SQLAlchemyHealthChecker"]
        end
    end

    Main --> Config
    Main --> Log
    Main --> MW
    Main --> Health
    Main --> DB
    Health --> Deps
    Health --> Schemas
    Health --> Ports
    Deps -.compõe.-> DB
    DB -.implementa.-> Ports
    MW --> Log
```

**Configuração por ambiente (`app/config.py`, RNF-21):** `DATABASE_URL` (em produção/Compose aponta para o banco `study` com usuário `study_app`, D-21; obrigatório e sem padrão: sem ele a aplicação encerra com log JSON e mensagem curta, sem subir em SQLite por engano; os testes o definem no `conftest.py`), `QUESTION_LANG` (`en`), `TUTOR_LANG` (`pt-BR`) e `LOG_LEVEL` (`INFO`).

**Observabilidade local (`app/logging.py` e `app/api/middleware.py`, PS-10):** toda requisição propaga ou gera o header `X-Request-ID`, registra o valor no `ContextVar` de log estruturado em JSON e devolve o mesmo header na resposta.

**Persistência (`app/infrastructure/db.py` e `seed.py`):** SQLAlchemy 2 com o mesmo código para SQLite em memória nos testes (`StaticPool`, `check_same_thread=False`) e PostgreSQL em produção (`pool_pre_ping=True`, `connect_timeout` de 3 s; a checagem do `/health` usa `SET LOCAL statement_timeout` de 2 s e registra aviso JSON só com o tipo do erro, sem URL). **Fail-fast no startup:** `create_app` (iniciada pelo uvicorn com `--factory`) verifica o banco antes de subir e, se ele estiver inacessível, encerra em poucos segundos com log JSON em vez de traceback; o orquestrador (Compose) reinicia o serviço, o que é preferível a aceitar tráfego sem banco. O `lifespan` de `main.py` chama `init_db(engine)` e `load_seed(session_factory)` (idempotente, ignora `draft: true` com log de erro, registra `bank_version` e cobertura por domínio contra mínimos de `full_mock_exam_targets()` — `INV-09`, `INV-64`, `INV-72`, `INV-74`). Guia de manutenção em [banco-de-questoes.md](../banco-de-questoes.md).

## 3. Modelo de dados

Entidades puras (`dataclasses`, só stdlib) em `app/domain/entities.py`, erros de domínio em `app/domain/errors.py`, portas de repositório e `UnitOfWork` em `app/application/ports.py`, modelos ORM em `app/infrastructure/models.py`, adaptadores em `app/infrastructure/repositories.py` e transação atômica em `app/infrastructure/unit_of_work.py`.

```mermaid
erDiagram
    USERS ||--o{ ATTEMPTS : realiza
    USERS ||--o{ REVIEW_STATES : possui
    USERS ||--o{ MOCK_EXAMS : inicia
    USERS ||--o{ SERVED_QUESTIONS : recebe
    QUESTIONS ||--o{ ATTEMPTS : responde
    QUESTIONS ||--o{ REVIEW_STATES : agenda
    QUESTIONS ||--o{ MOCK_EXAM_ITEMS : compoe
    QUESTIONS ||--o{ SERVED_QUESTIONS : entrega
    MOCK_EXAMS ||--|{ MOCK_EXAM_ITEMS : contem
    MOCK_EXAMS ||--o{ ATTEMPTS : agrupa
```

### 3.1 Decisões de modelagem da F1-03 (#13)

1. **Marcador de questão não pontuada (`RN-10`, `INV-68`):** adotada a opção recomendada pelo Tech Lead — tabela **`mock_exam_items`** (`mock_exam_id`, `position`, `question_id`, `scored`) no lugar de `question_ids` + `unscored_question_ids` em JSON. Garante FKs reais, unicidade `(mock_exam_id, position)` e `(mock_exam_id, question_id)` no banco (`INV-26`) e imutabilidade pelo repositório (`SQLAlchemyMockExamRepository` grava os itens apenas em `create` e não expõe alteração).
2. **Separação das tentativas não pontuadas no progresso (`#22`, `RN-10`, `D-52`):** coluna booleana **`attempts.scored`** (gravada na submissão a partir de `mock_exam_items.scored`; sempre `True` no estudo avulso e no simulado de domínio). Evita `JOIN` extra com `mock_exam_items` nas agregações SQL de `GET /users/{id}/progress` (`RNF-13`), mantendo `Attempt` imutável e auto-contido.
3. **Registro de questão servida (`D-26`, `INV-63`, `INV-66`):** entidade **`ServedQuestion`** e tabela **`served_questions`** (`user_id`, `question_id`, `served_at`, `answered_at`), com chave única `(user_id, question_id)`. `next_questions` cria ou renova (`answered_at = NULL`); `submit_answer` exige registro aberto e marca `answered_at`, calculando `response_time_seconds = answered_at - served_at` somente no estudo avulso.
4. **Questão inativa (`D-37`, `INV-64`):** coluna `questions.is_active` (default `True`); `list_active` filtra `is_active = True`, preservando todas as `attempts` históricas que apontam para ela.
5. **Constraints e portabilidade SQLite/Postgres:** `PRAGMA foreign_keys=ON` ativado no evento `connect` para SQLite; `UTCDateTime` (`TypeDecorator`) garante datetimes timezone-aware em UTC nos dois bancos; `CHECK` de `box BETWEEN 1 AND 5` (`INV-20`), `UNIQUE(user_id, question_id)` em `review_states` (`INV-22`) e `served_questions`, e `AttemptRepository` append-only sem `update` nem `delete` (`INV-16`).

## 4. Contratos

Todos os endpoints declaram `response_model` explícito (`RF-13`, verificado em `tests/architecture/test_dependencies.py`). Os contratos completos vivem em `app/api/schemas.py` (`F1-04`, #14):

| Contrato / Schema | Papel | Garantia anti-vazamento (`INV-10`, `INV-69`) |
|---|---|---|
| `GET /health` → `HealthResponse` | Saúde do serviço e do banco (`200` / `503`) | n/a |
| `UserCreate`, `UserUpdate`, `UserOut` | Cadastro e alteração de nome (≤50 chars, trim), nível (`iniciante`/`intermediario`) e `exam_date` (hoje ou futura em `America/Sao_Paulo`, `D-02`, `D-47`) | n/a |
| `TopicsOut` (`DomainTopicsOut`, `TopicOut`) | Catálogo fechado de domínios e 19 tópicos (`exam_spec`, `D-12`) | n/a |
| `NextQuestionsRequest` → `list[QuestionPublic]` | Entrega de questões por filtro de domínio/tópico (`exam_spec`) | `extra="forbid"`, sem `correct_keys`, `explanation`, `why_wrong` nem `scored` |
| `AnswerRequest` → `AnswerResult` | Submissão de resposta avulsa | Campos proibidos liberados **somente aqui** (`INV-11`) |
| `ReviewQueueOut` (`ReviewQueueItem`) | Fila de revisão vencida | Carrega `QuestionPublic`; sem campos proibidos |
| `MockExamCreate` → `MockExamPublic` | Criação de simulado completo (`kind="full"`) ou de domínio (`kind="domain"`) | `extra="forbid"`, sem campos proibidos nem marcador de questão não pontuada (`INV-69`) |
| `MockExamSubmit` → `MockExamResult` | Submissão e releitura de simulado | `estimate_warning` obrigatório (`INV-32`); `DomainResultOut` sem nota por domínio (`INV-55`); `MockExamQuestionFeedback.scored` revela as 15 não pontuadas no completo (`INV-69`) |
| `ProgressOut` | Progresso agregado (`GET /users/{id}/progress`, issue #22): agregações SQL sem N+1 (`ProgressQueryRepository`), acerto geral (só pontuadas), taxa de aprovação (só completos finalizados), `by_domain` (4 domínios, só pontuadas), `by_topic` (19 tópicos, todas + tempo médio avulso), `days_to_exam` (`None` sem data ou se prova passada, com `exam_date_passed=True`), `weak_points`, `readiness`, `due_reviews_preview` (≤5, sem texto), `active_mock_exam`, `mock_history` (≤10, com `RF-32` gravado) e `server_time` | Sem campos proibidos nem marcador de não pontuada |
| `ErrorResponse` e `MockExamRefusedError` | Erros padronizados `404`/`409`/`422`; corpo do `409` do completo recusado com `reason` (`bank_too_small` ou `domain_short`, `RF-31`, `INV-71`) e `shortages` | Sem stack trace nem detalhes internos |

*As rotas de negócio entram nas issues #19 a #22.*

## 5. Fluxos principais e regras puras (`app/domain/rules.py`)

- **Seleção de questões (`pick_next_questions`, #15):** função pura (`O(Q log Q + R)` em tempo, `O(Q + R)` em espaço) que prioriza (1) revisões vencidas (`due_at <= now`), (2) domínios com menor % de acerto pontuado (`summarize_scored_attempts`, `D-52 item 2`), (3) restante (ou distribuição ponderada pelos pesos do `exam_spec` para aluno novo); exclui inativas (`INV-64`), `last_question_id` e questões de simulado em andamento (`D-08`).
- **Revisão espaçada — Leitner (`update_leitner`, `next_due`, #16):** 5 caixas (`MIN_LEITNER_BOX = 1`, `MAX_LEITNER_BOX = 5`), `CAIXA_INICIAL = 1` (`D-04`), intervalos `LEITNER_INTERVAL_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}` dias. Primeira resposta (`box=None`) parte da caixa 1 (errou → caixa 1 em 1 dia; acertou → caixa 2 em 2 dias). Evento de domínio conceitual associado: `RevisaoAgendada` (`EV-08`, somente documentado — `D-16`).
- **Composição e seleção do simulado (`mock_exam_composition`, `full_mock_exam_targets`, `select_mock_exam_items`, #17):**
  - Método do maior resto com desempate determinístico `(-remainder, -weight, domain_id)`; **política para pesos != 100:** rejeita com `ValidationError` (`INV-51`).
  - Completo: 50 pontuadas (`12, 15, 17, 6`) + 15 não pontuadas (`4, 4, 5, 2`) = 65 (`16, 19, 22, 8`, `D-57`, `D-58`), com posições embaralhadas por `seed` (`INV-68`); questões de simulados de domínio em andamento entram por último só quando faltam livres (`INV-59`). De domínio: `DOMAIN_MOCK_EXAM_SIZE = 10` (ou todas disponíveis), todas pontuadas (`D-51`).
- **Correção (`grade`, #17):** conjunto exato de `correct_keys`, sem nota parcial, ordem irrelevante, duplicatas tratadas; chave fora de `options` → `ValidationError`; vazia → `False` (`INV-13`, `INV-30`).
- **Nota estimada e faixas (`score_exam`, `evaluate_domain_band`, `evaluate_full_mock_exam`, #17):**
  - Estimativa linear sobre as 50 pontuadas: `round(SCALE_MIN + (correct / total) * (SCALE_MAX - SCALE_MIN))` (`100` a `1000`, `passed = estimated >= 700`; nunca nota oficial AWS, `ADR-0009`).
  - Faixas por domínio (`PD-19`, sem nota 100–1000): `forte` ≥ 85%, `atencao` 70% a < 85%, `fraco` < 70%; `low_sample_warning = total < 10`.
  - Questões não pontuadas nunca alteram a nota nem o resultado por domínio (`INV-70`).
- **Ponto fraco (`detect_weak_points`, #17):** mínimo de 3 respostas por tópico (inclui não pontuadas) e 10 por domínio (só pontuadas), acerto < 70%, pior ao melhor, corte em 3; sem amostra suficiente → `"ainda sem dados suficientes"` (`D-06`, `PD-18`, `INV-52`).
- **Repetidas (`repeated_questions_warning`, #17):** rótulo `"estimativa menos confiável: questões repetidas"` a partir de `REPEATED_SCORED_THRESHOLD = 10` das 50 pontuadas (`RF-32`, `D-59`, `INV-73`).
- **Prontidão (`readiness`, #17, limiares da `Q-09`):** `inicial` (sem histórico, < 10 respostas pontuadas no total ou acerto geral < 50%); `quase_pronto` (acerto geral ≥ 75%, ou ≥ 80% se faltarem 0 a 7 dias para a prova, e ≥ 10 pontuadas em cada um dos 4 domínios); `em_progresso` nos demais casos (`INV-40`).

*Diagramas de sequência dos endpoints serão adicionados nas issues #19 a #22.*

## 6. Módulo `exam_spec` (issue #11)

Caminho: `study-api/app/domain/exam_spec.py`. É o **único lugar** onde vivem os valores do exame (RN-01, RNF-21). Fica em `domain`, só com a biblioteca padrão (ADR-0008). A [estrutura de pastas](../arquitetura/estilo-arquitetural.md#51-study-api) já o previa em `app/domain/`; o corpo da issue citava `app/exam_spec.py`, e vale a estrutura aceita.

### 6.1 Fonte e data de verificação

| Item | Valor |
|---|---|
| Guia oficial | [CLF-C02 Exam Guide](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/cloud-practitioner-02.html) |
| Página oficial do exame | [AWS Certified Cloud Practitioner](https://aws.amazon.com/certification/certified-cloud-practitioner/) |
| Conferido em | **2026-11-27** (reconferência da #11; a anterior foi em 2026-11-23, Q-01) |
| Versão do guia | 1.3, publicada em 2026-10-29 (histórico de revisões do guia: 1.0 de 2026-06-24, 1.1 de 2026-08-28, 1.2 de 2026-09-24, 1.3 de 2026-10-29) |
| Exame vigente | **CLF-C02**, sem sucessor publicado no guia; não houve decisão a levar a quem responde pelo projeto |

### 6.2 Valores registrados

| Constante | Valor | Origem |
|---|---|---|
| `EXAM_CODE` | `CLF-C02` | Guia |
| `EXAM_NAME` | AWS Certified Cloud Practitioner | Guia |
| `TOTAL_QUESTIONS` | 65 | Página do exame |
| `SCORED_QUESTIONS` | 50 | Guia ("50 questions that affect your score") |
| `UNSCORED_QUESTIONS` | 15 | Guia ("15 unscored questions", não identificadas na prova) |
| `DURATION_MINUTES` | 90 | Página do exame; é o prazo do simulado completo (RF-29, D-07) |
| `SCALE_MIN`, `SCALE_MAX` | 100 e 1000 | Guia ("scaled score of 100–1,000") |
| `PASSING_SCALED_SCORE` | 700 | Guia ("minimum passing score is 700") |

Os pesos valem para as questões **pontuadas** (RN-10). A conta da composição do simulado (maior resto, D-57) e dos mínimos por domínio do banco (D-58, INV-72) é da #17 e da #23 e parte destes valores, sem números soltos. Pela D-57, as 15 não pontuadas também seguem os pesos: maior resto sobre 15 dá 4, 4, 5 e 2, o que soma 16, 19, 22 e 8 questões por domínio nas 65.

### 6.3 Domínios (`DOMAINS`)

| `id` | Nome (pt) | Nome (en) | Peso |
|---|---|---|---|
| `cloud_concepts` | Conceitos de Nuvem | Cloud Concepts | 24 |
| `security_compliance` | Segurança e Conformidade | Security and Compliance | 30 |
| `cloud_technology_services` | Tecnologia e Serviços de Nuvem | Cloud Technology and Services | 34 |
| `billing_pricing_support` | Cobrança, Preços e Suporte | Billing, Pricing, and Support | 12 |

### 6.4 Tópicos (`TOPICS`, lista fechada, D-12)

Um tópico por task statement do guia: 19 no total (4, 4, 8 e 3 por domínio). O `id` é estável e em `snake_case` (é o valor que o aluno, o LLM e a API usam em filtros); o `task_statement` guarda o código do guia (por exemplo, `3.3`) para rastreio.

| Domínio | `task_statement` e `id` do tópico |
|---|---|
| `cloud_concepts` | 1.1 `cloud_benefits`, 1.2 `cloud_design_principles`, 1.3 `cloud_migration`, 1.4 `cloud_economics` |
| `security_compliance` | 2.1 `shared_responsibility`, 2.2 `security_governance_compliance`, 2.3 `access_management`, 2.4 `security_components` |
| `cloud_technology_services` | 3.1 `deploy_operate_methods`, 3.2 `global_infrastructure`, 3.3 `compute_services`, 3.4 `database_services`, 3.5 `network_services`, 3.6 `storage_services`, 3.7 `ai_ml_analytics_services`, 3.8 `other_services` |
| `billing_pricing_support` | 4.1 `pricing_models`, 4.2 `billing_budget_cost_tools`, 4.3 `technical_resources_support` |

Tópico fora desta lista é entrada inválida (422); tópico válido sem questões devolve lista vazia (RF-04, D-12).

### 6.5 Uso pelos demais módulos

- `DomainId` e `TopicId` são `Literal` e a base de validação dos schemas de entrada (#14) e do `GET /topics` (#19). Os testes garantem que os `Literal` e as tuplas `DOMAINS` e `TOPICS` não divergem (INV-51).
- `DOMAIN_IDS`, `TOPIC_IDS`, `DOMAINS_BY_ID`, `TOPICS_BY_ID` (somente leitura) e `topics_of(domain_id)` servem às consultas.
- A duração (`DURATION_MINUTES`) é a usada no prazo do simulado completo; `SCORED_QUESTIONS`, `UNSCORED_QUESTIONS` e os pesos são a base da composição das 65 (D-57).

### 6.6 Como atualizar se a AWS mudar o exame

1. Reconferir o [guia](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/cloud-practitioner-02.html), a [página do exame](https://aws.amazon.com/certification/certified-cloud-practitioner/) e o histórico de revisões.
2. Se o **código** do exame mudou (sucessor do CLF-C02), parar e levar a decisão a quem responde pelo projeto (RN-01).
3. Se só pesos, tópicos ou números mudaram: editar `exam_spec.py` (inclusive os `Literal`), atualizar `VERIFIED_ON`, `GUIDE_VERSION` e este documento. Os testes de `test_exam_spec.py` apontam divergências. Questões do seed com `topic` removido passam a reprovar no teste do seed (#23).

### 6.7 Testes

`study-api/tests/unit/test_exam_spec.py`: soma dos pesos igual a 100; ids de domínio e de tópico únicos; todo tópico pertence a um domínio; 19 tópicos em 4, 4, 8 e 3; `Literal` igual às tuplas; pontuadas mais não pontuadas igual ao total; nota de aprovação dentro da escala; task statements e nomes em inglês dos 19 tópicos iguais à cópia literal do guia; `exam_spec` só importa a biblioteca padrão; código do exame, URLs e nome do exame não aparecem como texto fora do módulo, e nenhuma string literal (`ast.Constant`) em `app/` fora dele é igual a um id de domínio ou de tópico. Números (65, 50, 15, 90, 700, pesos) não são varridos, porque casariam com qualquer inteiro comum; a repetição deles fica com a revisão de PR e com a fitness function da #24.

## 7. Tratamento de erros

`app/api/errors.py` registra exception handlers no `FastAPI` que traduzem erros de domínio para respostas JSON padronizadas (`ErrorResponse`), sem expor detalhes internos (`RF-13`):

- `NotFoundError` → `404 Not Found`
- `ConflictError` → `409 Conflict`
- `ValidationError` (domínio) / `RequestValidationError` (Pydantic) → `422 Unprocessable Content`

## 8. Decisões relacionadas

- [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md): estilo Clean/Hexagonal; `exam_spec.py` em `domain`.
- [ADR-0009](../adr/0009-nota-do-simulado-como-estimativa-linear.md) e [ADR-0010](../adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md): nota estimada e banco de questões, que partem dos valores do `exam_spec`.
- D-07 (prazo de 90 minutos), D-12 (tópicos em lista fechada), D-57 e D-58 em [duvidas-em-aberto.md](../dominio/duvidas-em-aberto.md).
