# Tutor AWS

Tutor virtual em chat para estudar o **AWS Certified Cloud Practitioner (CLF-C02)**. Projeto de portfólio de AI Engineer, construído com foco em arquitetura de software, documentação, DDD, qualidade e desenvolvimento seguro.

> **Estado em 2026-12-02: a Fase 1 (`study-api`) está implementada e testada, com o fechamento pendente da aprovação de quem responde pelo projeto. É o único serviço que existe; `mcp-server`, `agent-api` e `frontend` ainda são só arquitetura planejada.** Para executar o que existe, veja o [README da study-api](study-api/README.md). O README completo do sistema (com `docker compose up`) será escrito ao final do projeto (issue #48).

## A ideia central

**O LLM nunca inventa perguntas, respostas nem correções.** Uma API de estudo (Study API) é a fonte única da verdade: ela escolhe as questões, corrige e guarda o progresso. O LLM só conversa, explica e chama as ferramentas. Por isso o gabarito de uma questão só sai da Study API depois de o aluno responder (RNF-01 em [requisitos.md](docs/requisitos.md)).

## Arquitetura

Quatro contextos delimitados (DDD), cada um um serviço ([contextos-delimitados.md](docs/dominio/contextos-delimitados.md)). **Só o Estudo (`study-api`) está implementado**; os demais são planejados:

```mermaid
flowchart LR
    Aluno([Aluno]) --> Frontend["Apresentação<br/>frontend :3000"]
    Frontend --> Agent["Conversa<br/>agent-api :8000"]
    Agent --> MCP["Integração<br/>mcp-server :8002"]
    MCP --> Study["Estudo<br/>study-api :8001"]
```

| Contexto | Serviço | Papel |
|---|---|---|
| Estudo | `study-api` (8001) | **Implementado (Fase 1).** Regras de estudo e fonte única da verdade (questões, correção, progresso) |
| Conversa | `agent-api` (8000) | Planejado. O tutor: conversa, memória e orquestração do LLM |
| Integração | `mcp-server` (8002) | Planejado. Traduz entre o modelo da conversa e a API de estudo (camada anticorrupção) |
| Apresentação | `frontend` (3000) | Em andamento: rotas de proxy ([README](frontend/README.md)). Chat e painel de progresso pendentes |

**Stack:** na `study-api`, já em uso: Python 3.12+, FastAPI, SQLAlchemy 2, PostgreSQL (SQLite nos testes e no desenvolvimento local) e pytest. **Planejada** (ainda não implementada): LangGraph, MCP, Redis, Mem0 com pgvector, Langfuse v2 self-hosted, opcional e só para uso local ou demonstração (v2 em fim de vida, sem correções de segurança; ver [ADR-0007](docs/adr/0007-observabilidade-com-langfuse.md)) e Docker Compose (o PostgreSQL já é usado pela `study-api`). No `frontend`, o Next.js já está em uso (rotas de proxy).

**Estilo interno dos serviços:** Clean/Hexagonal em todos os serviços, com as mesmas camadas e a mesma regra de dependência, aceitando camadas vazias ([ADR-0008](docs/adr/0008-estilo-interno-clean-hexagonal.md), aceito; comparação em [estilo-arquitetural.md](docs/arquitetura/estilo-arquitetural.md)). O que vai em cada camada de `agent-api`, `mcp-server` e `frontend` foi decidido pelo Tech Lead por delegação em 2026-11-25 e confirmado por quem responde pelo projeto em 2026-11-25 (D-38).

**LLM local:** executar o LLM localmente (Ollama) em vez de uma API paga no desenvolvimento segue como direção, ainda sem ADR (o [system design](docs/arquitetura/system-design.md) já parte dessa premissa). **Nuvem (ADR-0011, aceito):** Docker Compose continua sendo o ambiente de desenvolvimento; a AWS (`sa-east-1`, Terraform, Bedrock na nuvem) é material de estudo, com infraestrutura **não aplicada por padrão** e aplicação pontual (até ~US$ 50) só por ação explícita da responsável; ver [ADR-0011](docs/adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) e [cloud-aws.md](docs/arquitetura/cloud-aws.md). **Observabilidade (ADR-0007, aceito):** Langfuse v2 self-hosted, opcional e só local ou demonstração; como a v2 está em fim de vida, há gatilho obrigatório de migração para a v4 antes de qualquer exposição, uso por alunos reais ou aplicação na AWS.

## Como rodar o que existe

Só a `study-api` roda hoje (Python 3.12 ou superior). A partir da raiz do repositório:

```bash
cd study-api
python -m venv .venv && source .venv/bin/activate   # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

**(a) Subir e conferir.** O `uvicorn` ocupa o terminal; a conferência é feita em outro:

```bash
# terminal 1 (dentro de study-api/, com o ambiente virtual ativo)
export DATABASE_URL="sqlite:///./study.db"          # PowerShell: $env:DATABASE_URL = "sqlite:///./study.db"
uvicorn --factory app.main:create_app --port 8001

# terminal 2
curl http://127.0.0.1:8001/health                   # {"status":"ok","database":"ok"}
```

**(b) Testar.** Independe do servidor (usa SQLite em memória), então pode rodar sem o `uvicorn` no ar:

```bash
pytest -q                                           # 556 passed, 10 skipped (SQLite); 566 com PostgreSQL (medido após a #85)
```

Variáveis de ambiente, lista de endpoints, testes em PostgreSQL, qualidade (`ruff`, `bandit`, `pip-audit`), estrutura de pastas e o aviso de que o banco ainda não tem migração (só `create_all`) estão no [README da study-api](study-api/README.md). Docker Compose do sistema completo ainda não existe (Fase 6).

### Stack completa no Windows

**Toda a stack com um comando:** `cp .env.example .env` (preencha os segredos, que vêm vazios) e `docker compose up --build`; guia em [docs/execucao-compose.md](docs/execucao-compose.md) (portas só em `127.0.0.1`, problemas comuns). Para subir `study-api`, `mcp-server`, `agent-api`, Redis e Ollama sem Docker e rodar o eval, siga [docs/execucao-windows.md](docs/execucao-windows.md).

### Como o sistema se comporta

O [system design](docs/arquitetura/system-design.md) descreve fluxos, falhas, latência, consistência e capacidade. Ele foi **aprovado por quem responde pelo projeto em 2026-11-26, com a Fase 0.5**; as dúvidas que levantou (D-25 a D-28 em [duvidas-em-aberto.md](docs/dominio/duvidas-em-aberto.md)) foram decididas pelo Tech Lead por delegação e aprovadas por quem responde pelo projeto em 2026-11-25. Decisões de quem responde pelo projeto (DS-01 a DS-03 no documento):

- **Escala-alvo:** 1 a 3 alunos simultâneos (demonstração e portfólio). O gargalo é o LLM local, e o que mudaria para escalar 100 vezes é descrito, mas não projetado.
- **Latência:** meta de p95 ≤ 10 s por turno, sem fila (D-28, decidida por delegação em 2026-11-25), e teto de 30 s, com o modo "thinking" desligado por padrão. É uma meta a validar na Fase 3, medida com a stack real.
- **Redis fora do ar:** o chat segue para conversa e leitura, sem histórico, e o registro de resposta é recusado com mensagem clara.
Aceito por delegação e aprovado por quem responde pelo projeto em 2026-11-25 ([RFC-0001](docs/rfc/0001-llm-como-componente-nao-confiavel.md), [ADR-0013](docs/adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)):

- **Guardrails:** o LLM propõe e o código decide. A chamada de registrar resposta só passa se a resposta veio do aluno naquele turno. Isso protege o registro e a correção, mas não impede o modelo de dizer em texto qual alternativa acha correta; esse risco fica documentado.

## O que já está pronto

**Fase 1, `study-api` (issues #11 a #25, PRs #88 a #103 no `main`):** 

- **Entregue:** 13 rotas (usuários, tópicos, estudo avulso, revisão espaçada, simulados, progresso e reporte de questão); 130 questões originais no seed (`bank_version` 2.0.0; lotes 1 e 2: 32, 38, 44 e 16 por domínio); 556 testes passando no SQLite (10 de PostgreSQL pulados; 566 com PostgreSQL; medido após a #85), 96% de cobertura de linhas e ramos no fechamento da Fase 1 (2026-12-02; 97% com ramos no SQLite após a #85), relatório do banco de questões somente leitura via CLI (#85), `ruff` e `bandit` sem achados. Detalhes em [lld/study-api.md](docs/lld/study-api.md), [ADR-0016](docs/adr/0016-consistencia-e-concorrencia-na-study-api.md) e [DAS](docs/das.md#3-status-por-fase).
- **Pendente:** aprovação do fechamento da fase por quem responde pelo projeto; revisão factual humana das 130 questões (ADR-0015); conferência do ADR-0016.
- **Não medido ou ausente:** p95 sob carga (RNF-13); CI; migração de banco ([débito técnico](docs/debito-tecnico.md)).

**Fase 0.5** (arquitetura e domínio, antes de qualquer código), com as issues #1 a #10, #63, #64, #73 e #80 concluídas; a #9 entregou o threat model v1; a #73, o requisito das questões não pontuadas do simulado completo (RN-10 e RF-31 em [requisitos.md](docs/requisitos.md)); a #80, o banco de questões que cresce com qualidade (RF-32 a RF-36, RN-11, RN-12 e ADR-0015); e a #10, o DAS v1 com a matriz de rastreabilidade. A fase foi aprovada por quem responde pelo projeto em 2026-11-26 ([DAS, seção 7](docs/das.md#7-aprovação-por-fase)). Na #7, os ADRs 0001 a 0008, 0010 e 0011 estão aceitos, e o 0009 foi aceito em 2026-11-25, depois da revisão da #73; na #8, a RFC-0001 foi aceita por delegação em 2026-11-25, assim como os ADRs 0012 a 0014, todos aprovados por quem responde pelo projeto em 2026-11-25:

| Entregável | Onde |
|---|---|
| Estrutura de `docs/` e templates (ADR, RFC, DAS, LLD) | [docs/](docs/README.md) |
| Requisitos funcionais e não funcionais, cenários de qualidade | [requisitos.md](docs/requisitos.md) |
| DDD: Domain Storytelling, Event Storming, glossário (linguagem ubíqua), agregados e invariantes | [docs/dominio/](docs/dominio/README.md) |
| DDD: contextos delimitados e Context Map | [contextos-delimitados.md](docs/dominio/contextos-delimitados.md) |
| Comparação Hexagonal, Onion, Clean e Vertical Slice, com decisão por serviço | [estilo-arquitetural.md](docs/arquitetura/estilo-arquitetural.md) |
| HLD: diagramas C4 níveis 1 e 2, fluxo principal, dados, premissas e riscos | [hld.md](docs/hld.md) |
| System design: fluxos críticos, orçamento de latência, falhas e degradação, consistência, capacidade e guardrails | [system-design.md](docs/arquitetura/system-design.md) |
| Implantação na AWS: mapa de serviços, região, custo por ambiente (proposta, não aplicada) | [cloud-aws.md](docs/arquitetura/cloud-aws.md) |
| ADRs 0001 a 0016: **aceitos** o 0001 a 0008, o 0010 e o 0011; **aceitos por delegação em 2026-11-25** (aprovados por quem responde pelo projeto em 2026-11-25) o 0012 (`GET /progress` pela tool `get_progress`), o 0013 (guardas de ação) e o 0014 (rascunho e envio do simulado); o 0009 (nota do simulado), revisado pela issue #73, **aceito por quem responde pelo projeto** em 2026-11-25; o 0015 (rascunhos de questões por LLM com revisão humana, issue #80), **aceito por quem responde pelo projeto** em 2026-11-26; o 0016 (consistência e concorrência na study-api, issue #25), aceito (2026-12-02), pendente de conferência por quem responde pelo projeto na aprovação do fechamento da Fase 1 | [docs/adr/](docs/README.md#adrs) |
| RFC-0001, LLM como componente não confiável (PR #74; aceita por delegação e aprovada em 2026-11-25): fronteira de confiança e guardas de ação (ADR-0013) | [docs/rfc/0001-llm-como-componente-nao-confiavel.md](docs/rfc/0001-llm-como-componente-nao-confiavel.md) |
| Threat model v1 (issue #9): fronteiras de confiança, STRIDE, OWASP Top 10:2025 e OWASP Top 10 for LLM Applications, ameaças de LLM e riscos aceitos; trata as guardas da RFC-0001 como aceitas (ADR-0013) | [threat-model.md](docs/seguranca/threat-model.md) |
| Dúvidas e decisões (as de 2026-11-25 por delegação, aprovadas por quem responde pelo projeto em 2026-11-25; as da #80, decididas por quem responde pelo projeto em 2026-11-26; a D-65, correções de texto da #10, decidida por quem responde pelo projeto em 2026-11-26) | [duvidas-em-aberto.md](docs/dominio/duvidas-em-aberto.md) |
| DAS v1 (issue #10): matriz de rastreabilidade (RF, RNF, RN, RC, ADRs, RFC e issues), desfecho dos trade-offs (P-10), checklist e aprovação da Fase 0.5 | [das.md](docs/das.md) |

## O que vem a seguir

O plano completo, por fase, está no [ROADMAP.md](ROADMAP.md). As issues do projeto estão no [GitHub](https://github.com/suzanacavalcante/tutor-aws/issues), organizadas em milestones.

| Fase | Foco |
|---|---|
| 0.5 | Arquitetura e domínio (aprovada por quem responde pelo projeto em 2026-11-26, no [DAS](docs/das.md#7-aprovação-por-fase)): a RFC-0001 "LLM como componente não confiável" (#8) foi **aceita por delegação em 2026-11-25** (guardas A1 a A3 no ADR-0013, aprovadas por quem responde pelo projeto em 2026-11-25); o threat model v1 (#9) e o DAS v1 (#10) estão escritos; o ADR-0009 foi aceito em 2026-11-25, depois da revisão da #73 |
| 1 | `study-api` (regras puras com TDD, banco de questões, endpoints): **implementada; fechamento aguarda a aprovação de quem responde pelo projeto** |
| 2 | `mcp-server` |
| 3 | `agent-api` (LangGraph, memória, observabilidade) |
| 4 | eval (cenários E2E com BDD) |
| 5 | `frontend` |
| 6 e 6.5 | Docker Compose, segurança e infraestrutura como código para a AWS (não aplicada por padrão) |
| 7 e 8 | README final, revisão e evolução |

## Como o projeto é conduzido

- Cada entrega é uma issue com descrição detalhada, critérios de aceite e dependências, resolvida em um pull request próprio.
- Toda mudança passa por revisão antes do merge, e o merge é sempre feito pela responsável pelo projeto.
- A documentação é escrita em português e fica versionada junto ao código.

## Documentação

- [docs/](docs/README.md): índice de arquitetura, requisitos, domínio, ADRs, RFCs, DAS e débito técnico.
- [ROADMAP.md](ROADMAP.md): fases, entregas, Definition of Ready/Done e a relação com as disciplinas da pós-graduação.
