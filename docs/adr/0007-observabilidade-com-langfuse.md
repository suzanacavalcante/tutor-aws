# ADR-0007: Observabilidade das conversas com Langfuse v2 self-hosted, só para uso local

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** decidido pelo responsável em 2026-11-23: **alternativa A (Langfuse v2 self-hosted)**, porque tudo roda local e há limitação de hardware; proposta da issue #7; o RC-01 já fixava "Langfuse v2 self-hosted (SDK `langfuse<3`)"

## Contexto

A issue #7 pede o "ADR-0007 Langfuse v2 self-hosted". Ao escrevê-lo, a versão se mostrou o ponto crítico: o responsável perguntou, em 2026-11-22, se a v3 seria melhor, porque a v2 está sem correções de segurança (D-32), e o Langfuse guarda **texto das conversas** (dado pessoal, T-04, Q-07, Q-11). Os requisitos: o Langfuse é **opcional** e só liga com chaves (RNF-08); toda conversa gera um trace com `session_id = thread_id` e `user_id = user_id`, com tool calls e latência, **quando as chaves estão configuradas** (RNF-18, Must); o compose sobe tudo com um comando (RNF-20); sem segredo no código (RNF-03). O desenvolvimento roda na máquina do responsável com **16 GB de RAM** e GPU de 12 GB usada pelo LLM local (direção atual: D-25, DS-01), e o Docker Compose roda tudo junto. Escala: 1 a 3 alunos.

**Fatos conferidos na documentação do Langfuse (consulta de 2026-11-22, salvo indicação):**

