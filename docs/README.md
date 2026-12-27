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
| [lld/](lld/0000-template.md) | Um LLD por serviço (template em `0000-template.md`); existe o [LLD da study-api](lld/study-api.md) (LLD concluído; fechamento da fase aguarda aprovação) |
| [lld/frontend.md](lld/frontend.md) | LLD do frontend (em andamento: scaffold e rotas de proxy, #39) |
| [execucao-compose.md](execucao-compose.md) | Subir toda a stack com `docker compose up --build` (portas, Ollama, credenciais, problemas comuns) |
| [execucao-windows.md](execucao-windows.md) | Passo a passo para subir a stack e rodar o eval no Windows |
| [banco-de-questoes.md](banco-de-questoes.md) | Guia para adicionar e corrigir questões em `study-api/seed/questions.json` |
| [../study-api/README.md](../study-api/README.md) | Como instalar, configurar, rodar e testar a study-api (único serviço implementado) |
| [adr/](adr/0000-template.md) | Decisões de arquitetura (template em `0000-template.md`; lista dos ADRs na seção [ADRs](#adrs)) |
| [rfc/](rfc/0000-template.md) | Propostas para discussão (template em `0000-template.md`; lista das RFCs na seção [RFCs](#rfcs)) |
| [seguranca/](seguranca/README.md) | Threat model e documentos de segurança; [threat-model.md](seguranca/threat-model.md) é o threat model v1 (OWASP Top 10, ameaças de LLM, riscos aceitos) |

## ADRs

Status: 0001 a 0008, 0010 e 0011 **aceitos por quem responde pelo projeto** (2026-11-23); 0012, 0013 e 0014 **aceitos por delegação em 2026-11-25 e aprovados por quem responde pelo projeto em 2026-11-25**; o 0009, revisado pela issue #73, **aceito por quem responde pelo projeto** em 2026-11-25; o 0015, da issue #80, **aceito por quem responde pelo projeto** em 2026-11-26; o 0016, da issue #25, **aceito (2026-12-02), pendente de conferência por quem responde pelo projeto na aprovação do fechamento da Fase 1** (consolida decisões de implementação já revisadas nos PRs #97, #98 e #99).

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
| [0009](adr/0009-nota-do-simulado-como-estimativa-linear.md) | Nota do simulado como estimativa linear, só sobre as 50 questões pontuadas do simulado completo (revisado pela #73) | aceito (2026-11-25) |
| [0010](adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md) | Banco de questões curado e original, com `source_ref` | aceito |
| [0011](adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) | AWS, Terraform, infraestrutura não aplicada por padrão e Docker Compose | aceito |
| [0012](adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md) | O `GET /progress` da agent-api usa a tool `get_progress` pelo cliente MCP, sem HTTP direto à study-api | aceito por delegação em 2026-11-25 (aprovado por quem responde pelo projeto em 2026-11-25) |
| [0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) | Guardas de ação A1 a A3 adotadas, S2 só em modo de registro, envio do simulado montado pelo código (D-27, D-40) | aceito por delegação em 2026-11-25 (aprovado por quem responde pelo projeto em 2026-11-25) |
| [0014](adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md) | Rascunho do simulado no Redis e envio automático pela agent-api (D-48, D-49) | aceito por delegação em 2026-11-25 (aprovado por quem responde pelo projeto em 2026-11-25) |
| [0015](adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) | Rascunhos de questões gerados por LLM, com revisão humana obrigatória por PR; complementa o 0010 (#80) | aceito (2026-11-26) |
| [0016](adr/0016-consistencia-e-concorrencia-na-study-api.md) | Consistência e concorrência na study-api: `serve_many` ordenado com `ON CONFLICT` e retry, constraints no banco (INV-54) e snapshot `REPEATABLE READ READ ONLY` em `/progress` (#25) | aceito (2026-12-02), pendente de conferência por quem responde pelo projeto na aprovação do fechamento da Fase 1 |
| [0021](adr/0021-compose-com-duas-redes-ollama-por-perfil-e-langfuse-fixado.md) | Compose com três redes (duas internas), portas só em 127.0.0.1, Ollama por perfil e Langfuse 2.95.11 com chaves no primeiro boot (D-21, D-32, D-42; #44) | proposto (2026-12-26), pendente de aprovação |
| [0020](adr/0020-init-do-postgres-por-script-shell-idempotente.md) | Init do Postgres por script shell idempotente, um banco e um usuário por contexto (D-21, AM-19, D-32; #43) | proposto (2026-12-25), pendente de aprovação |
| [0019](adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md) | Camadas do frontend por lint, cabeçalhos de segurança com CSP por nonce e limite de tentativas no proxy (D-24; #42) | proposto (2026-12-25), aguardando aprovação |
| [0018](adr/0018-cronograma-calculado-pela-study-api-dentro-do-progresso.md) | Cronograma de estudo calculado pela study-api e entregue dentro do payload de progresso (RF-37; #133) | proposto (2026-12-21), pendente de aprovação |
| [0017](adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md) | Exposição da 11ª tool `report_question` na guarda A1 (revê a A1 do ADR-0013; D-61, RF-35, INV-75; #86) | proposto (2026-12-05), pendente de aprovação |

### Defasagens conhecidas de documentos aceitos

ADRs aceitos não se editam (ver Convenções). Os trechos abaixo ficaram defasados por decisões posteriores; vale o documento da última coluna.

| Documento e trecho | O que diz | O que vale |
|---|---|---|
| [ADR-0001](adr/0001-correcao-e-gabarito-fora-do-llm.md), linhas 6, 23 e 61 | As guardas A1 a A3 e o filtro S2 continuam proposta | [ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md): A1 a A3 aceitas, S2 só em modo de registro |
| [ADR-0002](adr/0002-mcp-como-camada-de-tools.md), linhas 10 e 14 | "Nove tools" | São 11 tools (RF-14: `update_user` pela D-02 e `report_question` pela D-61 / [ADR-0017](adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md)) |
| [ADR-0002](adr/0002-mcp-como-camada-de-tools.md), linhas 14 e 48 | Só o `mcp-server` repete chamadas | A `agent-api` repete uma vez as leituras em falha de transporte até o `mcp-server` (P-03; [LLD da agent-api](lld/agent-api.md), seção 6.3) |
| [ADR-0003](adr/0003-redis-para-memoria-curta.md), linhas 6, 10, 14, 16 e 53 | O conteúdo do Redis é perdível sem dano; a guarda de escrita continua proposta; linha 10: guarda de escrita proposta (D-26, D-27); linha 16: "a Q-03 não foi editada em requisitos.md"; linha 53: retenção e exclusão em aberto (Q-07, Q-11) | O rascunho do simulado é exceção ([ADR-0014](adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)); guardas no [ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md); Q-03 registrada em requisitos.md em 2026-11-25; Q-07 e Q-11 respondidas pelo RNF-30 (D-43) |
| [ADR-0004](adr/0004-mem0-e-pgvector-para-memoria-longa.md), linha 51 | Dados pessoais sem política de retenção ou exclusão; adaptador Bedrock em aberto | RNF-30 (D-43); D-34 decidida, com ADR na implementação do adaptador |
| [ADR-0004](adr/0004-mem0-e-pgvector-para-memoria-longa.md), linha 49 | Recall em pt-BR com embedder voltado ao inglês: T-07 e Q-05 "não resolvida" | Q-05 decidida por delegação em 2026-11-25 (aceitar e medir na #30; troca só se falhar), registrada no [débito técnico](debito-tecnico.md); T-07 confirmado fora de ADR ([DAS, seção 2](das.md#2-trade-offs-t-01-a-t-08-p-10)) |
| [ADR-0005](adr/0005-servicos-separados-com-contextos-delimitados.md), linha 48 | A RL-04 está em aberto | RL-04 retirada ([ADR-0012](adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md)) |
| [ADR-0006](adr/0006-langgraph-com-grafo-de-3-nos.md), linhas 6 e 16 | O nó de guarda continua proposta | Nó de guarda adotado para `submit_answer` (ADR-0013) |
| [ADR-0008](adr/0008-estilo-interno-clean-hexagonal.md), linhas 9, 15, 51, 68 e 69 | Guardas de ação propostas (D-27); camadas do frontend como proposta (D-38) e verificação por serviço em aberto (D-24); onde ficam LangGraph, FastMCP e Next.js em aberto (D-38); Pydantic no domínio não decidido (D-23) | [ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md) (guardas); D-38 confirmada por quem responde pelo projeto em 2026-11-25 ([estilo arquitetural, seção 4.2](arquitetura/estilo-arquitetural.md#42-demais-serviços)); D-24 e D-23 decididas por delegação e aprovadas em 2026-11-25 (`domain` só com a biblioteca padrão) |
| [ADR-0010](adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md), linha 48 | A meta de 130 é "requisito a registrar na issue #73", o RF-03 "ainda diz cerca de 60" e a Q-04 fica superada pelo "simulado sempre completo de 65" | RF-03 (lote 1 com pelo menos 65 questões; meta de 130 no lote 2, #76; pelo menos 16, 19, 22 e 8 por domínio no lote 1 e 32, 38, 44 e 16 na meta, D-58; recusa explicada, RF-31); Q-04 (completo só com pelo menos 65 questões, abaixo disso 409; o simulado de domínio existe, D-51); RN-10 |
| [ADR-0010](adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md), linha 54 | A lista fechada de tópicos segue na D-12 | Decidida na D-12 (2026-11-23) |
| [ADR-0010](adr/0010-banco-de-questoes-curado-e-original-com-source-ref.md), linhas 14, 52 e 59 | O uso de um LLM para rascunhar questões "não é decidido aqui"; o envelhecimento das fontes não tem rotina de revisão; a política de correção de questão publicada e a rotina de revisão dos `source_ref` não estão definidas | [ADR-0015](adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md) (aceito), RN-11 e RN-12 (#80); D-37 (correção: questão inativa e `id` novo, INV-64; fontes revistas a cada lote); RF-36 (fora dos lotes, antes de cada demonstração: D-63) |
| [ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md), linha 17 | A1 cobre apenas as 10 tools anteriores ao reporte | [ADR-0017](adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md): `report_question` (11ª tool, D-61) fica sempre exposta com `user_id` |
| [ADR-0014](adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md), seção Decisão | "Continuam 10 tools" | Com a D-61 / #86 passam a ser **11 tools** (`report_question`, [ADR-0017](adr/0017-exposicao-da-tool-report-question-na-guarda-a1.md)) |
| [RFC-0001](rfc/0001-llm-como-componente-nao-confiavel.md), linhas 24, 56, 102, 107 e 133 e seção "Perguntas em aberto" (linhas 157 a 160) | D-25 a D-27, D-34, D-40 e D-41 em aberto; guardas "se aceitas" | D-26, D-27 e D-40 decididas ([ADR-0013](adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)); D-25, D-34 e D-41 decididas por delegação e aprovadas em 2026-11-25; guardas A1 a A3 aceitas |
| [RFC-0001](rfc/0001-llm-como-componente-nao-confiavel.md), linha 119 | D-13 em aberto | D-13 decidida (2026-11-23) |
| [RFC-0001](rfc/0001-llm-como-componente-nao-confiavel.md), linhas 52 e 161 | Requisito do marcador de questão não pontuada "ainda não escrito"; nome, formato e glossário do marcador com a #73 | RN-10 e INV-67 a INV-70 (#73); glossário, "Questão não pontuada" (`unscored_question_ids`, proposta); FN-01 |
| [RFC-0001](rfc/0001-llm-como-componente-nao-confiavel.md), seção "Decisão final" | "Em discussão. Não aceita." | O status da RFC (aceita por delegação e aprovada por quem responde pelo projeto em 2026-11-25) e o ADR-0013 |

Sobre a data da prova, o ADR-0004 não está defasado: o Mem0 pode guardar a data como fato e o Estudo prevalece (FN-10).

## RFCs

| RFC | Tema | Status |
|---|---|---|
| [0001](rfc/0001-llm-como-componente-nao-confiavel.md) | LLM como componente não confiável: fronteira de confiança e guardas de ação | aceita por delegação em 2026-11-25 (aprovada por quem responde pelo projeto em 2026-11-25); registro no ADR-0013 |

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
