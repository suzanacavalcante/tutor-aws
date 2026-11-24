# Documentação do Tutor AWS

Casa da documentação de arquitetura do projeto. Todo artefato fica aqui, em português, versionado junto ao código e rastreável pelo [DAS](das.md).

## Índice

| Documento | Propósito |
|---|---|
| [requisitos.md](requisitos.md) | Requisitos funcionais e não funcionais, com cenários de qualidade |
| [hld.md](hld.md) | Visão de alto nível: C4 níveis 1 e 2, fluxo principal, dados, premissas e riscos; liga ao estilo, ao system design e à nuvem |
| [das.md](das.md) | Design Approval Sheet: rastreabilidade e aprovação por fase |
| [debito-tecnico.md](debito-tecnico.md) | Registro de débito técnico |
| [arquitetura/estilo-arquitetural.md](arquitetura/estilo-arquitetural.md) | Comparação Hexagonal, Onion, Clean e Vertical Slice, decisão e estrutura de pastas de cada serviço |
| [arquitetura/system-design.md](arquitetura/system-design.md) | Fluxos críticos, orçamento de latência, falhas, consistência, dados, capacidade, observabilidade e guardrails |
| [arquitetura/cloud-aws.md](arquitetura/cloud-aws.md) | Implantação na AWS: mapa de serviços (com alternativas), segurança, região, Bedrock, custo por ambiente (proposta; não aplicada) |
| [dominio/](dominio/README.md) | Linguagem ubíqua, storytelling, event storming, contextos |
| [lld/](lld/0000-template.md) | Um LLD por serviço (template em `0000-template.md`) |
| [adr/](adr/0000-template.md) | Decisões de arquitetura (template em `0000-template.md`; lista dos ADRs na seção [ADRs](#adrs)) |
| [rfc/](rfc/0000-template.md) | Propostas para discussão (template em `0000-template.md`; lista das RFCs na seção [RFCs](#rfcs)) |
| [seguranca/](seguranca/README.md) | Threat model e documentos de segurança; [threat-model.md](seguranca/threat-model.md) é o threat model v1 (OWASP Top 10, ameaças de LLM, riscos aceitos) |

## ADRs

Status em 2026-11-23: todos **aceitos por quem responde pelo projeto**, exceto o 0009, que fica **proposto** até a issue #73 revisá-lo, e o 0012, **proposto** (decisão D-20, texto ainda não lido).

| ADR | Decisão | Status |
|---|---|---|
| [0001](adr/0001-correcao-e-gabarito-fora-do-llm.md) | Correção, seleção, nota e gabarito fora do LLM | aceito |
| [0002](adr/0002-mcp-como-camada-de-tools.md) | MCP como camada de tools | aceito |
| [0003](adr/0003-redis-para-memoria-curta.md) | Redis para a memória curta | aceito |
| [0004](adr/0004-mem0-e-pgvector-para-memoria-longa.md) | Mem0 e pgvector para a memória longa | aceito |
| [0005](adr/0005-servicos-separados-com-contextos-delimitados.md) | Serviços separados, um por contexto, contra monólito modular | aceito |
| [0006](adr/0006-langgraph-com-grafo-de-3-nos.md) | LangGraph com grafo de três nós | aceito |
| [0007](adr/0007-observabilidade-com-langfuse.md) | Observabilidade com Langfuse v2 self-hosted, só para uso local, com gatilho de migração para a v4 (decidido: D-32) | aceito |
| [0008](adr/0008-estilo-interno-clean-hexagonal.md) | Estilo interno Clean/Hexagonal em todos os serviços | aceito |
| [0009](adr/0009-nota-do-simulado-como-estimativa-linear.md) | Nota do simulado como estimativa linear (revisão pela #73) | proposto |
| [0010](adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md) | Banco de questões curado e original, com `source_ref` | aceito |
| [0011](adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) | AWS, Terraform, infraestrutura não aplicada por padrão e Docker Compose | aceito |
| [0012](adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md) | O `GET /progress` da agent-api usa a tool `get_progress` pelo cliente MCP, sem HTTP direto à study-api | proposto |

## RFCs

| RFC | Tema | Status |
|---|---|---|
| [0001](rfc/0001-llm-como-componente-nao-confiavel.md) | LLM como componente não confiável: fronteira de confiança e guardas de ação (para aceite individual) | em discussão |

## Convenções

- **Novo ADR/RFC:** copie `adr/0000-template.md` (ou `rfc/0000-template.md`) para `adr/NNNN-titulo-em-kebab-case.md`, com o próximo número livre. Preencha as seções, apague os comentários `<!-- -->` e abra o PR.
- **Numeração:** quatro dígitos sequenciais, sem reaproveitar números (ADR-0001, ADR-0002...; RFC-0001...). Dentro dos textos, cite como `ADR-0001`. ADR aceito não é editado: é substituído por outro, e o status do antigo vira "substituído por ADR-NNNN".
- **Diagramas:** sempre em Mermaid (renderiza no GitHub), em bloco de código, nunca imagem binária. C4 desenhado com `flowchart` (o C4 nativo do Mermaid é experimental e opcional).
- **Atualizar o DAS:** a cada ADR, componente ou teste novo, adicione/atualize a linha em [das.md](das.md) (requisito → ADR → componente → teste) e o status da fase. A aprovação da fase só é registrada pelo responsável.
- **Débito técnico:** todo atalho assumido entra em [debito-tecnico.md](debito-tecnico.md) com impacto, prioridade e plano.

Exemplo mínimo de diagrama válido:

```mermaid
flowchart LR
    Usuario[Usuário] --> Frontend[Frontend]
    Frontend --> AgentAPI[agent-api]
```

## Templates

- [ADR](adr/0000-template.md)
- [RFC](rfc/0000-template.md)
- [LLD](lld/0000-template.md)
- [DAS](das.md)