- A **v2 está em fim de vida, sem correções de segurança** ("received security updates until end of Q1 2025", [autohospedagem v2](https://langfuse.com/self-hosting/v2); [versionamento](https://langfuse.com/self-hosting/upgrade/versioning)). A v2 precisava só do PostgreSQL.
- A **v3 está "deprecated"**, com correções de segurança **até 31 de janeiro de 2027**; a **v4 é a linha atual (GA)** e a página não dá data de fim (versionamento).
- **v3 e v4 exigem** os contêineres web e worker, **PostgreSQL, ClickHouse, Redis (ou Valkey) e armazenamento S3/blob** ([guia v2 para v3](https://langfuse.com/self-hosting/upgrade/upgrade-guides/upgrade-v2-to-v3); [guia v3 para v4](https://langfuse.com/self-hosting/upgrade/upgrade-guides/upgrade-v3-to-v4): ClickHouse 25.12 ou superior, PostgreSQL 15 ou superior, Redis 7.0 ou superior).
- A [checklist de produção](https://langfuse.com/resources/engineering/self-hosted-langfuse-production-checklist) lista **mínimos**: web 2 CPU e 4 GiB, worker 2 e 4 GiB, PostgreSQL 2 e 4 GiB, Redis 1 e 1,5 GiB, ClickHouse 2 e 8 GiB (soma de memória: 21,5 GiB, conta feita por este ADR). O [guia do Docker Compose](https://langfuse.com/self-hosting/deployment/docker-compose) a apresenta como o jeito mais simples de "experimentar", sem alta disponibilidade, escala nem backup, e pede uma VM de pelo menos 4 núcleos e 16 GiB; o Compose oficial inclui MinIO para o armazenamento.
- **SDK Python:** o SDK v2 (`langfuse<3`) funciona com o servidor v3 (os SDKs acima de 2.0.0 não são afetados), mas é **rejeitado na ingestão** pelo servidor v4 com o modo de escrita padrão; o SDK v4 exige servidor 3.63.0 ou superior; o SDK v5 exige 4.59.0 ou superior (versionamento e guia v3 para v4).
- **Langfuse Cloud** ([preços](https://langfuse.com/pricing) e [segurança](https://langfuse.com/security)): plano Hobby gratuito com 50 mil unidades por mês, 30 dias de dados e 2 usuários; plano Core a US$ 29 por mês (100 mil unidades, 90 dias); regiões US, UE (Irlanda) e Japão; GDPR, DPA disponível (**não se sabe se vale para o Hobby**), mascaramento de dados, SOC 2 Tipo II e ISO 27001; o **Hobby não tem gestão de retenção** (conferido pelo tech lead em 2026-11-23). **Não há região no Brasil.**
- **Para a alternativa A (consulta de 2026-11-23):** a imagem `langfuse/langfuse` ainda está **publicada no Docker Hub** com tags 2.x; a mais alta vista é `2.95.11` (atualizada em 2025-11-07, segundo a API do Docker Hub); uma tag chamada `2` **não** apareceu na parte lida (a listagem tem 247 tags e foi lida só em parte), então a versão deve ser **fixada** (`2.95.11`). O guia do Docker Compose da v2 diz que o compose de exemplo **não é adequado para produção** ("the database is not persistent and environment variables are not kept secret"). O `CallbackHandler` do LangChain no SDK v2 é importado de `langfuse.callback` e recebe `user_id`, `session_id` e `tags` no construtor (páginas de integração do Langfuse encontradas por busca; no SDK v3 o caminho passa a ser `langfuse.langchain` e o construtor deixa de aceitá-los).

**Não verificado:** a compatibilidade explícita entre o **servidor v2** e o **SDK v2** em página oficial (a documentação consultada não a afirma; o guia v2 para v3 só diz que os SDKs acima de 2.0.0 não são afetados pelo servidor v3); se a imagem `2.95.11` continua sendo servida a longo prazo; o que conta como "unidade" na Cloud; o caminho do `CallbackHandler` nos SDKs v4 e v5; o consumo real de memória do Compose da v4 na máquina do responsável (nenhuma medição foi feita); LGPD (não analisada).

## Decisão

**Decidido pelo responsável em 2026-11-23: adotamos a alternativa A, Langfuse v2 self-hosted**, com o SDK do Python preso em `langfuse<3` e a imagem do servidor fixada em uma tag 2.x (a mais alta vista: `2.95.11`). Motivo dele: tudo roda local e há limitação de hardware; a v3 e a v4 exigem ClickHouse, Redis e S3, com mínimos de produção que somam 21,5 GiB (sem medição), numa máquina de 16 GB que também roda o LLM local. O Langfuse **continua opcional** (RNF-08): sem chaves, não há handler e o chat segue.

**O risco só é aceitável sob estas condições** (todas fazem parte da decisão):

1. **Uso só local ou de demonstração**, sem conversas reais de terceiros: o texto dos alunos que o Langfuse guarda é dado pessoal (T-04, Q-07, Q-11) e a v2 não recebe correções de segurança.
2. **O serviço não fica exposto:** sem porta publicada além da máquina local e sem acesso pela internet.
3. **O SDK do Python fica em `langfuse<3`** (RC-01); o servidor v4 rejeita o SDK v2, então a v2 do servidor e a do SDK andam juntas.
4. **Gatilho de revisão (obrigatório):** **antes de qualquer exposição, de uso por alunos reais ou de aplicação na AWS** (ADR-0011), migrar para a **v4** (alternativa C ou C′) e **superar este ADR** por outro. Até lá, registrar o débito em [debito-tecnico.md](../debito-tecnico.md) (hoje vazio; a registrar na issue #10 ou na #49).

A recomendação anterior deste ADR, **E (sem plataforma de traces como padrão)**, **não foi escolhida**; ela permanece como alternativa (abaixo) e como o estado do chat quando não há chaves.

## Alternativas consideradas

### Alternativa A: v2 self-hosted (adotada)

- **Prós:** leve (web mais PostgreSQL, que o projeto já tem); funciona com o SDK `langfuse<3` previsto; nenhuma mudança nos requisitos (RC-01, RNF-18, RNF-20) nem nas issues #31, #38, #43, #44 e #45; cabe na máquina de 16 GB com o LLM local.
- **Contras:** **sem correções de segurança** desde o fim do 1º trimestre de 2025, guardando texto de conversas; o SDK v2 é "deprecated" e o servidor v4 o rejeita, então a saída futura é uma migração; o compose de exemplo da v2 não serve para produção; exige as condições acima. **Custo:** zero de infraestrutura nova; **risco:** alto e crescente com o tempo e com a exposição; **débito técnico**.

### Alternativa B: v3 self-hosted

- **Prós:** recebe correções de segurança até 31/01/2027; mantém o SDK `langfuse<3`.
- **Contras:** exige ClickHouse, Redis e S3 (MinIO no Compose); mínimos de 21,5 GiB somados; **só cerca de dois meses de suporte restante** a partir de 2026-11-22 e depois a migração para a v4 (com mais requisitos). **Custo:** infraestrutura e memória altas; **risco:** suporte acabando.

### Alternativa C: v4 self-hosted (linha atual)

- **Prós:** suportada (GA, sem data de fim publicada); mesmo conjunto de componentes da v3, sem serviço novo; mantém os dados na máquina (T-04).
- **Contras:** mesmo peso da v3 (web, worker, PostgreSQL, ClickHouse 25.12 ou superior, Redis 7 ou superior, S3); o guia pede VM de 4 núcleos e 16 GiB; **exige o SDK v4 ou v5** (o `langfuse<3` do RC-01 é rejeitado); a versão do SDK, o `CallbackHandler` e a publicação de scores (issue #38) precisam ser reconferidos (não verificado); o Compose oficial é para experimentar, sem backup. **Custo:** o mais alto em operação; **risco:** estourar a memória da máquina com o LLM local (sem medição), mais complexidade de subida (RNF-20). **É o destino do gatilho de revisão.**

### Alternativa C′: v4 self-hosted em profile opcional do Compose (sob demanda)

- **Prós:** mantém os dados na máquina (T-04, sem transferência internacional); só sobe quando o responsável liga o profile (recurso `profiles` do Docker Compose; documentação oficial conferida pelo tech lead em 2026-11-23), então o custo de memória é temporário; valida o RNF-18 sem tocar no padrão.
- **Contras:** mesmo conjunto e mesmo peso da C enquanto ligado (sem medição); exige SDK v4 ou v5; o RNF-20 ("um comando") passa a ter um profile à parte; o Compose oficial não tem backup. **Custo:** memória só quando ligado; **risco:** subida mais complexa e estouro de memória com o LLM local ligado. **Também é destino possível do gatilho.**

### Alternativa D: Langfuse Cloud (só com dados de demonstração)

- **Prós:** sem infraestrutura nem patches a cargo do projeto; Hobby gratuito (50 mil unidades por mês, 30 dias de dados) cobre a escala-alvo, se o consumo por turno for pequeno (não verificado); simplifica o compose, a AWS (sem Fargate nem banco do Langfuse) e o RNF-20.
- **Contras:** **o texto das conversas e o `user_id` saem da máquina** (e da conta AWS), em US, UE ou Japão, sem região no Brasil: exige tratar a LGPD, a base legal ou o consentimento dos alunos e a transferência internacional (D-31); o **Hobby não tem gestão de retenção** (30 dias de acesso) e **não se sabe se o DPA vale no Hobby**; há mascaramento, mas sem política definida (Q-07, Q-11); dependência de um serviço externo e de rede; limites do plano gratuito (2 usuários, 30 dias); o preço e as condições podem mudar; o SDK v2 provavelmente não serve (não verificado). **Custo:** US$ 0 no Hobby, US$ 29 por mês no Core; **risco:** privacidade e dependência.

### Alternativa E: sem plataforma de traces (logs estruturados), a recomendação anterior, não escolhida

- **Prós:** nenhum componente nem dado fora da máquina; já permitido, porque o RNF-08 diz que o Langfuse é opcional; os logs com `correlation id` respondem a "por que demorou ou errou?" (system design, seção 10).
- **Contras:** sem tela de traces nem latência por nó; **o RNF-18 (Must) só se cumpre "com as chaves configuradas"**, então ele fica sem validação; a issue #31 e o eval com scores (#38) perdem o destino. **Custo:** zero; **risco:** menos diagnóstico de conversas. Continua sendo o comportamento do chat quando as chaves não estão configuradas.

## Consequências

### Positivas

- Observabilidade local por trace e sessão (RNF-18), sem mudar requisitos nem as issues já escritas.
- Cabe na máquina do responsável junto com o LLM local; o compose segue com o serviço `langfuse` único e o banco separado (#43, #44).
- Dados de conversa ficam na máquina (sem transferência para fora, T-04).

### Negativas

- **v2 em fim de vida, sem correções de segurança**, guardando texto de conversas; qualquer vulnerabilidade nova ficará sem correção.
- **Uso restrito:** só local ou demonstração, sem conversas reais de terceiros e sem exposição; **não serve** para alunos reais nem para a AWS sem antes migrar (gatilho).
- **Dependência presa:** SDK `langfuse<3` e imagem 2.x fixada; o SDK v2 é "deprecated" e o servidor v4 o rejeita; a migração futura mexe em #31 e #38 (import do `CallbackHandler`, publicação de scores) e em #43 a #45 (ClickHouse, Redis, S3).
- **Compatibilidade do servidor v2 com o SDK v2 e o `CallbackHandler`** não confirmada em página oficial, e a imagem pode deixar de ser servida: validar na #31.
- **Débito técnico a registrar** ([debito-tecnico.md](../debito-tecnico.md) está vazio) por quem fizer a #10 ou a #49.
- **O mapa da AWS** ([cloud-aws.md](../arquitetura/cloud-aws.md)) ainda tem `langfuse` v2 em Fargate; antes de aplicar, ele muda (v4: mais serviços, custo não estimado).

### Riscos

- **Esquecer o gatilho:** o uso real ou a exposição acontecerem com a v2. Mitigação: o gatilho está neste ADR, na D-32 e no HR-06 do HLD; a #10 e a #49 devem registrá-lo.
- **Dados reais sem querer:** um aluno real usar a demonstração. Mitigação: aviso no README (a cargo da #48) e a condição 1.
- **Imagem 2.x deixar de ser servida** ou ter incompatibilidade com o SDK v2: fixar a tag e guardar a imagem localmente; se falhar, o chat segue sem traces (RNF-08).

## Impacto nas issues que citam Langfuse v2 (não editadas)

| Issue | Onde cita | Com A (decidida) | Se migrar para C ou C′ (gatilho) | Se D ou E |
|---|---|---|---|---|
| #31 (F3-03) | SDK `langfuse<3`, `CallbackHandler`, "validado com a stack no ar" | Não muda | SDK v4 ou v5; novo import do `CallbackHandler` | SDK atual; em D, host da Cloud; em E, sem chaves e sem validação do RNF-18 |
| #43 (F6-01) | "banco separado do Langfuse" no init do Postgres | Não muda | O banco continua no init (que não é profile); ClickHouse e S3 ficam fora do init | Some o banco do Langfuse |
| #44 (F6-02) | serviço `langfuse` (v2) no compose | Não muda; fixar a tag 2.x | Serviços do Langfuse (web, worker, ClickHouse, Redis, MinIO) sempre ligados (C) ou em profile (C′) | Serviço removido do padrão |
| #45 (F6-03) | `.env.example` com chaves e geração das chaves | Não muda | Variáveis de ClickHouse, Redis e S3 | Em D, host e chaves da Cloud; em E, chaves vazias (opcionais) |
| #38 (F4-03) | publicar scores no Langfuse | Não muda | SDK v4 ou v5 | Mesmo SDK novo; em D, scores na Cloud; em E, sem publicação (sem chaves) |
| #35 (F3-07) | testes de degradação, "Langfuse real" sem teste | Não muda | Idem | Idem |
| #46 (F6-04) | só cita `pip-audit`; o impacto (o alvo da auditoria muda com o SDK) é **inferido**; com A, o `pip-audit` do `langfuse<3` pode apontar achados a justificar | Inferido | Inferido | Inferido |
| #64 | [cloud-aws.md](../arquitetura/cloud-aws.md) (Langfuse v2 em Fargate, banco no RDS) | Coerente só até o gatilho (nota acrescentada no documento) | Fargate com mais serviços e ClickHouse | Contêiner e banco saem do mapa |
| Documentos | [system-design.md](../arquitetura/system-design.md) (seção 7), [hld.md](../hld.md) (HR-06), ROADMAP.md (linhas 84 e 105), [requisitos.md](../requisitos.md) (RC-01, RNF-18, RNF-20) | Não mudam (HR-06 passa a citar a decisão) | Mudam, com os serviços adicionais | Mudam |

## Links

- **Requisitos:** [RNF-08, RNF-18, RNF-20, RNF-03, RC-01, T-04, Q-07, Q-11](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `agent-api` (`observability.py`); `docker-compose.yml`; [system-design.md, seção 10](../arquitetura/system-design.md#10-observabilidade); [cloud-aws.md](../arquitetura/cloud-aws.md); [hld.md](../hld.md) (HR-06)
- **ADRs relacionados:** [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md), [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md), [ADR-0011](0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) (a aplicação na AWS dispara o gatilho); dúvida [D-32](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) (decidida pelo responsável em 2026-11-23)
