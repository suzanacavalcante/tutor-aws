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
| [adr/](adr/0000-template.md) | Decisões de arquitetura (template em `0000-template.md`) |
| [rfc/](rfc/0000-template.md) | Propostas para discussão (template em `0000-template.md`) |
| [seguranca/](seguranca/README.md) | Threat model e documentos de segurança |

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
