# ADR-0007: Observabilidade das conversas com Langfuse (opcional) e a questão da versão v2

- **Status:** proposto
- **Data:** 2026-11-22
- **Decisores:** o responsável (decisão pedida: a recomendação abaixo **não** a toma por ele); proposta da issue #7; o RC-01 fixa "Langfuse v2 self-hosted (SDK `langfuse<3`)", por isso a troca exige este ADR

## Contexto

A issue #7 pede o "ADR-0007 Langfuse v2 self-hosted". Ao escrevê-lo, a versão se mostrou o ponto crítico: o responsável perguntou, em 2026-11-22, se a v3 seria melhor, porque a v2 está sem correções de segurança (D-32), e o Langfuse guarda **texto das conversas** (dado pessoal, T-04, Q-07, Q-11). Os requisitos: o Langfuse é **opcional** e só liga com chaves (RNF-08); toda conversa gera um trace com `session_id = thread_id` e `user_id = user_id`, com tool calls e latência, **quando as chaves estão configuradas** (RNF-18, Must); o compose sobe tudo com um comando (RNF-20); sem segredo no código (RNF-03). O desenvolvimento roda na máquina do responsável com **16 GB de RAM** e GPU de 12 GB usada pelo LLM local (direção atual: D-25, DS-01), e o Docker Compose roda tudo junto. Escala: 1 a 3 alunos.

**Fatos conferidos na documentação do Langfuse (consulta de 2026-11-22):**

