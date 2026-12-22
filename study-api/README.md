# study-api

Serviço do contexto **Estudo** (BC-01) do Tutor AWS: a fonte única da verdade de questões, correção, revisão espaçada (Leitner), simulados e progresso, na porta 8001. É o único serviço do projeto implementado até agora (Fase 1); `mcp-server`, `agent-api` e `frontend` ainda não existem.

Regra de ouro do projeto: **o LLM nunca inventa perguntas, respostas nem correções.** Por isso o gabarito (`correct_keys`, `explanation`, `why_wrong`) só sai desta API depois de o aluno responder (RNF-01); as rotas que listam questões nunca o expõem.

**Status da Fase 1:** implementada e testada, com o fechamento **pendente da aprovação de quem responde pelo projeto** (inclui a revisão factual das 130 questões do seed e a conferência do [ADR-0016](../docs/adr/0016-consistencia-e-concorrencia-na-study-api.md)). O lote 2 do banco (130 questões, issue #76) está entregue no seed.

## Instalação

Pré-requisito: Python 3.12 ou superior (`requires-python = ">=3.12"`; o `Dockerfile` usa 3.12).

```bash
cd study-api
python -m venv .venv
source .venv/bin/activate        # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -e ".[dev]"          # só a aplicação: pip install -e .
```

As dependências diretas têm versão exata no [pyproject.toml](pyproject.toml); as transitivas não são fixadas (registrado no [débito técnico](../docs/debito-tecnico.md)).

## Configuração

Por variáveis de ambiente (ou um arquivo `.env` no diretório de execução; `.env` está no `.gitignore`). Não há `.env.example` nem segredo no código.

| Variável | Obrigatória | Padrão | Descrição |
|---|---|---|---|
| `DATABASE_URL` | sim | nenhum | URL SQLAlchemy do banco. Sem ela a aplicação não sobe. Exemplos: `postgresql+psycopg://study_app:senha@127.0.0.1:5432/study` (produção/Compose), `sqlite:///./study.db` (desenvolvimento local) |
| `QUESTION_LANG` | não | `en` | Reservada; ainda sem efeito (nada em `app/` a usa) |
| `TUTOR_LANG` | não | `pt-BR` | Reservada; ainda sem efeito (nada em `app/` a usa) |
| `LOG_LEVEL` | não | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` ou `CRITICAL` |

Fail-fast: com `DATABASE_URL` ausente ou com o banco inacessível no startup, o processo encerra com uma mensagem curta, sem traceback. Os logs saem em JSON, com `correlation_id` (cabeçalho `X-Request-ID`, gerado se faltar).

## Como rodar

```bash
export DATABASE_URL="sqlite:///./study.db"     # PowerShell: $env:DATABASE_URL = "sqlite:///./study.db"
uvicorn --factory app.main:create_app --port 8001
```

No startup a aplicação cria as tabelas e carrega o seed (idempotente). Conferência: `curl http://127.0.0.1:8001/health` responde `{"status":"ok","database":"ok"}`. A documentação interativa do FastAPI fica em `/docs`.

Em contêiner, o [Dockerfile](Dockerfile) sobe o mesmo comando, com `--host 0.0.0.0`, na porta 8001, como usuário sem privilégios. Ele ainda não foi integrado a um Docker Compose (Fase 6).

> **Dívida conhecida: não há migração de banco.** A aplicação usa `Base.metadata.create_all`, que cria tabelas e índices ausentes mas **não altera tabela existente**. Um banco criado por versão anterior não ganha colunas nem índices novos (por exemplo o índice único parcial do INV-54). Na Fase 1 o banco é sempre recriado do zero; antes de existir banco com dados reais é preciso adotar Alembic. Ver o item no [débito técnico](../docs/debito-tecnico.md).

## Endpoints

Os endpoints de estudo (tudo exceto `/health`, `POST /users` e `/topics`) usam o `user_id` do aluno na rota, sem autenticação (ver o [débito técnico](../docs/debito-tecnico.md)). Erros seguem um corpo padronizado com status 404 (não encontrado), 409 (conflito de regra) ou 422 (entrada inválida).

| Método e rota | Função |
|---|---|
| `GET /health` | Saúde do serviço e do banco (200, ou 503 se o banco falhar) |
| `POST /users` | Cadastra aluno (201) |
| `GET /users/{user_id}` | Consulta aluno |
| `PATCH /users/{user_id}` | Altera nome, nível ou data da prova |
| `GET /topics` | Catálogo fechado de 4 domínios e 19 tópicos |
| `POST /users/{user_id}/questions/next` | Serve questões (sem gabarito) por filtro de domínio ou tópico |
| `POST /users/{user_id}/answers` | Corrige uma resposta avulsa e devolve o gabarito |
| `GET /users/{user_id}/review-queue` | Fila de revisão vencida (Leitner) |
| `POST /users/{user_id}/mock-exams` | Cria simulado completo ou de domínio (201); o completo é recusado com 409 se o banco for pequeno demais (RF-31) |
| `POST /users/{user_id}/mock-exams/{mock_exam_id}/submit` | Envia e corrige o simulado |
| `GET /users/{user_id}/mock-exams/{mock_exam_id}` | Relê o resultado de um simulado já finalizado |
| `GET /users/{user_id}/progress` | Progresso agregado, pontos fracos, prontidão, fila, histórico e o cronograma de estudo (`study_plan`, RF-37) |

Contratos, limites, campos e tabela de erros por situação estão no [LLD da study-api](../docs/lld/study-api.md) (seções 4, 5.6 a 5.8 e 7); a lista acima foi conferida contra os routers em `app/api/routers/`.

## Relatório do banco de questões (CLI)

Comando somente leitura (RF-33, RF-34), sem rota HTTP e sem nomes de alunos. Lê o banco indicado por `DATABASE_URL`:

```bash
python -m app.cli.bank_report            # texto legível (dentro de study-api/, com DATABASE_URL definida)
python -m app.cli.bank_report --json     # mesmo conteúdo em JSON
docker compose exec study-api python -m app.cli.bank_report   # só quando houver um Compose com o serviço
```

O repositório ainda não tem `docker-compose.yml` (Fase 6); a última linha vale para um Compose futuro ou externo. Saída `0` com o relatório em stdout; `2` em falha tratada (`DATABASE_URL` ausente ou inválida, banco inacessível, dados inconsistentes) ou argumento inválido, com mensagem curta em stderr, sem URL, host, senha nem traceback.

> **Atenção: a saída contém o gabarito (`correct_keys`) e é sensível.** Uso do mantenedor, só via CLI; não cole a saída em chat com o LLM (regra de ouro, ADR-0001 e ADR-0015). Regras de leitura em [banco-de-questoes.md](../docs/banco-de-questoes.md#5-como-ler-os-sinais-de-cobertura-e-banco-gasto-rf-31-rf-33) e [LLD, seção 5.10](../docs/lld/study-api.md#510-cli-do-relatório-do-banco-de-questões-rf-33-rf-34-85).

## Testes e qualidade

Dentro de `study-api/`, com o extra `dev` instalado. Os testes usam SQLite em memória por padrão e não precisam de banco externo.

```bash
pytest -q                                  # suíte inteira
pytest -q --cov=app --cov-branch           # com cobertura de linhas e ramos
ruff check . && ruff format --check .      # lint e formato
bandit -c pyproject.toml -r app            # análise estática de segurança
pip-audit .                                # vulnerabilidades das dependências (consulta o PyPI)
```

Estado medido no fechamento (2026-12-02) e reconfirmado na atualização desta documentação, em SQLite: **510 passed, 8 skipped** (atualizado após a #76: **513 passed, 8 skipped** no SQLite; 521 com PostgreSQL; após a #85: **556 passed, 10 skipped** no SQLite; 566 com PostgreSQL 16, cobertura de ramos de 97% no SQLite); cobertura global de **96%** com ramos (medida no fechamento), e **100%** em `app/domain/rules.py`, `app/domain/exam_spec.py` e `app/infrastructure/seed.py`; `ruff` sem erros; `bandit` sem achados; `pip-audit` sem vulnerabilidades conhecidas (medido no fechamento; depende da base do PyPI no dia). Detalhes no [LLD, seção 9](../docs/lld/study-api.md#9-fechamento-da-fase-1-cobertura-e-análise-estática-issue-25). A suíte emite cerca de 20 avisos (varia com a versão do Python) (`ResourceWarning` de engines de teste e a deprecação do `TestClient`), registrados no débito técnico.

Os **10 testes pulados** (8 antes da #85, mais 2 de `test_bank_report_postgres.py`) são de concorrência e de snapshot, que dependem do comportamento do PostgreSQL (deadlock, `ON CONFLICT`, índice parcial, `REPEATABLE READ`). Eles só rodam com `DATABASE_URL` de um PostgreSQL (a QA os rodou em Postgres 16 e eles passaram, na revisão do PR #103):

```bash
export DATABASE_URL="postgresql+psycopg://postgres:senha@127.0.0.1:5432/banco_de_teste"
pytest tests/integration/test_serve_concorrente_postgres.py \
       tests/integration/test_mock_exam_concorrencia_postgres.py \
       tests/integration/test_progress_snapshot_postgres.py \
       tests/integration/test_bank_report_postgres.py
```

Troque `senha` por um valor descartável; nunca use credencial real nem de ambiente compartilhado, e não versione uma `DATABASE_URL` real (`.env` está no `.gitignore`). Use um banco descartável: esses testes criam tabelas e dados nele. Um PostgreSQL 16 local pode vir, por exemplo, de `docker run --rm -e POSTGRES_PASSWORD=senha -e POSTGRES_DB=banco_de_teste -p 127.0.0.1:5432:5432 postgres:16`. Esse comando não foi executado na atualização desta documentação (sem Docker disponível); a execução em Postgres 16 citada acima é a registrada no PR #103. Não há CI ainda (débito registrado), então esses testes não rodam automaticamente.

Os testes ficam em `tests/unit` (regras puras, schemas, validação do seed), `tests/integration` (API com banco) e `tests/architecture` (fitness functions de dependência entre camadas e varredura anti-vazamento do gabarito).

## Estrutura (Clean/Hexagonal)

Estilo decidido no [ADR-0008](../docs/adr/0008-estilo-interno-clean-hexagonal.md); a regra de dependência (as setas apontam para dentro) é verificada por `tests/architecture/test_dependencies.py`. Os diagramas de componentes estão no [LLD](../docs/lld/study-api.md#2-componentes-c4-nível-3).

```text
study-api/
  app/
    domain/           regras puras, sem FastAPI nem SQLAlchemy (rules.py, exam_spec.py, entities.py, errors.py)
    application/      casos de uso (use_cases/) e portas (ports.py, retry.py)
    infrastructure/   adaptadores: SQLAlchemy (models, repositories, unit_of_work, db), seed, relógio
    api/              adaptador HTTP: routers/, schemas.py (contratos anti-vazamento), errors.py, middleware.py
    config.py         Settings por variáveis de ambiente
    main.py           raiz de composição (create_app), lifespan e fail-fast
  seed/questions.json banco de questões
  tests/              unit, integration, architecture
```

## Banco de questões (seed)

`seed/questions.json` tem `bank_version` **2.0.0** e **130 questões originais** (32 em Cloud Concepts, 38 em Security and Compliance, 44 em Cloud Technology and Services e 16 em Billing, Pricing, and Support; 19 tópicos; 41 fáceis, 65 médias e 24 difíceis; 13 de múltipla escolha), conferido por script. São os lotes 1 (65 questões, #18) e 2 (65 questões, #76); a meta de 130 de D-58 está atingida. O carregador roda no startup, é idempotente, bloqueia rascunhos (INV-74) e registra a cobertura no log. A suíte `tests/unit/test_seed_validation.py` valida o arquivo (ids únicos, domínios, `correct_keys`, `why_wrong`, mínimos por domínio).

Pendências honestas: as 130 questões (lotes 1 e 2) **aguardam a revisão factual de quem responde pelo projeto** (ADR-0015, RN-11), e o gabarito não é fixado por teste (ver [LLD, seção 3](../docs/lld/study-api.md#3-modelo-de-dados)); há questões do lote 1 já sinalizadas como defasadas ou mal calibradas (itens no [débito técnico](../docs/debito-tecnico.md)). Para adicionar ou corrigir questões, siga [banco-de-questoes.md](../docs/banco-de-questoes.md).

## Para ler a seguir

- [LLD da study-api](../docs/lld/study-api.md): componentes, modelo de dados, contratos, regras e tratamento de erros.
- [ADR-0016](../docs/adr/0016-consistencia-e-concorrencia-na-study-api.md): consistência e concorrência.
- [Débito técnico](../docs/debito-tecnico.md): atalhos assumidos e pendências.
