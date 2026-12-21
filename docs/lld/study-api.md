# LLD: study-api

- **Status:** fechado — Fase 1 (pronto para aprovação antes da Fase 2; issue #25)
- **Data:** 2026-12-02
- **Bounded context:** Estudo (BC-01; ver [contextos-delimitados.md](../dominio/contextos-delimitados.md))
- **Requisitos atendidos:** RN-01 a RN-12 (parte de `study-api`), RF-01 a RF-13, RF-28 a RF-34, RNF-01, RNF-06, RNF-13 (parcial: sem N+1 comprovado; p95 sob carga não medido, seção 9), RNF-15, RNF-16, RNF-19, RNF-21, RNF-22, RNF-25, RNF-28 (issues #11 a #25, #76 e #85).
- **Detalhe por issue:** RN-01, RNF-21 (parte de `exam_spec`), INV-51 (issue #11); estrutura Clean/Hexagonal, config, DB, `/health` e logs estruturados (issue #12); modelo de domínio, ORM SQLAlchemy 2, repositórios e Unit of Work (issue #13); schemas Pydantic públicos anti-vazamento e erros padronizados (issue #14); seleção de questões pura `pick_next_questions` com TDD e 100% de cobertura de ramos (issue #15; RF-05, RN-07, INV-35, INV-36, INV-37); regras de Leitner `update_leitner` e `next_due` (issue #16; RN-02, RF-08, D-04, INV-18 a INV-21); regras puras de simulado, correção, nota estimada, faixas, ponto fraco, repetidas e prontidão (issue #17; RN-03, RN-04, RN-05, RN-10, RF-06, RF-09, RF-10, RF-12, RF-32, INV-13, INV-14, INV-24, INV-26, INV-31, INV-40, INV-52, INV-55, INV-59, INV-67, INV-68, INV-70, INV-73); banco de questões lote 1 com 65 questões originais e carregador idempotente no startup (issue #18; RF-03, RF-31, RN-08, RN-11, RN-12, INV-08, INV-09, INV-64, INV-72, INV-74); endpoints `/users`, `/topics` e `/health` (issue #19; RF-01, RF-02, RF-13, RNF-19, INV-01 a INV-03); endpoints `/questions/next`, `/answers` e `/review-queue` com guarda A3 e transação atômica (issue #20; RF-04, RF-06, RF-07, RF-08, RF-28, RNF-06, RN-09, INV-10 a 12, 14, 15, 17, 23, 36, 63, 66); endpoints de simulado (`/mock-exams`, `/submit`, `GET /mock-exams/{id}`, abandono sob demanda, recusa `RF-31` e repetidas `RF-32`, issue #21); endpoint de progresso (`GET /users/{id}/progress`, agregações SQL sem N+1, pontos fracos, prontidão, prévia da fila, histórico e regras das não pontuadas `RN-10`, issue #22); suíte automatizada de validação do seed (`tests/unit/test_seed_validation.py`, issue #23; INV-04 a INV-08, INV-64, INV-72, INV-74, D-12, D-54, D-58, RN-11, RN-12); testes anti-vazamento e fitness functions de arquitetura (`tests/architecture/test_dependencies.py`, `test_anti_leak.py`, issue #24; RNF-01, RNF-15, RNF-22, RF-13, INV-10, INV-41 a INV-43, INV-62, INV-69); fechamento da Fase 1 com medição de cobertura, `ruff`, `bandit` e `pip-audit` (issue #25; RNF-16, RNF-28, RNF-13 parcial); banco de questões lote 2 ampliado para 130 questões originais ativas (`bank_version: "2.0.0"`, 32/38/44/16 por domínio, `below_target_130 == {}`, 2 simulados completos seguidos sem repetição, issue #76; RF-03, RF-31, RN-11, RN-12, D-58, INV-09, INV-64, INV-72); relatório do banco somente leitura via CLI (`python -m app.cli.bank_report`, sem HTTP e sem nome de aluno, sinais de banco gasto por domínio e uso na 1ª tentativa por questão ativa com regra D-60, issue #85; RF-33, RF-34, D-60, INV-64, RNF-30); reporte de questão pelo aluno (`POST /users/{id}/question-reports`, tabela `question_reports`, issue #86; RF-35, D-61, INV-75, AM-36).

## 1. Responsabilidade do serviço

Regras de estudo e fonte única da verdade (questões, correção, revisão espaçada, simulados e progresso), na porta 8001. Estilo interno Clean/Hexagonal ([ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md)). Esta versão do LLD cobre as issues #11 a #25 e fecha a Fase 1 da `study-api`.

## 2. Componentes (C4 nível 3)

```mermaid
flowchart TB
    subgraph StudyAPI["study-api (:8001)"]
        Main["main.py<br/>raiz de composição, lifespan e fail-fast"]
        Config["config.py<br/>Settings (pydantic-settings)"]
        Log["logging.py<br/>JSON + correlation_id"]

        subgraph API["api/ (adaptadores de entrada HTTP)"]
            MW["middleware.py<br/>X-Request-ID"]
            Errors["errors.py<br/>handlers 404/409/422"]
            Schemas["schemas.py<br/>contratos Pydantic anti-vazamento"]
            Deps["dependencies.py<br/>valid_user_id, valid_mock_exam_id, DI"]
            Routers["routers/<br/>health, users, topics, study, mock_exams, progress"]
        end

        subgraph App["application/ (casos de uso e portas)"]
            Ports["ports.py<br/>UnitOfWork, Clock, repositórios, ProgressQueryRepository"]
            Retry["retry.py<br/>run_with_retry (erros transitórios)"]
            UC["use_cases/<br/>users, topics, next_questions, submit_answer,<br/>review_queue, mock_exams, progress"]
        end

        subgraph Domain["domain/ (núcleo puro — só stdlib)"]
            Spec["exam_spec.py<br/>valores oficiais CLF-C02"]
            Entities["entities.py<br/>User, Question, Attempt, ReviewState, MockExam"]
            Rules["rules.py<br/>pick_next, Leitner, composition, grade, score, readiness"]
            DomErr["errors.py<br/>NotFound, Conflict, Validation, MockExamRefused"]
        end

        subgraph Infra["infrastructure/ (adaptadores de saída)"]
            DB["db.py<br/>SQLAlchemy 2, HealthChecker, SQLite/Postgres"]
            Models["models.py<br/>ORM (7 tabelas + índices)"]
            Repos["repositories.py<br/>repositórios + agregações SQL"]
            UoW["unit_of_work.py<br/>transação atômica e begin_snapshot"]
            Seed["seed.py<br/>carregador idempotente + D-37 + INV-74"]
            ClockImpl["clock.py<br/>SystemClock (UTC)"]
        end
    end

    Main --> Config
    Main --> Log
    Main --> MW
    Main --> Errors
    Main --> Routers
    Main --> DB
    Main --> Seed
    Routers --> Deps
    Routers --> Schemas
    Routers --> UC
    UC --> Ports
    UC --> Retry
    UC --> Rules
    UC --> Entities
    UC --> DomErr
    Rules --> Spec
    Rules --> Entities
    Deps -.compõe.-> UoW
    Deps -.compõe.-> ClockImpl
    Deps -.compõe.-> DB
    UoW -.implementa.-> Ports
    UoW --> Repos
    Repos --> Models
    Seed --> Repos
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
    USERS ||--o{ QUESTION_REPORTS : reporta
    QUESTIONS ||--o{ QUESTION_REPORTS : recebe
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
   - **Gabarito do seed não é fixado por teste (lote 2, #76):** `test_seed_validation.py` confere a forma (`correct_keys` existem nas opções, `multi_select` coerente, equilíbrio de letras), mas nenhum teste afirma qual é a resposta certa de cada questão, e a `D-37` só protege o banco já carregado, não o que o arquivo passa a dizer. Um gabarito errado ou trocado em `questions.json` passa na suíte; o risco recai na **revisão factual humana das 130 questões** (ADR-0015, `RN-11`), que segue pendente e é o que mantém o `RF-03` como `parcial` no [DAS](../das.md). Melhoria futura sugerida (não implementada): um arquivo golden `id → correct_keys`, versionado e revisado por pessoa, que um teste compare com o seed para que mudança de gabarito apareça no diff do PR.
5. **Índice único parcial do completo (INV-54, #21):** `mock_exams` tem `uq_mock_exams_user_full_in_progress` em `(user_id) WHERE kind = 'full' AND status = 'in_progress'`, para o banco garantir um completo em andamento por aluno (detalhes na seção 5.7).
6. **Constraints e portabilidade SQLite/Postgres:** `PRAGMA foreign_keys=ON` ativado no evento `connect` para SQLite; `UTCDateTime` (`TypeDecorator`) garante datetimes timezone-aware em UTC nos dois bancos; `CHECK` de `box BETWEEN 1 AND 5` (`INV-20`), `UNIQUE(user_id, question_id)` em `review_states` (`INV-22`) e `served_questions`, e `AttemptRepository` append-only sem `update` nem `delete` (`INV-16`).
7. **Reporte de questão (#86, `RF-35`, `INV-75`):** tabela **`question_reports`** (`id`, `user_id`, `question_id`, `category`, `reported_at`), com FKs `RESTRICT` para `users` e `questions`, `UNIQUE(user_id, question_id)` (`uq_question_reports_user_question`, no máximo um reporte por aluno e questão), `CHECK` da categoria fechada (`wrong_key`, `ambiguous`, `outdated_source`, `other`) e índice `(question_id, category)` para a contagem do relatório do banco. Não guarda texto livre (AM-36) e é append-only: o repositório só cria e consulta.

## 4. Contratos

**Limitações conhecidas dos testes de arquitetura e anti-vazamento (#24):** a análise por `ast` só vê `import` explícito, então `importlib` e `__import__` não são detectados nas regras 1 a 3 (são proibidos em `rules.py` pela regra de pureza); `GET /mock-exams/{id}` em andamento e `/topics` não entram na varredura de JSON bruto de `test_anti_leak.py` (só têm o contrato de schema verificado); a varredura detecta chaves proibidas normalizadas (`correctKeys`, `correct-keys`), textos de explicação e listas de letras iguais ao `correct_keys` de alguma questão, mas não respostas codificadas ou reordenadas em texto; rota sem `response_model=` com anotação de retorno Pydantic é aceita, porque o FastAPI infere o contrato da anotação (comportamento correto, coberto por autoteste); a varredura de listas de letras marcaria como vazamento um campo legítimo como `selected: ["A"]` ou `scored` de simulado finalizado; por isso `POST /mock-exams/{id}/submit` e `GET /mock-exams/{id}` finalizado não entram na varredura e, se entrarem, exigirão uma lista de campos permitidos. A análise de pureza de `rules.py` é estática por nome: proíbe `import *`, atribuir módulo importado a outro nome e `Random(None)`, mas não segue atribuições indiretas além de módulo (`f = obj.metodo`, módulo guardado em lista/dicionário/atributo); `getattr` já é proibido.

Todos os endpoints declaram `response_model` explícito (`RF-13`, verificado em `tests/architecture/test_dependencies.py`). Os contratos completos vivem em `app/api/schemas.py` (`F1-04`, #14):

| Contrato / Schema | Papel | Garantia anti-vazamento (`INV-10`, `INV-69`) |
|---|---|---|
| `GET /health` → `HealthResponse` | Saúde do serviço e do banco (`200` / `503`) | n/a |
| `UserCreate`, `UserUpdate`, `UserOut` | Cadastro e alteração de nome (≤50 chars, trim, sem caracteres de controle como `\x00`, validado no schema e em `User`), nível (`iniciante`/`intermediario`) e `exam_date` (o schema só valida o formato; a regra "hoje ou futura" tem fonte única nos casos de uso `CreateUser`/`UpdateUser`, com o `Clock` injetado (`RNF-15`) e o dia em `America/Sao_Paulo`; data passada vira 422 padronizado, `D-02`, `D-47`) | n/a |
| `TopicsOut` (`DomainTopicsOut`, `TopicOut`) | Catálogo fechado de domínios e 19 tópicos (`exam_spec`, `D-12`) | n/a |
| `NextQuestionsRequest` → `list[QuestionPublic]` | Entrega de questões por filtro de domínio/tópico (`exam_spec`); `n` é `StrictInt` de 1 a 20 (`true`, `1.5` e `"3"` dão 422) | `extra="forbid"`, sem `correct_keys`, `explanation`, `why_wrong` nem `scored` |
| `AnswerRequest` → `AnswerResult` | Submissão de resposta avulsa | Campos proibidos liberados **somente aqui** (`INV-11`) |
| `ReviewQueueOut` (`ReviewQueueItem`) | Fila de revisão vencida | Carrega `QuestionPublic`; sem campos proibidos |
| `MockExamCreate` → `MockExamPublic` | Criação de simulado completo (`kind="full"`) ou de domínio (`kind="domain"`) | `extra="forbid"`, sem campos proibidos nem marcador de questão não pontuada (`INV-69`) |
| `MockExamSubmit` → `MockExamResult` | Submissão e releitura de simulado | `estimate_warning` obrigatório (`INV-32`); `DomainResultOut` sem nota por domínio (`INV-55`); `MockExamQuestionFeedback.scored` revela as 15 não pontuadas no completo (`INV-69`) |
| `ProgressOut` | Progresso agregado (`GET /users/{id}/progress`, issue #22): agregações SQL sem N+1 (`ProgressQueryRepository`), acerto geral (só pontuadas), taxa de aprovação (só completos finalizados), `by_domain` (4 domínios, só pontuadas), `by_topic` (19 tópicos, todas + tempo médio avulso), `days_to_exam` (`None` sem data ou se prova passada, com `exam_date_passed=True`), `weak_points`, `readiness`, `due_reviews_preview` (≤5, sem texto), `active_mock_exam`, `mock_history` (≤10, com `RF-32` gravado) e `server_time` | Sem campos proibidos nem marcador de não pontuada |
| `QuestionReportIn` → `QuestionReportOut` | Reporte de questão (`POST /users/{id}/question-reports`, #86): entrada `question_id` (1 a 64 caracteres, sem caracteres de controle) e `category` fechada, `extra="forbid"`; saída `201` com `id`, `question_id`, `category`, `reported_at` e `message` fixa | Só confirmação: sem `correct_keys`, explicação nem a questão (`INV-75`) |
| `ErrorResponse` e `MockExamRefusedError` | Erros padronizados `404`/`409`/`422`; corpo do `409` do completo recusado com `reason` (`bank_too_small` ou `domain_short`, `RF-31`, `INV-71`) e `shortages` | Sem stack trace nem detalhes internos |

*Implementadas: usuários e tópicos (#19) e estudo avulso, `/questions/next`, `/answers` e `/review-queue` (#20, seção 5.6). Os endpoints de simulado entram na #21 (seção 5.7) e o progresso na #22 (seção 5.8).*

## 5. Fluxos principais e regras puras (`app/domain/rules.py`)

*Diagramas de sequência: `/answers` na seção 5.6 (#20), simulado na seção 5.7 (#21) e progresso na seção 5.8 (#22). O de `GET /users/{id}/progress` está na seção 5.8 (#22).*

### 5.1 Seleção de questões (`pick_next_questions`, #15)

Ordem de prioridade: revisões vencidas (`due_at <= now`, por `due_at`, `box` e id); depois, se o aluno tem alguma tentativa pontuada, os domínios mais fracos; sem histórico, sorteio ponderado pelos pesos do `exam_spec`. A ordenação dos domínios fracos usa o **percentual puro de acerto** (`correct / answered`), sem ponderar pelo volume de tentativas. **Domínio que o aluno nunca respondeu conta como 0% de acerto** (fraco), e não como desconhecido deixado para o fim. Empates (inclusive entre vários domínios em 0%) são desfeitos pelo id do domínio, de forma determinística; a seed só embaralha as questões dentro de cada domínio.

### 5.2 Revisão espaçada — Leitner (`update_leitner`, `next_due`, #16)

Cinco caixas fixas (`MIN_LEITNER_BOX = 1`, `MAX_LEITNER_BOX = 5`), `CAIXA_INICIAL = 1` (`D-04`) e intervalos `LEITNER_INTERVAL_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}` dias. A primeira resposta (`box=None`) parte da caixa 1 (errou → caixa 1 em 1 dia; acertou → caixa 2 em 2 dias). Ambas as funções compartilham `_validate_leitner_box`, rejeitando valores fora de 1..5 ou não inteiros (como `bool`, `float` e `str`) com `ValidationError` claro (`INV-20`). Evento de domínio conceitual associado: `RevisaoAgendada` (`EV-08`, somente documentado — `D-16`).

### 5.3 Composição e seleção do simulado (`mock_exam_composition`, `full_mock_exam_targets`, `select_mock_exam_items`, #17)

- **Composição (maior resto):** distribui `total` pelos pesos com desempate determinístico `(-remainder, -weight, domain_id)`; pesos cuja soma ≠ 100 lançam `ValidationError` (`INV-51`). No completo: 50 pontuadas (`12, 15, 17, 6`) + 15 não pontuadas (`4, 4, 5, 2`) = 65 (`16, 19, 22, 8`, `D-57`, `D-58`). No de domínio: `DOMAIN_MOCK_EXAM_SIZE = 10` (ou todas disponíveis), todas pontuadas (`D-51`).
- **Seleção determinística (`INV-68`, `D-11`, `INV-59`):** `eligible` é ordenado por `id` antes de qualquer embaralhamento com `Random(seed)`, garantindo que a ordem da lista de entrada não altere o simulado. Prioriza questões nunca vistas, depois as vistas há mais tempo (pela tentativa mais recente); questões em simulados de domínio em andamento (`deprioritized_question_ids`) entram por último só quando faltam livres. As não pontuadas e as posições finais são embaralhadas com `seed`.

### 5.4 Correção, nota estimada e faixas (`grade`, `score_exam`, `evaluate_domain_band`, `evaluate_full_mock_exam`, #17)

- **Correção (`grade`):** conjunto exato de `correct_keys` (com `strip()` em cada chave), sem nota parcial e sem ordem; chave fora de `options` → `ValidationError`; vazia → `False` (`INV-13`, `INV-14`).
- **Nota estimada (`score_exam`, `ADR-0009`, `INV-31`):** estimativa linear sobre as pontuadas `round(SCALE_MIN + (correct / total) * (SCALE_MAX - SCALE_MIN))` (`100` a `1000`, `passed = estimated >= 700`). Usa o `round()` padrão do Python (metade-para-o-par, ex.: `score_exam(1, 8)` → `212`) e `score_pct` com 2 casas decimais. Nunca é nota oficial da AWS.
- **Faixas por domínio (`evaluate_domain_band`, `PD-19`, `INV-55`):** `forte` ≥ 85%, `atencao` 70% a < 85%, `fraco` < 70%, comparando o percentual **bruto** `(correct / total) * 100` antes de arredondar para 2 casas decimais na exibição; `low_sample_warning = total < 10`. Questões não pontuadas nunca entram (`INV-70`).

### 5.5 Pontos fracos, repetidas e prontidão (`detect_weak_points`, `repeated_questions_warning`, `readiness`, #17)

- **Ponto fraco (`D-06`, `PD-18`, `INV-52`):** ≥ 3 respostas por tópico (inclui não pontuadas) e ≥ 10 por domínio (só pontuadas), com percentual **bruto** `< 70%` (arredondado a 2 casas apenas para exibição), ordenados do pior ao melhor e limitados a 3; sem amostra suficiente → `"ainda sem dados suficientes"`.
- **Repetidas (`RF-32`, `D-59`, `INV-73`):** rótulo `"estimativa menos confiável: questões repetidas"` a partir de `REPEATED_SCORED_THRESHOLD = 10` das 50 pontuadas.
- **Prontidão (`RF-12`, `Q-09`, `INV-40`):** `inicial` (sem histórico, < 10 respostas pontuadas ou acerto geral < 50%); `quase_pronto` (acerto geral ≥ 75% — ou ≥ 80% na reta final, quando `0 <= days_to_exam <= 7` — e ≥ 10 pontuadas em cada um dos 4 domínios); `em_progresso` nos demais casos. **Prova já passada (`days_to_exam < 0` ou `None`):** fora da reta final, vale o limiar padrão de **75%**.

### 5.6 Endpoints de estudo avulso (`/questions/next`, `/answers`, `/review-queue`, #20)

**`POST /users/{id}/questions/next` (`NextQuestionsUseCase`, RF-04, D-03, D-26).** Numa única transação (`UnitOfWork`): confere o aluno (404), carrega questões ativas, tentativas, `ReviewState` e simulados em andamento, escolhe até `n` com `pick_next_questions` (5.1; as questões de simulado em andamento ficam fora, INV-17) e, para cada uma, chama `served_questions.serve`. `serve` cria o registro `(user_id, question_id)` ou, se ele já existe, **renova** `served_at` e zera `answered_at` (D-03: reentrega sem resposta recomeça o relógio; reentrega depois de respondida reabre a questão). `n` é `StrictInt` entre 1 e 20: `true`, `1.5`, `"3"`, `0` e `21` dão 422.

**Atomicidade e ordem de `serve_many` (corrida do PR #97).** O caso de uso grava todas as entregas de um `/next` numa única chamada, `served_questions.serve_many`, que emite **um** `INSERT ... ON CONFLICT (user_id, question_id) DO UPDATE SET served_at = excluded.served_at, answered_at = NULL` (D-03: cria ou renova; `postgresql.insert` ou `sqlite.insert`, mesma semântica). Dois problemas apareceram contra Postgres real e ficaram resolvidos assim:

1. **Unicidade.** Dois `/next` simultâneos do mesmo aluno liam "sem registro" e ambos inseriam; o segundo estourava `uq_served_questions_user_question` (500). Com o upsert, quem decide é o banco, sem janela entre ler e gravar. (A primeira correção, `INSERT` num `SAVEPOINT` com renovação no `IntegrityError`, tirou a unicidade mas não resolvia o item 2.)
2. **Deadlock.** Com 8 `/next` concorrentes e `n=20`, cada transação gravava as questões na ordem em que as sorteou, travava linhas em ordens diferentes e o Postgres abortava com `DeadlockDetected` (SQLSTATE `40P01`). `serve_many` ordena os ids (`sorted(set(ids))`) antes do `VALUES`, então toda transação trava as linhas na mesma ordem. Medido na aplicação real (Postgres 16 e uvicorn, 8 POSTs concorrentes em 10 rodadas): antes 17 respostas 200 e 63 respostas 500 (de 80); depois 80 respostas 200 e nenhum deadlock no log.

**Rede de proteção.** `translate_transient_errors` converte `DeadlockDetected` e `SerializationFailure` (SQLSTATE `40P01` e `40001`), na gravação e no `commit` da UoW, em `TransientConflictError` (subclasse de `ConflictError`), sem repassar a mensagem do driver (pode ter SQL e parâmetros). `NextQuestionsUseCase` refaz a operação inteira, em nova UoW, até 3 tentativas com espera curta (50 ms vezes o nº da tentativa); esgotadas, devolve `ConflictError`, que o handler padrão do #14 entrega como **409** `{"detail": ...}`, nunca 500. Testes: ordem determinística e renovação (`test_persistence.py`), mapeamento de SQLSTATE, retry e 409 (`test_study_endpoints.py`) e, só com `DATABASE_URL` de PostgreSQL, a corrida real de 8 threads (`test_serve_concorrente_postgres.py`). No SQLite, o driver `pysqlite` legado não emite `BEGIN` sozinho e um SAVEPOINT aberto antes de qualquer escrita confirmaria a transação; por isso `db.py` aplica a receita do SQLAlchemy (`isolation_level = None` no evento `connect` e `BEGIN` explícito no evento `begin`, só para SQLite), e um `rollback()` depois de `serve` não deixa linha em `served_questions`.

**`POST /users/{id}/answers` (`SubmitAnswerUseCase`, RF-06, RF-07, RF-08, RF-28, RNF-06).** Numa transação única (INV-15):

1. aluno (404) e questão (404);
2. trava de simulado: se a questão está em simulado em andamento do aluno, 409 (INV-17, D-08);
3. guarda A3 (ADR-0013, INV-63): sem registro em `served_questions` ou já respondido, 409;
4. `grade(question, selected)` (5.4), único ponto de correção (INV-14); chave fora das opções lança `ValidationError` (422);
5. `mark_answered` por `UPDATE` condicional (`answered_at IS NULL`), que fecha a entrega e dá `response_time_seconds = answered_at - served_at` (INV-66); duas respostas concorrentes não fecham duas vezes (a perdedora recebe 409);
6. grava `Attempt` (`scored=True`, `mock_exam_id=None`), calcula a caixa com `update_leitner` (primeira resposta parte da caixa 1, D-04) e faz `upsert` do `ReviewState` com `due_at = next_due(caixa, agora)` (INV-23);
7. `commit` único; só então o feedback (`correct_keys`, `explanation`, `why_wrong`, `source_ref`) sai na resposta (INV-11). Qualquer falha antes do `commit` desfaz tudo, inclusive o fechamento da entrega, que segue aberta (INV-15).

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant R as Router /answers
    participant U as SubmitAnswerUseCase
    participant G as grade (rules)
    participant DB as UnitOfWork (SQL)
    C->>R: POST /users/{id}/answers (question_id, selected)
    R->>U: execute(user_id, question_id, selected)
    U->>DB: users.get_by_id / questions.get_by_id
    DB-->>U: aluno e questão (senão 404)
    U->>DB: mock_exams.list_in_progress_by_user
    DB-->>U: simulados em andamento (questão dentro: 409 INV-17)
    U->>DB: served_questions.get
    DB-->>U: entrega aberta (senão 409 A3, INV-63)
    U->>G: grade(question, selected)
    G-->>U: correct (chave inválida: 422)
    U->>DB: mark_answered (UPDATE condicional)
    DB-->>U: ServedQuestion fechada e tempo (INV-66)
    U->>DB: attempts.add e review_states.upsert (Leitner)
    U->>DB: commit
    U-->>R: AnswerFeedback
    R-->>C: 200 AnswerResult (correct_keys, explanation, why_wrong, source_ref)
```

**Ordem dos erros em `/answers`:** (1) 404 aluno ou questão inexistente; (2) 409 questão em simulado em andamento (INV-17); (3) 409 guarda A3, não servida ou já respondida (INV-63); (4) 422 de entrada, que pode vir antes de tudo, do Pydantic (`selected` vazio, chave malformada, campo extra), ou de `grade`, para chave fora das opções da questão (só depois dos 404 e 409, porque depende da questão). O 409 de simulado vem antes do A3 de propósito: a questão de simulado nunca é "servida" pelo estudo avulso e a mensagem correta é a do simulado.

**Decisões do PR #97 sobre a seleção:**

- **Chaves a mais em questão de resposta única** (`selected=["A","B"]` com gabarito `A`): `correct=false`, **sem nota parcial** e **sem 422**. O conjunto selecionado é comparado por igualdade exata com `correct_keys` (INV-13); só chave que não existe nas opções é erro de entrada.
- **Normalização:** cada chave passa por `strip()` (`selected=[" A "]` vale `"A"`), na correção e no `Attempt` gravado.
- **Chave fora das opções** (`"Z"`): 422 e **a entrega não é consumida**: o `ValidationError` sai antes de `mark_answered`, a transação é desfeita e o aluno pode responder a mesma entrega depois.

**`GET /users/{id}/review-queue` (`GetReviewQueueUseCase`, RF-08, INV-64).** Confere o aluno (404), lista os `ReviewState` com `due_at <= agora` (relógio injetado) e devolve só as questões **ativas** (`is_active`), como `QuestionPublic` sem campos proibidos (INV-10), com `box` e `due_at`; `total_due` é o tamanho da lista. Questão desativada depois de respondida sai da fila, mas suas tentativas históricas ficam.

### 5.7 Endpoints de simulado (`/mock-exams`, `/submit`, `GET /mock-exams/{id}`, #21)

**Fluxo.** `POST /users/{id}/mock-exams` (`StartMockExamUseCase`) cria o simulado e devolve as questões sem gabarito nem o marcador de não pontuada (INV-10, INV-69); `POST /users/{id}/mock-exams/{mid}/submit` (`SubmitMockExamUseCase`) corrige e finaliza numa transação única (INV-29, evento conceitual `SimuladoFinalizado`, EV-10); `GET /users/{id}/mock-exams/{mid}` (`GetMockExamResultUseCase`) relê o resultado imutável (PD-23, INV-61, INV-73).

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant R as Router /mock-exams
    participant S as Start e SubmitMockExamUseCase
    participant DB as UnitOfWork (SQL)
    C->>R: POST /users/{id}/mock-exams (kind, domain?)
    R->>S: StartMockExamUseCase.execute
    S->>DB: users.get_by_id (senão 404)
    S->>DB: abandona vencidos e commit (D-50)
    S->>DB: mock_exams.create (índice único parcial, INV-54)
    DB-->>S: criado, ou violação de unicidade (409)
    S->>DB: commit
    R-->>C: 201 MockExamPublic (sem gabarito, sem marcador)
    C->>R: POST /users/{id}/mock-exams/{mid}/submit (answers, finish_mode)
    R->>S: SubmitMockExamUseCase.execute (com retry)
    S->>DB: mock_exams.get_by_id (404 de outro aluno, 409 se não está em andamento)
    S->>S: prazo e abandono (409), chaves fora do simulado (422), correção pura
    S->>DB: mock_exams.finish (UPDATE condicional: reivindica a transição)
    DB-->>S: só uma transição vence, as outras dão 409
    S->>DB: attempts.add_many e review_states (em ordem de question_id)
    S->>DB: commit
    R-->>C: 200 MockExamResult (feedback, nota, 15 não pontuadas reveladas)
    C->>R: GET /users/{id}/mock-exams/{mid}
    R-->>C: 200 MockExamResult idêntico (409 se ainda não finalizado)
```

**Ordem dos erros.** Em `POST /mock-exams`: (1) 404 aluno; (2) 409 já existe completo em andamento (INV-54), checado depois de abandonar os vencidos; (3) 409 banco insuficiente com `reason` e `shortages` (RF-31, INV-71) ou sem questões livres no domínio; (4) 422 corpo inválido (domínio ausente no `kind="domain"`, domínio no completo). Em `submit`: (1) 404 aluno ou simulado inexistente ou de outro aluno (INV-56); (2) 409 simulado já finalizado ou abandonado (INV-27); (3) 409 prazo: envio manual depois de `deadline_at`, ou qualquer envio depois de `deadline_at` + 2 min (o simulado vira `abandoned`), ou de domínio depois de 7 dias (INV-53, D-50); (4) 422 resposta a questão que não é do simulado (INV-28); (5) 409 perdeu a corrida de envio ou excedeu as 3 tentativas do retry. Em `GET`: (1) 404; (2) 409 "Resultado disponível somente para simulados finalizados" enquanto o simulado está em andamento ou foi abandonado.

**Decisão: `GET` antes do envio é 409.** O resultado carrega gabarito, explicações e as 15 não pontuadas reveladas (INV-11, INV-69), que só podem sair depois da submissão; por isso, em andamento (completo ou de domínio), o `GET` responde 409. A issue #21 pede só a releitura de simulado finalizado (404 se não é do aluno) e não pede visão intermediária; o rascunho das respostas em andamento vive no Redis da `agent-api` (D-48), não na Study API.

**Um completo em andamento por aluno (INV-54): índice único parcial.** A checagem em código (`list_in_progress_by_user`) não basta: duas criações simultâneas passam juntas por ela (reproduzido em Postgres 16: com 2 criações simultâneas as 2 venceram; com 8, 25 de 40 tentativas viraram 201, em vez de 5). A tabela `mock_exams` ganhou o índice único parcial `uq_mock_exams_user_full_in_progress` em `(user_id) WHERE kind = 'full' AND status = 'in_progress'` (Postgres e SQLite). O de domínio fica fora do índice (vários em andamento, INV-54) e o abandonado ou finalizado deixa de contar. `create` traduz a violação desse índice (e só dela) no mesmo 409 da checagem em código ("Já existe um simulado completo em andamento para este aluno (INV-54)."), então N criações simultâneas dão exatamente um 201 e N-1 409. O projeto não tem migração (`create_all` no startup): um banco já criado precisa do `CREATE UNIQUE INDEX` aplicado à mão.

**Reivindicação antes das gravações.** O `submit` calcula tudo em memória e, **antes** de gravar `attempts` e `review_states`, executa `mock_exams.finish`, um `UPDATE ... WHERE status = 'in_progress'` (`rowcount` 0 vira 409). Só o envio que ganha a transição chega às gravações; os demais esperam o lock da linha e recebem 409 (antes, o select-then-insert de `review_states` de aluno sem histórico estourava `uq_review_states_user_question`, 500). Se uma gravação falhar depois, a transação inteira é desfeita, inclusive a reivindicação (INV-29).

**Ordem e atomicidade das gravações (deadlock cruzado).** `attempts.add_many`, `review_states.get_many_locked` (`SELECT ... FOR UPDATE` por `question_id`, ignorado no SQLite) e `review_states.upsert_many` (um `INSERT ... ON CONFLICT DO UPDATE`, que também serve a `/answers`) trabalham em ordem de `question_id`. Completo e de domínio do mesmo aluno com questões em comum (exceção da INV-59) travam as mesmas linhas na mesma sequência; o lock também impede dois envios de calcularem a caixa de Leitner a partir do mesmo valor antigo.

**Retry.** `translate_transient_errors` envolve os flushes, os `UPDATE` condicionais, o `upsert_many` e o `commit`; `app/application/retry.py` (`run_with_retry`, 3 tentativas, espera de 50 ms vezes a tentativa) refaz a operação inteira, em transação nova, nos casos de `StartMockExamUseCase`, `SubmitMockExamUseCase` e `NextQuestionsUseCase`. Esgotadas, vira o 409 padronizado "Muitas requisições simultâneas para este aluno; tente novamente." (`RF-13`), sem expor o erro do banco.

**Abandono sob demanda (D-50).** `release_expired_mock_exams` abandona os vencidos (completo: prazo + 2 min; de domínio: 7 dias), faz `commit` e devolve os que seguem abertos. Roda em `POST /mock-exams`, `POST /questions/next` e `POST /answers`, antes da trava da INV-17, para que um simulado vencido libere o estudo avulso mesmo que o aluno nunca volte ao simulado. Se outra requisição abandonou o mesmo simulado primeiro, a perda da corrida é ignorada (o simulado já não está em andamento).

**Limitação aceita da Fase 1: `finish_mode` vem do cliente.** Sem autenticação (RC-07), quem chama o `submit` informa `finish_mode`; mandar `"automatic"` ganha a tolerância de 2 minutos que, pelo ADR-0014, é só do envio automático da `agent-api`. O dano é limitado (2 minutos num simulado de estudo do próprio aluno, sem ranking). Registrada em [debito-tecnico.md](../debito-tecnico.md); a correção natural é a Study API aceitar `automatic` só de chamador autenticado, junto da autenticação.

**Testes.** `tests/integration/test_mock_exam_endpoints.py` (fluxo, prazo, recusa, INV-59 e INV-73, rollback), `test_mock_exam_revisao_pr98.py` (índice único, ordem e reivindicação, retry, abandono em `/next` e `/answers`, resultado de domínio, INV-68 e INV-70, nota exata) e `test_mock_exam_concorrencia_postgres.py` (corridas reais; exige `DATABASE_URL` de Postgres e fica pulado no SQLite).

### 5.8 Endpoint de progresso (`GET /users/{id}/progress`, #22)

**Fluxo.** `GetProgressUseCase` agrega tudo em SQL, sem N+1 e sem carregar tentativas em memória. Primeiro verifica o aluno e abandona os simulados vencidos (D-50, a única escrita, com `commit`); depois fecha essa transação e abre outra em **snapshot único**, na qual roda as consultas de leitura. As regras (acerto, prontidão, pontos fracos, dias até a prova) são funções puras de `rules.py` aplicadas aos agregados.

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant R as Router /progress
    participant U as GetProgressUseCase
    participant DB as UnitOfWork (SQL)
    C->>R: GET /users/{id}/progress
    R->>R: valid_user_id (NUL, controle ou mais de 128 caracteres: 404)
    R->>U: execute(user_id)
    U->>DB: users.get_by_id (senão 404)
    U->>DB: mock_exams.list_in_progress_by_user
    U->>DB: abandona vencidos (D-50) e commit, ou rollback se não houve
    U->>DB: begin_snapshot (REPEATABLE READ READ ONLY no Postgres)
    U->>DB: get_attempt_totals
    U->>DB: get_scored_domain_stats e get_topic_stats
    U->>DB: get_due_reviews_summary (contagem e prévia de 5)
    U->>DB: get_full_mock_pass_stats
    U->>DB: list_recent_finished_mock_exams (10) e get_scored_domain_stats_by_mock_exams
    U->>U: rules (readiness, detect_weak_points) e montagem de ProgressData
    R-->>C: 200 ProgressOut (sem campos proibidos nem marcador de não pontuada)
```

**Consultas fixas.** Dez `SELECT`, o mesmo número com 1 ou com milhares de tentativas e com 1 ou com mais de 10 simulados (`test_numero_de_consultas_nao_cresce_com_tentativas_nem_simulados`, evento `before_cursor_execute`); no Postgres soma-se o `SET TRANSACTION` do snapshot. Se houver simulado em andamento, o `selectinload` dos itens acrescenta uma consulta, independente do volume de tentativas.

| # | Consulta | Índice usado |
|---|---|---|
| 1 | aluno por id | chave primária `users` |
| 2 | simulados em andamento do aluno | `ix_mock_exams_user_status` |
| 3 | totais: todas, pontuadas, pontuadas certas | `ix_attempts_user_answered` (prefixo `user_id`) |
| 4 | por domínio, só pontuadas (junta `questions`) | `ix_attempts_user_answered` e chave primária de `questions` |
| 5 | por tópico, todas, mais tempo médio do avulso | `ix_attempts_user_answered` e chave primária de `questions` |
| 6 | contagem das revisões vencidas de questão ativa | `ix_review_states_user_due` |
| 7 | prévia das 5 primeiras vencidas (`due_at`, `question_id`) | `ix_review_states_user_due` |
| 8 | completos finalizados e aprovados (taxa, INV-57) | `ix_mock_exams_user_status` |
| 9 | os 10 últimos finalizados (`finished_at` e `id` decrescentes) | `ix_mock_exams_user_status` |
| 10 | resultado por domínio desses 10, só pontuadas | `ix_attempts_mock_exam` |

**Snapshot único (revisão do PR #99).** São vários `SELECT`; em `READ COMMITTED` (padrão do Postgres) cada um enxerga o que foi confirmado até aquele instante. Com o aluno respondendo durante a leitura, `sum(by_topic.answered)` e `sum(by_domain.answered)` deixavam de bater com `total_answered` (reproduzido em Postgres 16: 212 de 400 leituras divergentes com um escritor contínuo e 16 leitores, 0 de 400 depois da correção; a QA tinha medido 3,2% com a API real). `begin_snapshot` emite `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY` como primeiro comando da transação de leitura: todas as consultas veem a mesma versão do banco, sem travar escritores e sem retry (leitura somente leitura não falha por serialização). O abandono sob demanda fica **fora** do snapshot (precisa escrever) e termina antes dele. No SQLite o método não faz nada: a transação de leitura já isola os escritores. Os demais casos de uso seguem em `READ COMMITTED`; só este endpoint lê agregados em vários passos. Testes: `test_progress_snapshot_postgres.py` (injeta uma escrita entre as consultas e roda 16 leitores com um escritor; só com `DATABASE_URL` de Postgres) e `test_progress_revisao_pr99.py` (o snapshot é o primeiro comando; o SQL emitido).

**Regras das não pontuadas (D-52 item 2, RN-10).** As 15 não pontuadas do completo entram em `total_answered` e **nas respostas por tópico**; ficam fora do acerto geral, de `by_domain`, da taxa e do resultado por domínio do histórico, da prontidão e da nota (INV-38, INV-40, INV-70). Decisão registrada: `by_topic` e os pontos fracos **por tópico** incluem as 15 não pontuadas (D-52 item 2, INV-38, INV-52), porque o aluno precisa ver onde errou, inclusive nelas; domínio, acerto geral, prontidão e nota não incluem, porque medem o desempenho no exame. A consequência visível é `sum(by_topic.answered) == total_answered` e `sum(by_domain.answered) <= total_answered`. O tempo médio por tópico usa só o estudo avulso (D-53, INV-66): tentativa de simulado não tem tempo de resposta confiável.

**Histórico.** Os 10 últimos finalizados, do mais recente ao mais antigo (`finished_at` e `id` decrescentes, desempate determinístico). O `by_domain` de cada item é calculado só sobre as pontuadas, o mesmo valor que a submissão devolveu. `estimated_scaled_score`, `passed` e os avisos do RF-32 só existem no completo.

**Id de caminho inválido.** `valid_user_id` e `valid_mock_exam_id` (`app/api/dependencies.py`) rejeitam, antes de qualquer acesso ao banco, id vazio, com mais de 128 caracteres ou com caractere não imprimível (NUL e demais de controle), com o `404` padronizado `{"detail": ...}`. Vale para todo router com `user_id` ou `mock_exam_id` no caminho. Sem isso, um NUL chegava ao driver do Postgres e virava `500 text/plain`. O `question_id` vem no corpo e é validado pelo schema.

**Testes.** `test_progress_endpoint.py` (fluxos, dias até a prova, limites de ponto fraco, não pontuadas, histórico, RF-32 e isolamento), `test_progress_revisao_pr99.py` (mutantes M4, M5, M9, M10, M11, M14 e M15; limites 69% e 70%; desempate; volume de 3000 tentativas conferido contra o cálculo em Python; consultas sem N+1), `test_progress_snapshot_postgres.py` (snapshot em Postgres) e `test_path_ids.py` (ids inválidos nos 9 endpoints com id de caminho).

### 5.9 Eventos de domínio somente documentados (D-16, PD-02) e políticas já decididas

No MVP, os eventos de domínio são **apenas documentados** — não há barramento, fila nem tabela de eventos (`D-16`, `PD-02`). A tabela abaixo registra onde cada evento conceitual ocorre no fluxo síncrono da `study-api`:

| Evento conceitual | Caso de uso / ponto do fluxo | Efeito persistido na mesma transação |
|---|---|---|
| `AlunoCadastrado` (EV-04) | `CreateUserUseCase` (`POST /users`) | Criação de `users` |
| `QuestaoApresentada` (EV-05) | `NextQuestionsUseCase` (`POST /users/{id}/questions/next`) | Upsert em `served_questions` (`answered_at = NULL`, guarda A3) |
| `QuestaoRespondida` (EV-06) | `SubmitAnswerUseCase` (`POST /users/{id}/answers`) | `mark_answered` + `attempts.add` |
| `RevisaoAgendada` (EV-08) | `SubmitAnswerUseCase` e `SubmitMockExamUseCase` (`update_leitner` + `next_due`) | Upsert em `review_states` |
| `SimuladoIniciado` (EV-09) | `StartMockExamUseCase` (`POST /users/{id}/mock-exams`) | Criação de `mock_exams` + `mock_exam_items` |
| `SimuladoFinalizado` (EV-10) | `SubmitMockExamUseCase` (`POST /users/{id}/mock-exams/{mid}/submit`) | `mock_exams.finish` + `attempts.add_many` + `review_states.upsert_many` |
| `SimuladoAbandonado` (sem EV no catálogo) | `expire_abandoned_mock_exams` / `release_expired_mock_exams` (sob demanda em `POST /mock-exams`, `/questions/next`, `/answers` e `GET /progress`; também na submissão vencida) | `mock_exams.mark_abandoned` (`status = 'abandoned'`) |

**Políticas já decididas na Fase 0.5 (sem ADR novo necessário na Fase 1):**
- **Questões em branco no simulado (`D-03`):** questões não respondidas na submissão contam como erradas (`selected = ()`, `correct = False`), entram nas tentativas e voltam à caixa 1 do Leitner.
- **Definição de acerto (`D-05`, `D-06`, `D-52`):** usa **todas** as tentativas (avulsas e de simulado), não só a última; as 15 não pontuadas entram apenas em `total_answered` e `by_topic` (e ponto fraco por tópico), ficando fora do acerto geral, `by_domain`, nota, taxa de aprovação e prontidão (`RN-10`).

### 5.10 CLI do relatório do banco de questões (RF-33, RF-34, #85)

`python -m app.cli.bank_report [--json]` (`app/cli/bank_report.py`, caso de uso em `app/application/use_cases/bank_report.py`, regras em `app/domain/rules.py`, consultas em `SQLAlchemyBankReportQueryRepository`). Somente leitura, sem HTTP e sem nome de aluno. **A saída traz o gabarito (`correct_keys`) e por isso é sensível:** uso do mantenedor via CLI; não deve ser colada em chat com o LLM (regra de ouro; ADR-0001 e ADR-0015). Decisões:

- **Primeira tentativa (D-60):** a de menor `answered_at` por aluno e questão; empate por `id` (UUID v4: determinístico, mas arbitrário, pois não há sequência de criação). Tentativas com `scored=false` **contam** como primeira tentativa: RF-34 e D-60 não definem, INV-23 trata as não pontuadas como respostas normais, e filtrá-las faria a 2ª exposição virar "primeira" e inflaria o acerto. Só questões ativas entram (INV-64).
- **Distribuição por alternativa:** um `selected` com chave fora das opções da questão entra na distribuição (não é descartado).
- **Faixas (D-60):** só com amostra >= 5 (`BANK_REPORT_MIN_SAMPLE`). `low_accuracy` (< 20%) e `high_accuracy` (> 95%) comparam contagens exatas, sem arredondar; só a exibição arredonda a 2 casas. `distractor_beats_key`: alguma alternativa errada foi escolhida por mais alunos que a chave correta menos votada (em escolha única, que o gabarito); empate não sinaliza. Ordenação: menor acerto exato primeiro, sem amostra no fim, empate por id da questão.
- **Consultas:** 4 consultas constantes (metadados das ativas, alunos que esgotaram cada domínio, estatística de repetidas nos completos finalizados, primeiras tentativas), sem N+1. A 4ª agrega com `GROUP BY` (questão, acerto, resposta); a distribuição por alternativa é somada em Python a partir de `CAST(selected AS text)`, porque não há forma portátil entre SQLite e PostgreSQL de expandir JSON em SQL.
- **Snapshot:** a sessão abre com `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY` no PostgreSQL (mesmo padrão do `/progress`, ADR-0016); no SQLite é no-op.
- **Códigos de saída:** `0` relatório em stdout; `2` em falha tratada (configuração inválida, banco inacessível, dados inconsistentes, erro de E/S) e em argumento inválido (argparse). Erros não mostram URL, host nem senha (só o tipo da exceção). stdout e stderr são reconfigurados para UTF-8 (o console do Windows usa cp1252).
- **Testes:** `tests/unit/test_bank_report_rules.py`, `tests/integration/test_bank_report.py`, `test_bank_report_revisao_pr108.py` e `test_bank_report_postgres.py` (pula sem `DATABASE_URL` de PostgreSQL).

### 5.11 Reporte de questão (`POST /users/{id}/question-reports`, RF-35, #86)

Router `app/api/routers/reports.py`, caso de uso `ReportQuestionUseCase` (`app/application/use_cases/reports.py`), uma transação por pedido. Registra o reporte **sem alterar** a questão, as tentativas, a revisão espaçada nem o simulado (`INV-75`); a correção do banco, se houver, é por PR (D-37). Resposta `201` (`QuestionReportOut`). Regras, na ordem em que são checadas:

| Situação | Status |
|---|---|
| Aluno inexistente ou `question_id` inexistente | 404 |
| Questão de simulado **em andamento** do aluno (só pode ser reportada depois da submissão) | 422 |
| Questão nunca servida ao aluno no estudo avulso (`served_questions`, D-26) nem respondida por ele | 422 |
| Aluno já reportou essa questão (qualquer categoria) | 409 |
| Categoria fora da lista fechada, campo extra, `question_id` vazio ou com caractere de controle | 422 (schema) |

A unicidade também é garantida pelo banco (`UNIQUE(user_id, question_id)`). A contagem agregada por questão ativa e categoria (`count_reports_by_question_and_category`, sem nome de aluno, RNF-30) alimenta o relatório do banco (seção 5.10, RF-33). O mcp-server expõe a rota como a tool `report_question` ([ADR-0017](../adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md)), sem retry.

### 5.12 Cronograma de estudo (`build_study_plan`, RF-37, #133, ADR-0018)

Função pura em `app/domain/study_plan.py` (sem I/O, sem relógio, sem LLM; só biblioteca padrão e `exam_spec`). O `GetProgressUseCase` a chama com os números que já calculou e devolve o resultado no campo `study_plan` do `ProgressOut`; não há endpoint novo (alternativas e consequências no [ADR-0018](../adr/0018-cronograma-calculado-pela-study-api-dentro-do-progresso.md)).

**Entradas:** um `TopicSnapshot` por tópico do exame (respondidas e certas), `days_to_exam` (calculado com o `Clock` injetado; `None` sem data ou com a prova passada), `exam_date_passed`, os tópicos e domínios dos pontos fracos e os tópicos da prévia da fila de revisão (até 5 itens).

**Estado de cada tópico** (rótulo fechado, também no payload):

| Condição | Estado | Motivo |
|---|---|---|
| menos de 3 respostas (`MIN_ANSWERS`), nenhuma | `a_estudar` | `novo` |
| menos de 3 respostas, 1 ou 2 | `a_estudar` | `pouca_pratica` |
| 3 ou mais e acerto abaixo de 70% (`MASTERY_PCT`) | `revisar` | `acuracia_baixa` |
| 3 ou mais, acerto de 70% ou mais e revisão vencida na prévia | `revisar` | `revisao_vencida` |
| 3 ou mais, acerto de 70% ou mais, sem revisão vencida | `visto` | `dominado` |

**Prioridade do que falta** (desempate final sempre pela ordem do guia, que dá determinismo): (1) `revisar` por acerto baixo: pontos fracos primeiro, depois domínio fraco, depois do pior acerto ao melhor; (2) `revisar` só por revisão vencida, do pior acerto ao melhor; (3) `a_estudar`: domínio fraco antes, depois maior peso do exame, depois quem já começou.

**Calendário:**

| Situação | `mode` | Resultado |
|---|---|---|
| prova passada | `prova_passada` | sem períodos; resumo e aviso |
| sem data | `sem_data` | semanas de 3 tópicos (`TOPICS_PER_WEEK_NO_DATE`), aviso para informar a data |
| 0 a 7 dias (0 conta como 1) | `diario` | um período por dia, 2 tópicos por dia (`TOPICS_PER_DAY`); o excedente vai para `unscheduled` ("não cabe no prazo"), já na ordem de prioridade (fracos primeiro) |
| 8 dias ou mais | `semanal` | `ceil(dias/7)` semanas, no máximo 8 (`MAX_WEEKS`), divididas de forma pareja; só períodos com itens |
| tudo visto | o do calendário | sem períodos; aviso para manter revisões e fazer simulados (com revisão vencida, só ela é agendada) |

**Saída:** `StudyPlan` com `mode`, `days_to_exam`, `horizon_weeks`, `summary` (`total`, `seen`, `to_review`, `to_study`, `unscheduled`), `periods`, `unscheduled`, `covered` (já visto) e `notice`. Cada item traz só `topic`, `domain`, `name_pt`, `status`, `reason`, `answered` e `accuracy_pct`: sem `question_id`, gabarito nem texto de questão (RNF-01, INV-62).

**Testes:** `tests/unit/test_study_plan.py` (37 casos: estados, limiares, prioridades, calendário, determinismo, bordas, entradas inválidas) e `tests/integration/test_study_plan_endpoint.py` (8 casos de contrato: aluno novo, muda com o progresso e é determinístico, poucos dias, prova passada, sem campos proibidos e a **ligação do caso de uso**: revisão vencida da prévia, pontos fracos de tópico e de domínio e o empate de acerto na lista de fracos). **Mutação manual** (rodadas da dev-engineer e da revisão, 30 mutantes: limiar, mínimo de respostas, revisão vencida, pesos, desempates, arredondamento das semanas, bordas de 7 e 0 dias, constantes, prova passada, motivo, ritmo sem data, ordem do acerto, avisos de prazo curto e longo e a ligação do caso de uso com fracos e prévia): todos mortos, **exceto 3 equivalentes**: trocar `order[item.topic]` por `0` nos três desempates pela ordem do guia não muda nada, porque o `sorted` é estável e os itens já entram na ordem do guia; a chave explícita é defesa em profundidade, não comportamento observável.

**Limites:** a fila de revisão entra pela prévia; limiares e ritmo são premissas (ADR-0018). O `mcp-server` e a `agent-api` repassam o campo sem conhecê-lo; `get_progress` o entrega também ao LLM (sem gabarito).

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

- `NotFoundError` → `404 Not Found` (`ErrorResponse`)
- `MockExamRefusedDomainError` → `409 Conflict` (`MockExamRefusedError` com `reason` e `shortages`, `RF-31`, `INV-71`)
- `ConflictError` → `409 Conflict` (`ErrorResponse`; inclui `TransientConflictError`, deadlock ou serialização do banco, depois de esgotado o retry da seção 5.7)
- `ValidationError` (domínio) / `RequestValidationError` (Pydantic) → `422 Unprocessable Content` (`ErrorResponse`)

## 8. Decisões relacionadas

- [ADR-0001](../adr/0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0005](../adr/0005-servicos-separados-com-contextos-delimitados.md), [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md): fronteira anti-vazamento e estilo Clean/Hexagonal.
- [ADR-0009](../adr/0009-nota-do-simulado-como-estimativa-linear.md), [ADR-0010](../adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md), [ADR-0015](../adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md): nota estimada, banco curado e rascunhos.
- [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) e [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md): guarda A3 (`served_questions`) e prazo/envio automático do simulado.
- Decisões de produto/domínio em [duvidas-em-aberto.md](../dominio/duvidas-em-aberto.md): D-03, D-05, D-06, D-07, D-12, D-16, D-19, D-23, D-24, D-37, D-47, D-49 a D-59.
- [ADR-0016](../adr/0016-consistencia-e-concorrencia-na-study-api.md): consistência e concorrência (`serve_many` ordenado com `ON CONFLICT` e retry, índice único parcial do INV-54 e snapshot `REPEATABLE READ READ ONLY` em `/progress`; seções 5.6 a 5.8). É o único ADR novo da Fase 1; as demais decisões seguiram os ADRs aceitos e as decisões D-01 a D-64.

## 9. Fechamento da Fase 1: cobertura e análise estática (issue #25)

Medições no fechamento da Fase 1 (Python 3.13.7, SQLite em memória; testes de concorrência/snapshot em Postgres pulados localmente sem `DATABASE_URL` de Postgres: 8 testes em `test_mock_exam_concorrencia_postgres.py`, `test_progress_snapshot_postgres.py` e `test_serve_concorrente_postgres.py`):

- **`pytest --cov=app --cov-branch`:** **510 passed, 8 skipped**; cobertura global de **96%** (`2429 stmts, 56 miss, 536 branches, 53 brpart`), com **100%** em `app/domain/rules.py` (`294 stmts, 124 branches`), `app/domain/exam_spec.py` e `app/infrastructure/seed.py` (`101 stmts, 36 branches`). Medição de 2026-12-02. Atualizado após a #76: 513 passed, 8 skipped (521 com PostgreSQL). Atualizado após a #85: 545 passed, 10 skipped (SQLite); 555 com PostgreSQL 16; cobertura de ramos de 97% no SQLite (medida após a #85; o 96% acima é do fechamento).
- **`ruff check .` e `ruff format --check .`:** 0 erros, 63 arquivos já formatados.
- **`bandit -c pyproject.toml -r app`:** 0 achados.
- **`pip-audit`:** **No known vulnerabilities found** (`pip-audit 2.10.1`, executado com `pip-audit .` em `study-api/`, que resolve as dependências do `pyproject.toml` e consulta o PyPI; executado em 2026-12-02).
- **Testes em Postgres (8, pulados nesta medição):** para reproduzi-los, apontar `DATABASE_URL` para um Postgres (`postgresql+psycopg://...`) e rodar, em `study-api/`, `pytest tests/integration/test_serve_concorrente_postgres.py tests/integration/test_mock_exam_concorrencia_postgres.py tests/integration/test_progress_snapshot_postgres.py` (comando da docstring de `test_serve_concorrente_postgres.py`). A QA os rodou em Postgres 16 na revisão do PR #103: 8 passed.
- **RNF-13 (parcial):** o que está comprovado é a ausência de N+1 em `GET /users/{id}/progress` (10 `SELECT` fixos com 3000 tentativas, `test_progress_revisao_pr99.py`). **Não foi medido** o p95 abaixo de 300 ms sob carga (QA-09): não há teste de carga na Fase 1. A medição fica para quando houver ambiente de carga (relacionado ao [débito de CI](../debito-tecnico.md)).