- A **v2 está em fim de vida, sem correções de segurança** ("received security updates until end of Q1 2025", [autohospedagem v2](https://langfuse.com/self-hosting/v2); [versionamento](https://langfuse.com/self-hosting/upgrade/versioning)). A v2 precisava só do PostgreSQL.
- A **v3 está "deprecated"**, com correções de segurança **até 31 de janeiro de 2027**; a **v4 é a linha atual (GA)** e a página não dá data de fim (versionamento).
- **v3 e v4 exigem** os contêineres web e worker, **PostgreSQL, ClickHouse, Redis (ou Valkey) e armazenamento S3/blob** ([guia v2 para v3](https://langfuse.com/self-hosting/upgrade/upgrade-guides/upgrade-v2-to-v3); [guia v3 para v4](https://langfuse.com/self-hosting/upgrade/upgrade-guides/upgrade-v3-to-v4): ClickHouse 25.12 ou superior, PostgreSQL 15 ou superior, Redis 7.0 ou superior).
- A [checklist de produção](https://langfuse.com/resources/engineering/self-hosted-langfuse-production-checklist) lista **mínimos**: web 2 CPU e 4 GiB, worker 2 e 4 GiB, PostgreSQL 2 e 4 GiB, Redis 1 e 1,5 GiB, ClickHouse 2 e 8 GiB (soma de memória: 21,5 GiB, conta feita por este ADR). O [guia do Docker Compose](https://langfuse.com/self-hosting/deployment/docker-compose) a apresenta como o jeito mais simples de "experimentar", sem alta disponibilidade, escala nem backup, e pede uma VM de pelo menos 4 núcleos e 16 GiB; o Compose oficial inclui MinIO para o armazenamento.
- **SDK Python:** o SDK v2 (`langfuse<3`) funciona com o servidor v3 (os SDKs acima de 2.0.0 não são afetados), mas é **rejeitado na ingestão** pelo servidor v4 com o modo de escrita padrão; o SDK v4 exige servidor 3.63.0 ou superior; o SDK v5 exige 4.59.0 ou superior (versionamento e guia v3 para v4).
- **Langfuse Cloud** ([preços](https://langfuse.com/pricing) e [segurança](https://langfuse.com/security)): plano Hobby gratuito com 50 mil unidades por mês, 30 dias de dados e 2 usuários; plano Core a US$ 29 por mês (100 mil unidades, 90 dias); regiões US, UE (Irlanda) e Japão; GDPR, DPA disponível (**não se sabe se vale para o Hobby**), mascaramento de dados, SOC 2 Tipo II e ISO 27001; o **Hobby não tem gestão de retenção** (conferido pelo tech lead em 2026-11-23). **Não há região no Brasil.**

**Não verificado:** o que conta como "unidade" e quantas um turno do chat consome; a versão que a Cloud roda e se aceita o SDK v2; o caminho de importação do `CallbackHandler` do LangChain nos SDKs v4 e v5; o consumo real de memória do Compose na máquina do responsável (nenhuma medição foi feita).

## Decisão

**Recomendação (a decidir pelo responsável): o padrão é não ter plataforma de traces (alternativa E), com o handler do Langfuse opcional (RNF-08). Quando for preciso ver traces, liga-se o Langfuse por configuração, sem mudar o código: a Cloud (D) só com dados de demonstração (sem alunos reais) ou a v4 em um profile opcional do Compose (C′) se os traces tiverem de conter conversas reais.** O compose de desenvolvimento **não** sobe Langfuse por padrão; os logs estruturados com `correlation id` seguem como a base da observabilidade ([system design, seção 10](../arquitetura/system-design.md#10-observabilidade)). A v2 (A) **não é recomendada para conversas reais** (sem correções de segurança) e a v3 (B) tem suporte só até 31/01/2027.

Motivos: (1) **dados pessoais:** com D, o texto das conversas e o `user_id` saem da máquina juntos (RNF-18), para US, UE ou Japão, sem região no Brasil; o plano Hobby **não oferece gestão de retenção** (só 30 dias de acesso; página de preços, consulta de 2026-11-23, conferida pelo tech lead) e **não se sabe se o DPA cobre o Hobby** (a página de segurança não o diz). Isso envolve a **LGPD, a base legal ou o consentimento dos 1 a 3 alunos e a transferência internacional** (mesma questão da D-31 para o Bedrock), que o projeto não resolveu (Q-07, Q-11); a região da UE é a menos ruim, sem resolver a LGPD. Por isso D só vale com dados de demonstração ou com consentimento, e esta é a razão para não recomendá-la como padrão; (2) **peso local da v3 e da v4:** os mínimos de produção somam 21,5 GiB e o guia do Compose pede VM de 16 GiB, o que **pode pesar** numa máquina de 16 GB que também roda o LLM local; **sem medição**, e por isso o C′ (sob demanda, ligado só para validar o RNF-18) é a opção local, não um serviço permanente; (3) E cumpre o RNF-08 sem custo, e o RNF-18 só vale "com as chaves configuradas" (fica sem validação enquanto estiver desligado). **Não é consultoria jurídica.** Em qualquer opção exceto A e B, o RC-01 (`langfuse<3`) e a issue #31 mudam para o SDK atual (v4, ou v5 se o servidor for 4.59.0 ou superior).

## Alternativas consideradas

### Alternativa A: v2 self-hosted (a premissa atual do RC-01 e das issues)

- **Prós:** leve (web mais PostgreSQL, que o projeto já tem); funciona com o SDK `langfuse<3` previsto; nenhuma mudança nos requisitos.
- **Contras:** **sem correções de segurança** desde o fim do 1º trimestre de 2025, guardando texto de conversas; o SDK v2 é "deprecated" e o servidor v4 o rejeita, então a saída futura é uma migração; na AWS ficaria em rede privada, o que reduz mas não remove o risco (D-32). **Custo:** zero de infraestrutura nova; **risco:** alto e crescente; **débito técnico** a registrar se escolhida.

### Alternativa B: v3 self-hosted

- **Prós:** recebe correções de segurança até 31/01/2027; mantém o SDK `langfuse<3`.
- **Contras:** exige ClickHouse, Redis e S3 (MinIO no Compose); mínimos de 21,5 GiB somados; **só cerca de dois meses de suporte restante** e depois a migração para a v4 (com mais requisitos); é um custo de montagem e de migração para pouco prazo. **Custo:** infraestrutura e memória altas; **risco:** suporte acabando.

### Alternativa C: v4 self-hosted (linha atual)

- **Prós:** suportada (GA, sem data de fim publicada); mesmo conjunto de componentes da v3, sem serviço novo; mantém os dados na máquina (T-04).
- **Contras:** mesmo peso da v3 (web, worker, PostgreSQL, ClickHouse 25.12 ou superior, Redis 7 ou superior, S3); o guia pede VM de 4 núcleos e 16 GiB; **exige o SDK v4 ou v5** (o `langfuse<3` do RC-01 é rejeitado); a versão do SDK, o `CallbackHandler` e a publicação de scores (issue #38) precisam ser reconferidos (não verificado); o Compose oficial é para experimentar, sem backup. **Custo:** o mais alto em operação; **risco:** estourar a memória da máquina com o LLM local (sem medição), mais complexidade de subida (RNF-20).

### Alternativa C′: v4 self-hosted em profile opcional do Compose (sob demanda)

- **Prós:** mantém os dados na máquina (T-04, sem transferência internacional); só sobe quando o responsável liga o profile (recurso `profiles` do Docker Compose; documentação oficial conferida pelo tech lead em 2026-11-23), então o custo de memória é temporário; valida o RNF-18 sem tocar no padrão.
- **Contras:** mesmo conjunto e mesmo peso da C enquanto ligado (sem medição); exige SDK v4 ou v5; o RNF-20 ("um comando") passa a ter um profile à parte; o Compose oficial não tem backup. **Custo:** memória só quando ligado; **risco:** subida mais complexa e estouro de memória com o LLM local ligado.

### Alternativa D: Langfuse Cloud (só com dados de demonstração)

- **Prós:** sem infraestrutura nem patches a cargo do projeto; Hobby gratuito (50 mil unidades por mês, 30 dias de dados) cobre a escala-alvo, se o consumo por turno for pequeno (não verificado); simplifica o compose, a AWS (sem Fargate nem banco do Langfuse) e o RNF-20.
- **Contras:** **o texto das conversas e o `user_id` saem da máquina** (e da conta AWS), em US, UE ou Japão, sem região no Brasil: exige tratar a LGPD, a base legal ou o consentimento dos alunos e a transferência internacional (D-31); o **Hobby não tem gestão de retenção** (30 dias de acesso) e **não se sabe se o DPA vale no Hobby**; há mascaramento, mas sem política definida (Q-07, Q-11); dependência de um serviço externo e de rede; limites do plano gratuito (2 usuários, 30 dias); o preço e as condições podem mudar; o SDK v2 provavelmente não serve (não verificado). **Custo:** US$ 0 no Hobby, US$ 29 por mês no Core; **risco:** privacidade e dependência.

### Alternativa E: sem plataforma de traces (logs estruturados)

- **Prós:** nenhum componente nem dado fora da máquina; já permitido, porque o RNF-08 diz que o Langfuse é opcional; os logs com `correlation id` respondem a "por que demorou ou errou?" (system design, seção 10).
- **Contras:** sem tela de traces nem latência por nó; **o RNF-18 (Must) só se cumpre "com as chaves configuradas"**, então ele fica sem validação; a issue #31 e o eval com scores (#38) perdem o destino. **Custo:** zero; **risco:** menos diagnóstico de conversas.

## Consequências

### Positivas (da recomendação)

- Nenhum serviço pesado nem componente sem correção de segurança rodando por padrão na máquina do responsável.
- O compose perde o serviço `langfuse` e o banco separado do Langfuse por padrão; a AWS perde o contêiner e o banco dele, se a decisão for esta.
- O handler continua opcional (RNF-08): sem chaves, o estado padrão é sem traces; nenhum dado de aluno vai para fora sem uma decisão explícita.

### Negativas

- **Sem traces por padrão:** o RNF-18 (Must) fica sem validação enquanto o Langfuse estiver desligado, e a issue #31 e o eval com scores (#38) perdem o destino padrão.
- **Se D for usada:** o texto das conversas e o `user_id` saem da máquina, em região fora do Brasil, com **LGPD, consentimento e transferência internacional não resolvidos** (D-31, Q-07, Q-11), **sem gestão de retenção no Hobby** e com o DPA não confirmado para o Hobby; só dados de demonstração.
- **Se C′ for usada:** memória e subida pesadas (sem medição) e um profile a mais no compose.
- **Muda requisitos e issues já escritos, sem que este PR os edite:** RC-01 (`langfuse<3`, "self-hosted"), RNF-20 (o compose lista `langfuse`), a premissa do RNF-18, HR-06 e o mapa da AWS (D-32).
- O SDK deixa de ser `langfuse<3` em qualquer opção exceto A e B: a base de código das issues #31 e #38 muda.

### Riscos

- **Dados pessoais na Cloud sem política:** mitigar com dados de demonstração, mascaramento e a Cloud só para validação; para alunos reais, decidir antes a base legal, a retenção e o DPA (não é consultoria jurídica).
- **Estimativa de unidades errada:** medir o consumo no primeiro uso; o plano gratuito pode não bastar.
- **Mudança de plano ou de condições da Cloud:** E continua sendo o padrão.

## Impacto nas issues que citam Langfuse v2 (não editadas)

| Issue | Onde cita | Muda se D ou E | Muda se C′ | Muda se C |
|---|---|---|---|---|
| #31 (F3-03) | SDK `langfuse<3`, `CallbackHandler`, "validado com a stack no ar" | SDK atual (o handler continua opcional); em D, host da Cloud; em E, sem chaves e sem validação do RNF-18 | SDK v4 ou v5; host do Langfuse local ligado pelo profile | SDK v4 ou v5 |
| #43 (F6-01) | "banco separado do Langfuse" no init do Postgres | Some o banco do Langfuse | O banco do Langfuse continua no init do Postgres (que não é profile); ClickHouse e S3 ficam fora do init | O banco continua, mais ClickHouse e S3 fora do init |
| #44 (F6-02) | serviço `langfuse` (v2) no compose | Serviço removido do padrão | Serviços do Langfuse (web, worker, ClickHouse, Redis, MinIO) passam para um profile | Vários serviços (web, worker, ClickHouse, Redis, MinIO) sempre ligados |
| #45 (F6-03) | `.env.example` com chaves e geração das chaves | Em D, host e chaves da Cloud; em E, chaves vazias (opcionais) | Variáveis de ClickHouse, Redis e S3 | Variáveis de ClickHouse, Redis e S3 |
| #38 (F4-03) | publicar scores no Langfuse | Mesmo SDK novo; em D, scores na Cloud; em E, sem publicação (sem chaves) | SDK v4 ou v5 | SDK v4 ou v5 |
| #35 (F3-07) | testes de degradação, "Langfuse real" sem teste | Sem mudança de fundo | Idem | Idem |
| #46 (F6-04) | só cita `pip-audit`; o impacto (o alvo da auditoria muda com o SDK) é **inferido** | Inferido | Inferido | Inferido |
| #64 | [cloud-aws.md](../arquitetura/cloud-aws.md) (Langfuse v2 em Fargate, banco no RDS) | Contêiner e banco saem do mapa | Fora do mapa padrão; mais serviços se ligado | Fargate com mais serviços e ClickHouse |
| Documentos | [system-design.md](../arquitetura/system-design.md) (seção 7), [hld.md](../hld.md), ROADMAP.md (linhas 84 e 105), [requisitos.md](../requisitos.md) (RC-01, RNF-18, RNF-20) | Texto do Langfuse local e do banco separado muda | Idem, com o profile | Idem, com os serviços adicionais |

## Links

- **Requisitos:** [RNF-08, RNF-18, RNF-20, RNF-03, RC-01, T-04, Q-07, Q-11](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `agent-api` (`observability.py`); `docker-compose.yml`; [system-design.md, seção 10](../arquitetura/system-design.md#10-observabilidade); [cloud-aws.md](../arquitetura/cloud-aws.md); [hld.md](../hld.md) (HR-06)
- **ADRs relacionados:** [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md), [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md), [ADR-0011](0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md); dúvida [D-32](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) (decisão do responsável)
