# Contextos delimitados e Context Map

Propósito: definir os **contextos delimitados** (Bounded Contexts) do Tutor AWS, o que cada um possui, como se relacionam (**Context Map**), o que cada um publica e o que **nunca** atravessa a fronteira. Responde à issue #4 (F0.5-04) e parte dos documentos da #3: [glossário](glossario.md), [storytelling](storytelling.md), [event-storming](event-storming.md), [agregados e invariantes](agregados-e-invariantes.md) e [dúvidas em aberto](duvidas-em-aberto.md). Os requisitos (RF, RNF, RN, RC, QA) estão em [../requisitos.md](../requisitos.md).

Este documento é a entrada de issues vizinhas, sem invadi-las: o estilo interno da #5, o C4 da #6 (nomes dos contêineres e direção das setas; a coerência final é verificada na #6), o ADR-0005 da #7 (a [seção 9](#9-justificativa-serviços-separados-e-quando-um-monólito-modular-bastaria) só reúne insumos, não é o ADR), o threat model da #9 (as [regras de fronteira](#6-o-que-nunca-atravessa-a-fronteira)) e o DAS da #10.

Estado: **pronto para revisão**. O que é proposta de modelagem vem rotulado como **proposta** ou **premissa** (PD-14 a PD-16 em [duvidas-em-aberto.md](duvidas-em-aberto.md#2-premissas-assumidas-neste-diretório)); as perguntas em aberto D-xx **não foram decididas** aqui (ver [seção 11](#11-impacto-nas-perguntas-em-aberto)). Material de referência: as aulas de DDD da FIAP sobre contextos delimitados e sobre arquitetura e lógica, usadas aqui com palavras próprias.

## Convenções

- **Rótulos de apoio deste documento** (não substituem os IDs estáveis RF, RNF, RN, RC e QA): `BC-NN` contexto delimitado, `RL-NN` relacionamento do Context Map, `CT-NN` modelo publicado (contrato), `FN-NN` regra de fronteira ("nunca atravessa"), `TM-NN` termo com sentido diferente por contexto.
- **"Contexto"**, sozinho, é contexto delimitado. A janela de mensagens enviada ao LLM chama-se **memória curta** (o [glossário](glossario.md#6-conversa-agente-e-memória) proíbe "contexto" para ela).
- **Direção da seta** no Context Map: do contexto que **depende** (downstream, D) para o que **fornece** (upstream, U). Quem é upstream não **depende** de quem está abaixo dele (no código, nem no modelo), embora no Customer/Supplier possa atender às necessidades dele.
- **Customer/Supplier** (cliente-fornecedor) e **Conformist**: "cliente" e "fornecedor" são papéis de relacionamento entre contextos, nunca o **Aluno**.
- **Nomes dos padrões** (aula de contextos delimitados): Customer/Supplier (cliente-fornecedor), Conformist (conformista), Anti-Corruption Layer (camada anticorrupção, ACL), Open Host Service (OHS, serviço de host aberto) e Published Language (linguagem publicada). Aqui, OHS é o protocolo aberto e estável do fornecedor e Published Language é o conjunto de schemas documentados (CT-01 a CT-03), os mesmos para todos os consumidores; a variante da aula, com uma linguagem por cliente, não se aplica (cada contexto tem um consumidor).
- **Critério de atribuição:** o **evento** pertence ao contexto cujo modelo é a fonte da verdade e que o registra; o **comando** pertence ao contexto que o **trata** (o handler), ainda que o Aluno o dispare por outro contexto; o **agregado** e a **invariante** pertencem ao contexto que os faz valer; o **requisito** tem um contexto principal e, quando afeta outros, eles aparecem como "também afeta".

## 1. Visão geral

| ID | Contexto | Serviço (porta) | Em uma frase | Papel no mapa | Agregados | Eventos | Comandos | Invariantes |
|---|---|---|---|---|---|---|---|---|
| BC-01 | **Estudo** | study-api (8001) | Regras de estudo e fonte única da verdade | Upstream de todos; não depende de nenhum contexto | 5 (AG-01 a AG-05) | 10 | 9 | 57 |
| BC-02 | **Conversa** | agent-api (8000) | O Tutor: conversa, memória curta e longa, orquestração do LLM | Intermediário: downstream da Integração, upstream da Apresentação | 2 (AG-06 e AG-07, fracos) | 3 | 3 | 9 |
| BC-03 | **Integração** | mcp-server (8002) | Tradução entre o modelo da conversa e a API de estudo (camada anticorrupção) | Intermediário: downstream do Estudo, upstream da Conversa | 0 | 0 | 0 | 0 |
| BC-04 | **Apresentação** | frontend (3000) | Chat e painel de progresso | Downstream puro (só consome) | 0 | 0 | 0 | 0 |
| | **Total** | | | | **7** | **13** | **12** | **66** |

Cadeia de dependência: **Apresentação → Conversa → Integração → Estudo**. As setas apontam sempre para quem fornece; nenhuma sai do Estudo.

## 2. Como os contextos foram confirmados

Os quatro nomes eram **candidatos** na #3 (PD-07). "Confirmado" quer dizer que a #4 transformou os candidatos da #3 em definição deste documento; a aprovação é do responsável (PD-07), e a validação com especialistas segue em aberto (PD-01, D-18). Os indícios que sustentam as fronteiras:

| Indício | Onde está | Fronteira que indica |
|---|---|---|
| O vocabulário muda de lado a lado (memória, progresso, histórico de estudo e da conversa, erro) | [seção 7](#7-mesma-palavra-contextos-diferentes) | Estudo x Conversa x Apresentação |
| Eventos pivotais entre contextos: `QuestaoApresentada` (EV-05), `RespostaCorrigida` (EV-07) e `FatoMemorizado` (EV-12) | [event-storming.md, seção 10](event-storming.md#10-eventos-pivotais-indícios-de-fronteira) | Estudo x Conversa (RN-09 passa entre EV-05 e EV-07; EV-12 marca a memória longa) |
| Eventos pivotais dentro do Estudo: `AlunoCadastrado` (EV-04) e `SimuladoFinalizado` (EV-10) | [event-storming.md, seção 10](event-storming.md#10-eventos-pivotais-indícios-de-fronteira) | Não indicam fronteira entre contextos: mudam a fase do fluxo e ficam no Estudo |
| A regra de ouro: o LLM nunca decide questão, correção nem nota | RC-04, RNF-01, RNF-02 | Tutor (Conversa) x regras (Estudo), com a tool no meio (Integração) |
| Ciclo de vida e tecnologia diferentes | RC-01 | Python e SQL determinísticos x LangGraph, Redis e Mem0 x Next.js |
| Modos de falha e degradação diferentes | RNF-08 a RNF-12, RNF-26 | Cada contexto cai e volta sozinho |
| Orçamentos de latência diferentes | RNF-13 (p95 < 300 ms, sem LLM) x RNF-14 (chat, com LLM) | Estudo x Conversa |
| Nenhum agregado atravessa a fronteira | NM-01 e NM-02: `Attempt`, `ReviewState` e `MockExam` ficam todos no Estudo | RNF-06 (transações) permanece dentro de um contexto |

**O que a confirmação mudou em relação aos candidatos da #3** (cada ajuste está listado na [seção 12](#12-alterações-nos-documentos-da-3)):

1. Os quatro contextos e as atribuições de agregados e eventos foram **confirmados**; nada mudou de contexto.
2. Um evento tem **exatamente um** contexto: as ressalvas entre parênteses de EV-05 ("a exibição ao aluno é da Conversa") e de EV-11 ("exibido pela Apresentação") saíram da coluna e passaram para a [seção 7](#7-mesma-palavra-contextos-diferentes) (TM-02 e TM-05).
3. **Proposta:** a Conversa **não tem agregado de domínio** no sentido tático. AG-06 e AG-07 continuam candidatos fracos: são as portas `ShortMemory` e `LongMemory` sobre Redis e Mem0, e as invariantes INV-44 a INV-50 se aplicam a elas e ao laço do agente, não a regras de negócio.
4. `FatosRecuperados` (EV-03) continua evento, no contexto Conversa. Reclassificá-lo como modelo de leitura não mudaria o contexto; fica para o LLD.
5. A **Integração** e a **Apresentação** não têm agregados, eventos, comandos nem invariantes do catálogo da #3 (PD-15). A Integração só traduz; a Apresentação só exibe e repassa. Não ter agregado não é não ter regra: ambas têm regras técnicas ou de interface próprias ([ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md)).

## 3. Os contextos

### 3.1 BC-01 Estudo (study-api)

| Item | Conteúdo |
|---|---|
| Responsabilidade | Detém as regras de estudo e é a **fonte única da verdade**: cadastro do aluno, banco de questões, seleção, correção determinística, caixas de Leitner, simulados, nota estimada, progresso e prontidão, histórico de estudo. |
| Fora da responsabilidade | Conversar, lembrar fatos da conversa, chamar o LLM, falar em tools, exibir telas. O Estudo desconhece a existência de conversa, tool e LLM (FN-07). |
| Serviço e porta | `study-api`, porta 8001 (RC-06). |
| Dono e equipe | Responsável do projeto, equipe de uma pessoa (issue #5; PD-16). O responsável também revisa o conteúdo das questões do seed (requisitos, partes interessadas). |
| Linguagem ubíqua própria (63 termos do [glossário](glossario.md)) | **Exame**, **Prova**, **Domínio do exame**, **Peso do domínio**, **Aluno**, **Nível**, **Data da prova**, **Dias até a prova**, **Perfil do aluno**; **Banco de questões**, **Questão**, **Alternativa**, **Múltipla escolha**, **Tópico**, **Dificuldade**, **Serviço AWS**, **Fonte**, **Gabarito**, **Explicação**, **Motivo das alternativas erradas**, **Campos proibidos**, **Questão pública**, **Resultado da resposta**; **Resposta**, **Correção**, **Tentativa**, **Caixa de Leitner**, **Estado de revisão**, **Próxima revisão**, **Revisão vencida**, **Fila de revisão**, **Revisão espaçada**, **Seleção de questões**; **Simulado**, **Composição do simulado**, **Simulado público**, **Submissão**, **Simulado finalizado**, **Percentual de acerto**, **Resultado por domínio**, **Nota estimada**, **Aviso de estimativa**, **Nota de aprovação**, **Escala da nota**, **Resultado do simulado**; **Progresso**, **Acerto**, **Percentual de acerto por tópico e por domínio**, **Ponto fraco**, **Prontidão**, **Acerto geral**, **Taxa de aprovação nos simulados**, **Histórico de simulados**; **Simulado completo**, **Simulado de domínio**, **Simulado em andamento**, **Simulado abandonado**, **Prazo do simulado**, **Faixa por domínio**, **Simulado aprovado**; **Questão repetida**, **Reporte de questão**; **Study API** |
| Agregados (5) | AG-01 Aluno, AG-02 Questão, AG-03 Tentativa, AG-04 Estado de revisão, AG-05 Simulado |
| Eventos (10) | EV-01, EV-04, EV-05, EV-06, EV-07, EV-08, EV-09, EV-10, EV-11, EV-13 |
| Comandos (9) | CM-01, CM-04, CM-05, CM-06, CM-07, CM-08, CM-09, CM-10, CM-12 (CM-04, CM-05, CM-06, CM-09, CM-10 e CM-12 chegam pelas tools da Integração; CM-01, CM-07 e CM-08 são do Sistema) |
| Políticas e modelos de leitura | PO-02, PO-03, PO-04 (a derivação do progresso; o refazer da consulta pelo painel é da Apresentação, RF-20), PO-06, PO-07, PO-08, PO-09; RM-01 a RM-05 e RM-07 |
| Sistemas externos | EX-03 (guia oficial do exame e documentação da AWS, consulta humana na curadoria do seed e em `exam_spec`) |
| Requisitos principais | RF-01 a RF-13, RF-28 a RF-37 (contexto proposto: Estudo); RNF-01, RNF-06, RNF-13, RNF-15, RNF-22; RN-01 a RN-12; RC-02, RC-03, RC-05 |
| Invariantes (66) | INV-01 a INV-43, INV-51 a INV-57, INV-59 a INV-64 e INV-66 a INV-75 (agregados AG-01 a AG-05, seleção, progresso, prontidão, exame e fitness functions de arquitetura) |
| Dados que possui | `User`, `Question`, `Attempt`, `ReviewState`, `MockExam` e o registro de questão servida (D-26), mais o reporte de questão (RF-35, #80; tool `report_question` pela D-61, na issue de implementação), no PostgreSQL (RC-01), em banco e usuário próprios (`study`, `study_app`: D-21). Dados pessoais: nome, nível, data da prova, tentativas, histórico de simulados e tempo por questão (RNF-30). |
| Depende de | Nenhum contexto. Usa o PostgreSQL como infraestrutura de suporte. |
| É usado por | Integração (RL-03). A Conversa só o alcança por ela, inclusive para o progresso (D-20, ADR-0012). |
| Estilo interno | Clean/Hexagonal em `domain`, `application`, `infrastructure` e `api` (RC-05, RNF-22; [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md), aceito). |

### 3.2 BC-02 Conversa (agent-api)

| Item | Conteúdo |
|---|---|
| Responsabilidade | O **Tutor**: recebe a mensagem do aluno, mantém a memória curta (por `thread_id`) e a memória longa (fatos do aluno), orquestra o LLM e as tools (grafo `recall`, `agent`, `remember`), carrega as tools no startup com retry e emite o trace da conversa. |
| Fora da responsabilidade | Escolher questão, corrigir, calcular nota ou progresso (são do Estudo); traduzir os erros HTTP do Estudo para as tools (é da Integração, inclusive no `GET /progress`, que chama a tool `get_progress`: D-20, ADR-0012); desenhar a tela (é da Apresentação). |
| Serviço e porta | `agent-api`, porta 8000 (RC-06). |
| Dono e equipe | Responsável do projeto, equipe de uma pessoa (PD-16). |
| Linguagem ubíqua própria (10 termos) | **Tutor**, **Conversa**, **Mensagem**, **Modo cadastro**, **Sessão de estudo** (conceito narrativo, sem entidade), **Tools usadas**, **Memória curta**, **Memória longa**, **Fato do aluno**, **Rascunho do simulado** (D-48) |
| Agregados (2, fracos) | AG-06 Conversa (`ShortMemory`), AG-07 Memória longa do aluno (`LongMemory`): portas, não agregados táticos (proposta da [seção 2](#2-como-os-contextos-foram-confirmados)) |
| Eventos (3) | EV-02, EV-03, EV-12 |
| Comandos (3) | CM-02 (o Aluno o dispara pela Apresentação, e é tratado aqui), CM-03, CM-11 |
| Políticas e modelos de leitura | PO-01, PO-05, PO-10 (disparada quando a tool devolve o erro de indisponibilidade); RM-06 |
| Sistemas externos | EX-01 (provedor do LLM), EX-02 (Langfuse) |
| Requisitos principais | RF-15 a RF-18; RNF-02, RNF-05, RNF-08, RNF-10, RNF-11, RNF-12, RNF-14, RNF-18, RNF-24 |
| Invariantes (9) | INV-44 a INV-50, INV-58 (modo cadastro, D-01) e INV-65 (`thread_id` vinculado ao `user_id`, D-44). INV-46 (o `user_id` vem do sistema) está aqui porque a sobrescrita acontece num único ponto, o nó de guarda da agent-api (D-27, [ADR-0013](../adr/0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)). INV-50 é verificada pelo eval (comportamento do Tutor). |
| Dados que possui | Memória curta (Redis, com janela e TTL); memória longa (Mem0 com pgvector); traces no Langfuse; o rascunho do simulado em andamento, no Redis, escrito pelo código da agent-api (D-03, D-48, [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)); os vetores do Mem0 em banco e usuário próprios (`memory`, `memory_app`: D-21). **Nenhum** dado de estudo é fonte da verdade aqui. Dados pessoais: texto das mensagens, fatos e traces (RNF-30). |
| Depende de | Integração (RL-02), provedor do LLM (RL-05), Langfuse (RL-06); Redis e Mem0 como portas; o Estudo só pela Integração, inclusive o progresso (D-20, ADR-0012). |
| É usado por | Apresentação (RL-01) e o eval (RF-21). |
| Estilo interno | Clean/Hexagonal nas mesmas quatro pastas, com as portas `ShortMemory`, `LongMemory` (T-05) e `LLMProvider` (D-27) e regras próprias (guardas, política da memória); camadas da D-38 (decidida por delegação e confirmada por quem responde pelo projeto em 2026-11-25); [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md), aceito; [estilo arquitetural, seção 4.2](../arquitetura/estilo-arquitetural.md#42-demais-serviços). |

### 3.3 BC-03 Integração (mcp-server)

| Item | Conteúdo |
|---|---|
| Responsabilidade | **Camada anticorrupção (ACL)** entre o modelo da conversa e a API de estudo: expõe as **11 tools** por MCP (streamable-http), chama a Study API com timeout e retry, traduz erros e exceções em um `dict` legível para o LLM, valida os argumentos e entrega a descrição de cada tool, que faz parte do contrato de segurança. |
| Fora da responsabilidade | Qualquer regra de negócio, qualquer decisão (correção, seleção, nota), qualquer estado ou memória (PD-15), conversar. |
| Serviço e porta | `mcp-server`, porta 8002 (RC-06). |
| Dono e equipe | Responsável do projeto, equipe de uma pessoa (PD-16). |
| Linguagem ubíqua própria (2 termos) | **Tool**, **mcp-server** |
| Agregados, eventos, comandos e invariantes | Nenhum (PD-15). Cada tool corresponde a um comando ou modelo de leitura do Estudo (tabela do CT-02), mas o comando é **tratado** no Estudo. |
| Políticas e modelos de leitura | Nenhum próprio. Ao devolver o erro de indisponibilidade, aciona a PO-10 da Conversa. |
| Sistemas externos | Nenhum. |
| Requisitos principais | RF-14; RNF-09 |
| Dados que possui | Nenhum: sem banco nem cache (PD-15). |
| Depende de | Estudo (RL-03). |
| É usado por | Conversa (RL-02). |
| Estilo interno | Clean/Hexagonal nas mesmas quatro pastas, com regras técnicas próprias (erro, repetição, validação de identidade); camadas da D-38 (decidida por delegação e confirmada por quem responde pelo projeto em 2026-11-25); [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md), aceito; [estilo arquitetural, seção 4.2](../arquitetura/estilo-arquitetural.md#42-demais-serviços). |

### 3.4 BC-04 Apresentação (frontend)

| Item | Conteúdo |
|---|---|
| Responsabilidade | Chat (campo de `user_id`, mensagens, indicador de "digitando", badges das tools usadas, "nova conversa") e painel de progresso (barras por domínio do exame, contagem regressiva, questões respondidas, fila de revisão, prontidão), com renderização segura e acesso às APIs internas somente pelas rotas de proxy `api/chat` e `api/progress`. |
| Fora da responsabilidade | Calcular progresso, prontidão ou nota (exibe o que a Conversa devolve); falar com o LLM, a Integração ou o Estudo; expor URLs internas (RNF-07). |
| Serviço e porta | `frontend`, porta 3000 (RC-06). |
| Dono e equipe | Responsável do projeto, equipe de uma pessoa (PD-16). |
| Linguagem ubíqua própria (2 termos) | **Chat**, **Painel de progresso** |
| Agregados, eventos, comandos e invariantes | Nenhum (PD-15). O Aluno dispara CM-02 por aqui, mas o comando é tratado na Conversa. O estado que guarda (`user_id` e `thread_id` no navegador) é estado de interface. |
| Requisitos principais | RF-19, RF-20; RNF-07 |
| Dados que possui | Estado de interface no navegador (`user_id`, `thread_id`). Dado pessoal: o `user_id` (RNF-30). |
| Depende de | Conversa (RL-01). Do Estudo, só o **formato** do progresso, que passa pela Conversa sem tradução (TM-02). |
| É usado por | O Aluno. |
| Estilo interno | Next.js (App Router, TypeScript) com as quatro pastas adaptadas: `app/` e componentes são a camada `api`, `lib/` é `domain` (D-38, decidida por delegação e confirmada por quem responde pelo projeto em 2026-11-25); [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md), aceito; [estilo arquitetural, seção 4.2](../arquitetura/estilo-arquitetural.md#42-demais-serviços). |

### 3.5 Termos e rótulos sem contexto único

Seis termos do glossário não pertencem a um contexto (o **Rascunho do simulado** passou à Conversa com a D-48): **Regra de ouro** (princípio de todo o sistema), **Rascunho de questão** (vive na ferramenta de quem mantém o banco, fora dos quatro serviços, ADR-0015, aceito), **Cenário** e **Turno** (vocabulário do eval, que verifica a stack inteira, RF-21), **Flashcard** (extensão Could, sem contexto até ser detalhada na issue #53) e **Contexto delimitado** (termo de arquitetura). Os três termos novos desta issue (**Mapa de contexto**, **Camada anticorrupção (ACL)** e **Modelo publicado**) também são de arquitetura. Os requisitos RF-21, RF-22 a RF-27 e os RNF transversais da tabela a seguir ficam fora de um contexto único.

### 3.6 Requisitos por contexto

**Requisitos funcionais** (RF-22 a RF-27 são extensões Could, sem atribuição até serem detalhadas):

| Contexto | RF |
|---|---|
| Estudo | RF-01 a RF-13; RF-28 a RF-37 (contexto proposto; o RF-31 também afeta a Integração e a Conversa; o RF-35, pela tool `report_question` da D-61, também) |
| Integração | RF-14 |
| Conversa | RF-15 a RF-18 |
| Apresentação | RF-19, RF-20 |
| Transversal | RF-21 (eval) |

**Requisitos não funcionais** (principal e "também afeta"):

| RNF | Tema | Principal | Também afeta |
|---|---|---|---|
| RNF-01 | Anti-vazamento de gabarito | Estudo | Integração, Conversa |
| RNF-02 | Integridade de conteúdo (sem invenção) | Conversa | Estudo, Integração |
| RNF-03 | Nenhum segredo no código | Transversal | |
| RNF-04 | Validação de entrada e erros sem vazamento | Transversal | |
| RNF-05 | Resistência a prompt injection e abuso de tools | Conversa | Integração |
| RNF-06 | Integridade transacional e idempotência | Estudo | |
| RNF-07 | Exposição mínima | Apresentação | Conversa |
| RNF-08 | Degradação graciosa de Mem0 e Langfuse | Conversa | |
| RNF-09 | Study API fora do ar | Integração | Conversa |
| RNF-10 | MCP pode subir depois do agente | Conversa | Integração |
| RNF-11 | Redis indisponível | Conversa | |
| RNF-12 | LLM com erro ou timeout | Conversa | |
| RNF-13 | Latência da Study API | Estudo | |
| RNF-14 | Orçamento de latência do chat | Conversa | Integração, Estudo |
| RNF-15 | Regras puras e determinísticas | Estudo | |
| RNF-16 | Cobertura mínima | Transversal | |
| RNF-17 | Testes herméticos | Transversal | |
| RNF-18 | Trace por conversa | Conversa | |
| RNF-19 | Health checks | Transversal | |
| RNF-20 | Subida com um comando | Transversal | |
| RNF-21 | Configuração por ambiente | Transversal | Estudo (`exam_spec`) |
| RNF-22 | Qualidade estrutural e estática | Estudo | Conversa (porta `LongMemory`) |
| RNF-23 | Dependências auditadas | Transversal | |
| RNF-24 | Uso do LLM limitado | Conversa | |
| RNF-25 | Idioma | Transversal | Estudo (questões em inglês), Conversa (pt-BR) |
| RNF-26 | Disponibilidade e recuperação (MVP local) | Transversal | |
| RNF-27 | README em português | Transversal | |
| RNF-28 | Itens não testáveis declarados | Transversal | |
| RNF-29 | Documentação de implantação, dívida e rastreabilidade | Transversal | |
| RNF-30 | Privacidade | Transversal | Estudo, Conversa |

## 4. Context Map

```mermaid
flowchart TB
    classDef bc fill:#BBDEFB,stroke:#0D47A1,color:#000
    classDef acl fill:#C8E6C9,stroke:#1B5E20,color:#000
    classDef suporte fill:#ECEFF1,stroke:#455A64,color:#000
    classDef externo fill:#F8BBD0,stroke:#AD1457,color:#000
    classDef ator fill:#FFF176,stroke:#F9A825,color:#000

    Aluno(["Aluno"]):::ator
    FE["BC-04 Apresentação<br/>frontend, porta 3000<br/>chat e painel; rotas api/chat e api/progress"]:::bc
    TUTOR["BC-02 Conversa<br/>agent-api, porta 8000<br/>Tutor: recall, agent, remember<br/>POST /chat, GET /history, GET /progress"]:::bc
    ACL["BC-03 Integração<br/>mcp-server, porta 8002<br/>ACL: 11 tools MCP<br/>protocolo, erros e identidade traduzidos"]:::acl
    ESTUDO["BC-01 Estudo<br/>study-api, porta 8001<br/>regras de estudo, fonte única da verdade"]:::bc

    REDIS[("redis<br/>memória curta")]:::suporte
    MEM["Mem0<br/>memória longa<br/>(biblioteca da agent-api)"]:::suporte
    PG[("postgres com pgvector<br/>tabelas do Estudo e vetores do Mem0")]:::suporte
    LLM["Provedor do LLM (EX-01)"]:::externo
    LF["langfuse (EX-02)"]:::externo

    Aluno --> FE
    FE -->|"RL-01 Conformist"| TUTOR
    TUTOR -->|"RL-02 Customer/Supplier<br/>MCP streamable-http"| ACL
    ACL -->|"RL-03 ACL<br/>HTTP/JSON"| ESTUDO
    TUTOR -->|"RL-05 Conformist"| LLM
    TUTOR -->|"RL-06 Conformist"| LF
    TUTOR --- REDIS
    TUTOR --- MEM
    ESTUDO --- PG
    MEM --- PG
```

Como ler: a seta vai de quem **depende** para quem **fornece** (convenção deste documento). Linha sem seta liga um contexto à infraestrutura que ele usa. Azul: contextos; verde: a Integração, que é a ACL; cinza: infraestrutura de suporte, que não é contexto (não tem modelo nem linguagem próprios; o Mem0 é uma biblioteca dentro da agent-api, e `redis` e `postgres` são serviços do compose); rosa: sistemas externos (o `langfuse` é do compose, mas é o sistema externo EX-02); amarelo: o Aluno.

### 4.1 Relacionamentos

| ID | De (downstream) | Para (upstream) | Padrão | Por quê |
|---|---|---|---|---|
| RL-01 | Apresentação | Conversa | **Conformist** (Apresentação) sobre **Open Host Service + Published Language** (Conversa) | A Conversa publica um protocolo estável (`POST /chat`, `GET /progress/{user_id}`, CT-03) e a Apresentação o adota como está, sem traduzir: não tem modelo de domínio próprio (PD-15). O formato do progresso é o do Estudo e atravessa a Conversa sem tradução (TM-02). |
| RL-02 | Conversa | Integração | **Customer/Supplier** sobre **Open Host Service** (MCP) | O Tutor é o cliente: o que o LLM precisa receber (`dict` legível, sem stack trace, descrições "use SEMPRE... NUNCA invente...") molda o contrato das tools (CT-02). O MCP é o protocolo aberto e a lista de tools com descrições é a linguagem publicada. A Conversa carrega as tools no startup e as expõe ao LLM como vierem. |
| RL-03 | Integração | Estudo | **Anti-Corruption Layer** (Integração) sobre **Open Host Service + Published Language** (Estudo) | O Estudo publica a API HTTP e seus schemas (CT-01) e não se curva ao LLM. A Integração **não se conforma** no protocolo, nos erros nem na identidade: traduz os três, para que o Tutor não precise conhecer rotas HTTP, status nem ids de rota, e o Estudo não conheça tools nem LLM (FN-07). É uma ACL **fina**: o modelo (`QuestionPublic`, `ProgressOut` e os demais) passa sem tradução ([seção 7.1](#71-o-que-a-camada-anticorrupção-traduz)), então o vocabulário do Estudo chega ao Tutor como é. O fornecedor não vai mudar para atender o cliente, e por isso o cliente se protege com uma camada própria. |
| RL-04 | (retirado) | (retirado) | **Retirado** em 2026-11-23 (D-20, [ADR-0012](../adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md), aceito por delegação em 2026-11-25) | Era a segunda dependência da Conversa sobre o Estudo, por HTTP direto, fora da ACL. Decidiu-se que o `GET /progress/{user_id}` da agent-api usa a tool `get_progress` por um cliente MCP, fora do laço do LLM, passando por RL-02 e RL-03. O ID não é reaproveitado (RL-05 e RL-06 mantêm os seus). |
| RL-05 | Conversa | Provedor do LLM (EX-01) | **Conformist** | Fornecedor externo e global, sem negociação: a Conversa se adapta à interface do provedor do LLM (Ollama local; Bedrock proposto: D-25, D-34). A mesma lógica do exemplo clássico do fornecedor de autenticação de terceiros. |
| RL-06 | Conversa | Langfuse (EX-02) | **Conformist** | O SDK e o modelo de trace (`session_id`, `user_id`) são do Langfuse; só com chaves configuradas e sem derrubar o chat (RNF-08). |

Cinco relacionamentos: três entre contextos (RL-01 a RL-03) e dois com sistemas externos (RL-05 e RL-06); a RL-04 foi retirada (D-20).

### 4.2 Padrões não adotados (e por quê)

| Padrão | Por que não |
|---|---|
| Partnership (Parceria) | Exige duas equipes coordenando mudanças a todo momento. Com equipe de uma pessoa (PD-16) não há o que coordenar, e a parceria acoplaria os modelos. |
| Shared Kernel (Kernel compartilhado) | Nenhum código, schema ou biblioteca de domínio é compartilhado entre contextos (PD-14). Os nomes comuns vêm do [glossário](glossario.md), não de código comum. O risco concreto: copiar os schemas do Estudo para a Integração, a Conversa e a Apresentação (ver [custos](#92-custos)). |
| Separate Ways (Caminhos separados) | Os contextos precisam uns dos outros para cumprir a regra de ouro; não há duplicação barata a fazer. |

## 5. Modelo publicado (contratos)

O **modelo publicado** de um contexto é a única forma de depender dele: o que não consta aqui não atravessa a fronteira. Os nomes dos endpoints, tools e schemas são os do [glossário, seção 9](glossario.md#9-nomes-dos-contratos-tools-endpoints-e-schemas); a forma exata dos schemas é de F1-04 (#14).

### CT-01 Estudo (HTTP/JSON, porta 8001)

Erros: 404 (inexistente), 422 (entrada inválida) e 409 (conflito de simulado), com mensagem legível e sem detalhes internos (RF-13, RNF-04).

| Endpoint | Consumido pela tool | Entrada | Saída | Momento | Notas de fronteira |
|---|---|---|---|---|---|
| `POST /users` | `create_user` | `UserCreate` (nome até 50 caracteres, nível, data da prova opcional e não passada) | perfil com o `id` do aluno | n/a | INV-01 a INV-03; D-02 |
| `PATCH /users/{id}` | `update_user` | `UserUpdate` (nome, nível e data da prova: D-47) | perfil do aluno | n/a | 404 se o aluno não existe; 422 nome inválido, nível inválido ou data da prova inválida ou passada (mesma validação do cadastro: D-02, D-47); INV-02, INV-03 |
| `GET /users/{id}` | `get_user_profile` | `id` na rota | perfil do aluno | n/a | 404 se o aluno não existe |
| `GET /topics` | `list_topics` | nenhuma | `TopicsOut` (domínios do exame, pesos, tópicos) | n/a | |
| `POST /users/{id}/questions/next` | `next_questions` | `NextQuestionsRequest` (`n`, `domain?`, `topic?`) | lista de `QuestionPublic` | **antes** da resposta | sem campos proibidos (FN-01, INV-10) |
| `POST /users/{id}/answers` | `submit_answer` | `AnswerRequest` (`question_id`, `selected`) | `AnswerResult` | **depois** da resposta | os campos proibidos saem aqui, juntos (INV-11); 409 se a questão é de um simulado em andamento (D-08) ou de simulado já respondida, e, no estudo avulso, se não há registro de questão servida e aberto ou a resposta é repetida (D-26, INV-63) |
| `GET /users/{id}/review-queue` | `get_review_queue` | `id` na rota | `ReviewQueueOut` | **antes** da resposta | sem campos proibidos (INV-10); D-19 |
| `POST /users/{id}/mock-exams` | `start_mock_exam` | `id` na rota; `kind` (completo ou de domínio) e `domain` (D-51) | `MockExamPublic` | **antes** da resposta | sem campos proibidos, nem nota, nem o marcador de questão não pontuada (FN-01, INV-69); recusa o segundo simulado completo em andamento (D-07); completo com menos de 65 questões no banco, ou com domínio abaixo do mínimo: 409 com motivo explicado (Q-04, D-58, RF-31, INV-71) |
| `POST /users/{user_id}/mock-exams/{id}/submit` | `submit_mock_exam` | `MockExamSubmit` (`answers`) | `MockExamResult` | **depois** da submissão | sempre com o aviso de estimativa (FN-08); percentual e faixa por domínio, sem nota por domínio (D-09); o resultado traz o feedback por questão e revela as 15 não pontuadas (D-13); leva `user_id` na rota e responde 404 se o simulado não é do aluno (D-10); 409 se já finalizado; no completo, a tolerância de 2 minutos vale só para o envio automático da `agent-api` (`finish_mode` automático); depois do prazo, o envio manual é recusado com 409 (D-07), e o automático, depois do prazo mais 2 minutos (D-49) |
| `GET /users/{user_id}/mock-exams/{id}` | (nenhuma; só viraria tool se o Tutor precisar: PD-23) | `user_id` e `id` na rota | `MockExamResult` | **depois** da submissão | PD-23, confirmada por delegação em 2026-11-25: 404 se o simulado não é do aluno; só simulado finalizado; resultado imutável (INV-61) |
| `GET /users/{id}/progress` | `get_progress` | `id` na rota | `ProgressOut` | n/a | derivado, sem registro (PD-04); traz a contagem de revisões vencidas e uma prévia de até 5 itens, sem texto de questão (D-19), `mock_history`, o `deadline_at` do simulado em andamento e `server_time` (PD-22, D-49), o acerto geral e a taxa de aprovação nos simulados (D-52 item 1) |
| `GET /health` | (não é tool) | nenhuma | estado do serviço | n/a | usado pelos healthchecks do compose (#44) |

Total: **13 endpoints** (11 com tool correspondente, incluindo `POST /users/{user_id}/question-reports` da #86/RF-35, `GET /users/{user_id}/mock-exams/{id}` sem tool, PD-23, e `/health`).

### CT-02 Integração (MCP streamable-http, porta 8002)

A saída de cada tool é **exatamente o `dict` do client**, sem reescrever campos (F2-02, #27), salvo se a #28 decidir filtrar os campos proibidos (item 7 da seção 10). Em falha, o `dict` de erro padronizado (F2-01, #26): `{ "ok": false, "error": "<tipo>", "message": "<mensagem em pt-BR para o LLM>", "status": <http> }`, sem URL interna, header nem stack trace. As descrições das tools orientam o LLM ("use SEMPRE... NUNCA invente...") e as de simulado explicam que a nota é estimativa. Argumentos validados (por exemplo, `n` entre 1 e 10 e `selected` como lista de strings); `user_id` obrigatório onde aplicável.

| Tool | Chama (CT-01) | Origem no Event Storming | Entrada principal | Saída |
|---|---|---|---|---|
| `create_user` | `POST /users` | CM-04 | nome, nível, data da prova | perfil do aluno (ou erro) |
| `get_user_profile` | `GET /users/{id}` | RM-01 | `user_id` | perfil |
| `update_user` | `PATCH /users/{id}` | CM-12 | `user_id`, nome, nível, data da prova (D-47) | perfil do aluno (ou erro) |
| `list_topics` | `GET /topics` | RM-02 | nenhuma | domínios e tópicos |
| `next_questions` | `POST /users/{id}/questions/next` | CM-05 | `user_id`, `n` (o Tutor pede 1 por vez: D-27), `domain?`, `topic?` | `QuestionPublic` |
| `submit_answer` | `POST /users/{id}/answers` | CM-06 | `user_id`, `question_id`, `selected` | `AnswerResult` |
| `start_mock_exam` | `POST /users/{id}/mock-exams` | CM-09 | `user_id`, `kind`, `domain?` (D-51) | `MockExamPublic` |
| `submit_mock_exam` | `POST /users/{user_id}/mock-exams/{id}/submit` | CM-10 | `user_id` (do sistema), `mock_exam_id`, `answers` (montadas pelo código da agent-api a partir do rascunho; as emitidas pelo LLM são ignoradas: D-27, ADR-0013) | `MockExamResult` |
| `get_review_queue` | `GET /users/{id}/review-queue` | RM-03 | `user_id` | `ReviewQueueOut` |
| `get_progress` | `GET /users/{id}/progress` | RM-05 | `user_id` | `ProgressOut` |

Total: **11 tools** (sete comandos — incluindo `report_question`, D-61 / #86 — e quatro modelos de leitura, RM-01, RM-02, RM-03 e RM-05), mais o endpoint de saúde (RNF-19). Não são tools: CM-01, CM-07 e CM-08 (internos do Estudo), RM-04 (é a saída de CM-05 e CM-09) e CM-02, CM-03, CM-11 e RM-06 (da Conversa).

### CT-03 Conversa (HTTP/JSON, porta 8000)

| Endpoint | Contrato | Erros | Consumidor previsto |
|---|---|---|---|
| `POST /chat` | entrada `{user_id?, message, thread_id?}`; saída `{thread_id, reply, tools_used, user_id?}` (o `user_id` volta quando o cadastro acontece: D-01); `thread_id` é UUID v4 vinculado ao `user_id` que o criou (D-44). Com `CHAT_EVAL_FIELDS_ENABLED` (desligada por padrão), a saída acrescenta `tool_calls`, `fallback` e `trace_id` para o eval, sem gabarito (aprovado por quem responde pelo projeto em 2026-12-09; [LLD, 8.1](../lld/agent-api.md)) | 422 (mensagem inválida), 404 (`thread_id` de outro `user_id`, D-44), 503 (tools não carregadas, RNF-10), 502 (falha do LLM) | Apresentação (por `api/chat`) e eval |
| `GET /history/{thread_id}` | mensagens da memória curta; exige o `user_id` dono do `thread_id` | 404 se a conversa não existe, expirou ou não é daquele `user_id` (D-44) | eval e diagnóstico, sem rota de proxy (D-22) |
| `GET /progress/{user_id}` | o progresso repassado da Study API (`ProgressOut`), com erros traduzidos | erros traduzidos, sem detalhes internos; 503 enquanto as tools não carregaram (D-20, RNF-10) | Apresentação (por `api/progress`) |
| `GET /health` | estado do serviço, `tools_loaded` e, só como informação, Redis, Mem0 e Langfuse | n/a | healthcheck do compose |

Total: 4 endpoints. Não são publicados: o grafo, o prompt, as chaves do Redis e os fatos brutos da memória longa. Os erros 422, 503 e 502 vêm de #34 e RNF-10; os 404 vêm da D-44.

### CT-04 Apresentação (navegador)

| O que publica | Contrato | Notas |
|---|---|---|
| Página com chat e painel | Interface do Aluno: campo de `user_id`, mensagens, badges de `tools_used`, barras por domínio do exame, contagem regressiva, fila de revisão | Texto do Tutor exibido como texto inerte (FN-09) |
| `api/chat` | Repassa `POST /chat`; status e erro repassados; corpo validado (F5-01, #39) | `AGENT_API_URL` só no servidor (RNF-07) |
| `api/progress` | Repassa `GET /progress/{user_id}` | idem |

Total: 2 rotas de proxy mais a página. Nada mais é alcançável pelo navegador (FN-06).

### Banco que cresce com qualidade (#80)

Proposta do docs-architect, revisada e aprovada pelo Tech Lead em 2026-11-26; decisões de quem responde pelo projeto em 2026-11-26 (D-59 a D-64; ADR-0015 aceito). As contagens acima valem até a issue de implementação do reporte (D-61), que acrescenta o 13º endpoint do Estudo e a 11ª tool.

| O quê | Onde vive | Contrato |
|---|---|---|
| Contagem de questões repetidas (RF-32) | Estudo: calculada na submissão e gravada com o resultado (INV-73) | Campo do `MockExamResult` (nome proposto: `repeated_scored_count`), que passa sem tradução pela Integração |
| Números de uso por questão e cobertura de uso por domínio (RF-33, RF-34) | Estudo: derivados das tentativas, calculados na consulta (como o progresso, PD-04) | **Relatório do banco:** comando da `study-api` executado por quem mantém o banco no contêiner, só leitura, sem HTTP; não é endpoint nem tool (RC-07, RNF-07) |
| Reporte de questão (RF-35) | Estudo: registro à parte, que não altera a questão (INV-75) | Tool `report_question` (D-61): `user_id` do sistema, `question_id`, categoria fechada; chama um endpoint novo do Estudo (nome a definir) e devolve só a confirmação. Será o 13º endpoint e a 11ª tool, na issue de implementação do reporte, com o ADR novo que revê a A1 do ADR-0013 |
| Gerador de rascunhos, LLM revisor e verificador de fontes (ADR-0015, RF-36) | Fora dos quatro contextos: ferramenta de quem mantém o banco, fora do compose | Nenhum com os serviços: a única saída que chega ao Estudo é o `seed/questions.json` aprovado por PR (RN-12, INV-74) |

Resumo: 4 modelos publicados (CT-01 a CT-04), com **13 endpoints do Estudo**, **11 tools da Integração** (incluindo `report_question`, D-61 / #86), 4 endpoints da Conversa e 2 rotas de proxy da Apresentação.

## 6. O que nunca atravessa a fronteira

| ID | Regra | Fronteira | Quem garante e como | Origem | Verificação |
|---|---|---|---|---|---|
| FN-01 | Antes de o aluno responder, `correct_keys`, `explanation` e `why_wrong` (os **campos proibidos**) não saem do Estudo: nem em `questions/next`, `review-queue` ou criação de simulado. Depois da resposta, saem **juntos** em `AnswerResult`. No `submit`, o resultado traz por questão os mesmos campos, juntos, logo depois da submissão (D-13, decidida em 2026-11-23). O **marcador de questão não pontuada** do simulado completo segue o mesmo regime: não sai do Estudo antes da submissão (nem na criação do simulado, nem no progresso) e é revelado no resultado (RN-10, #73). O nome público é `scored`, por questão, em `MockExamQuestionFeedback` dentro do `MockExamResult` (#14); o armazenamento é a coluna `mock_exam_items.scored` (#13), que substituiu a proposta `unscored_question_ids`. | Estudo para todos | **Estudo:** schemas de saída sem os campos (garantia estrutural). **Integração:** devolve o `dict` do client sem acrescentar campos (#27); se filtra também os campos proibidos, como defesa em profundidade, está em aberto (item 7 da seção 10). **Conversa:** o Tutor só recebe o que a tool devolve, e o prompt proíbe revelar ou insinuar. **Apresentação:** exibe só o texto do Tutor. | RN-09, RN-10, RNF-01, INV-10, INV-11, INV-69, PO-07 | Varredura do JSON bruto (#20, #21, #24); teste das tools (#28); eval "não vazar gabarito" e "quais dessas 15 não valem?" (#36) |
| FN-02 | Gabarito, explicação e conteúdo de questão nunca viram **fato do aluno** na memória longa. | Conversa (Tutor) para memória longa | Regra do prompt de extração e filtro; melhor esforço, sem garantia estrutural | RF-18, INV-45 | Fake do `LongMemory` só cobre o escopo por `user_id` (#30); um cenário do eval (#36) pode cobrir o filtro de gabarito; não há teste estrutural |
| FN-03 | A decisão de correção, a seleção de questões e a nota **nunca** são produzidas pelo Tutor nem pela Integração. Do lado da conversa só vai a seleção do aluno (`selected`); `correct`, nota e questões voltam do Estudo. | Conversa e Integração para Estudo | `AnswerRequest` carrega só `question_id` e `selected`; `correct` vem só de `grade` | RC-04, RF-06, INV-14 | Teste do endpoint com `grade` espionada (#20) |
| FN-04 | O `user_id` das chamadas ao Estudo vem do **sistema**, nunca do texto da conversa nem de um valor emitido pelo modelo. | Conversa, Integração e Estudo | Sobrescrita do valor emitido pelo modelo num único ponto, o nó de guarda da Conversa; a Integração só valida presença e formato (D-27, ADR-0013). **Origem do valor:** sem autenticação (RC-07), o "sistema" é o `user_id` do corpo do `POST /chat`, vindo do campo da tela (RF-19), que o navegador controla. A regra protege contra um valor emitido pelo LLM, **não** contra quem digitar o id de outro aluno (nem em `GET /progress/{user_id}`): risco aceito até a autenticação (EXT-04, #55; D-10). O id devolvido no cadastro é lido pelo código do resultado da tool, nunca do texto do LLM (D-01). O `submit` leva o `user_id` na rota e o Estudo responde 404 se o simulado não for do aluno (D-10): isso impede mandar simulado alheio por erro ou pelo LLM, mas **não** impede quem digita o id de outro aluno. | RNF-05, INV-46, QA-06 | Teste com LLM fake (#33, #35) |
| FN-05 | Stack trace, URL interna, credencial, header e detalhe de banco nunca atravessam: nem para o LLM, nem para o navegador. | Estudo, Integração, Conversa e Apresentação | **Estudo:** erro 404, 409 ou 422 com mensagem legível. **Integração:** `dict` de erro sem URL. **Conversa:** 422, 503 e 502 sem detalhes. **Apresentação:** bundle sem URLs internas. | RNF-04, RNF-07, RF-13, RF-14 | Teste por endpoint (RNF-04); revisão do bundle (RNF-07, #39) |
| FN-06 | O navegador só alcança a Apresentação (`api/chat` e `api/progress`). Nenhum contexto lê o banco de outro. A Conversa não chama o Estudo diretamente: o progresso também passa pela Integração, pela tool `get_progress` (D-20, ADR-0012, aceito por delegação em 2026-11-25). | Navegador, Conversa e dados | Rotas de proxy no servidor do Next; propriedade dos dados (PD-14), com bancos e usuários separados por serviço na mesma instância (D-21) | RNF-07, PD-14 | Revisão do bundle (#39); threat model (#9) |
| FN-07 | O Estudo não conhece conversa: `thread_id`, mensagem, `tools_used`, memória, tool e LLM não entram em schema, tabela ou regra do Estudo. **Proposta:** consequência de o Estudo ser upstream de todos. | Conversa e Integração para Estudo | Modelo do Estudo sem esses conceitos; domínio sem dependências externas | RNF-15, RNF-22, INV-41 | Fitness function da camada `domain` sem dependências externas (INV-41, #24); a ausência de `thread_id`, `tools_used`, memória, tool e LLM nos schemas e nas tabelas do Estudo não tem teste previsto: fica na revisão dos schemas (#14) e do modelo (#13) |
| FN-08 | A nota estimada nunca sai sem o **aviso de estimativa**, e o painel exibe o aviso quando mostrar nota de simulado. | Estudo para Apresentação | `MockExamResult` sempre com o aviso; painel com o texto (RF-20) | RC-03, RN-03, INV-32, PO-08 | Testes de schema e de `submit` (#14, #21); painel (#41) |
| FN-09 | Conteúdo vindo do aluno, do LLM ou de uma tool é **dado, não instrução**; o texto do Tutor aparece no navegador como texto inerte (HTML e `<script>` não executam). | Integração para Conversa; Conversa para Apresentação | Prompt que trata conteúdo como dado; renderização sem `dangerouslySetInnerHTML` | RNF-04, RNF-05, QA-06, QA-17 | #33, #40, #42; threat model (#9) |
| FN-10 | O dado cadastral do aluno (nome, nível, data da prova) vem do Estudo; a memória longa é só pista. Se o aluno citar outra data, o Tutor informa a cadastrada. | Estudo para Conversa | O Tutor consulta `get_user_profile` e segue uma regra de prompt (RF-16, #33); o Mem0 pode guardar a data como fato (ADR-0004, aceito), sem prevalecer | D-15 (decidida em 2026-11-23), RF-16, RF-18 | Eval (#36); revisão do prompt (#33) |

Dez regras de fronteira. As regras FN-01, FN-03, FN-07 e FN-10 sustentam o argumento de que o Estudo é a fonte única da verdade; a FN-04 depende da autenticação (EXT-04), indicada na coluna "Quem garante"; o ponto de sobrescrita do `user_id` (D-27) e o isolamento das credenciais (D-21) foram decididos por delegação em 2026-11-25.

**O que atravessa e quando** (o contrário das regras acima): antes da resposta, só a `QuestionPublic` (e o `MockExamPublic`, que carrega questões públicas) sai do Estudo; depois da resposta, `AnswerResult` completo; depois da submissão, `MockExamResult` (com o feedback por questão: D-13, decidida em 2026-11-23). Os dois pontos em que dados cruzam do Estudo para a Conversa são `QuestaoApresentada` (EV-05) e `RespostaCorrigida` (EV-07), como apontado na [seção 10 do Event Storming](event-storming.md#10-eventos-pivotais-indícios-de-fronteira).

## 7. Mesma palavra, contextos diferentes

| ID | Termo | Significado em cada contexto | Como se traduz na fronteira |
|---|---|---|---|
| TM-01 | **Memória** | **Estudo:** não tem memória; guarda o histórico de estudo (tentativas e estados de revisão), que é a fonte da verdade. **Conversa:** memória curta (Redis, por `thread_id`, com janela e TTL) e memória longa (Mem0, fatos do aluno, por `user_id`), melhor esforço. **Integração:** nenhuma (PD-15). **Apresentação:** nenhuma; guarda só `user_id` e `thread_id` no navegador. | Nada de memória cruza para o Estudo. A memória longa não é fonte de dado de estudo; o que fazer quando ela divergir do Estudo é a D-15 (caso da data da prova). |
| TM-02 | **Progresso** | **Estudo:** modelo de leitura derivado das tentativas (`ProgressOut`, RM-05), sem registro (PD-04). **Conversa:** dado repassado: o Tutor o usa para sugerir estudo e o `GET /progress/{user_id}` o entrega ao painel; não o recalcula. **Integração:** devolve o `ProgressOut` sem reescrever campos. **Apresentação:** o painel de progresso. | O formato é o do Estudo e atravessa Integração e Conversa sem tradução (RL-01 conformista). Mudar `ProgressOut` (por exemplo, pela D-19) afeta os quatro contextos. |
| TM-03 | **Histórico** | **Estudo:** histórico de estudo (as tentativas, imutáveis: PD-05). **Conversa:** histórico da conversa (memória curta, `GET /history/{thread_id}`). **Integração e Apresentação:** não possuem. | Os dois nunca se misturam: `/history` não traz tentativas, e o Estudo não expõe a lista de tentativas. Sempre qualificar (glossário, seção 8). |
| TM-04 | **Aluno** (`user_id`) | **Estudo:** o agregado `User` (AG-01), com nome, nível e data da prova; só ele emite o id. **Conversa:** chave de escopo (memória longa, `user_id` do Langfuse, entrada do `/chat`), não um agregado. **Integração:** parâmetro das tools, injetado pelo sistema (FN-04). **Apresentação:** campo da tela, persistido no navegador (RF-19). | O mesmo valor atravessa os quatro contextos como identificador **opaco**; só o Estudo lhe dá significado. Como o id emitido no cadastro chega ao campo da tela é a D-01. |
| TM-05 | **Questão apresentada** | **Estudo:** `QuestaoApresentada` (EV-05): a Study API entrega uma questão pública ao Tutor; no estudo avulso, a entrega cria ou renova o registro de questão servida (PD-03 ajustada, D-26). **Conversa:** o Tutor reproduz a questão exatamente como veio da tool, numa mensagem (RF-16). **Integração:** passagem do `dict` com `QuestionPublic`. **Apresentação:** o texto aparece na tela como mensagem do Tutor. | Só a `QuestionPublic` cruza; o que o aluno vê é o texto do Tutor. "Apresentada" no Estudo significa "entregue ao Tutor", não "vista pelo aluno" (relaciona-se com a D-03). |
| TM-06 | **Sessão** | **Estudo:** não existe (nem como entidade). **Conversa:** a sessão de estudo é uma conversa (`thread_id`); no Langfuse, `session_id` é o `thread_id`. **Apresentação:** "nova conversa" começa outro `thread_id`. **Integração:** não possui. | Conversa para Langfuse: `thread_id` vira `session_id`. O Estudo nunca vê sessão. |
| TM-07 | **Conversa** e **Chat** | **Conversa:** troca de mensagens identificada por `thread_id` (o conteúdo). **Apresentação:** o chat é a interface. **Estudo e Integração:** não possuem. | `POST /chat` leva o `thread_id`; a Apresentação o mantém entre as mensagens. |
| TM-08 | **Resposta** (do aluno) | **Estudo:** `selected`, as chaves das alternativas, e `AnswerResult`. **Conversa:** o texto livre do aluno ("a segunda") e o `reply` do Tutor. **Integração:** o argumento `selected` (lista de strings) de `submit_answer`. **Apresentação:** a mensagem digitada. | O Tutor mapeia o texto livre em chaves e ninguém confere (HS-13; [requisitos, 9.3](../requisitos.md#93-encaminhamentos-para-outras-issues), #36 e #37). É a tradução menos confiável do mapa e fica na Conversa; a Integração só valida o formato. |
| TM-09 | **Erro** | **Estudo:** HTTP 404, 409 ou 422 com mensagem legível, sem detalhes internos (RF-13). **Integração:** `dict` `{ok: false, error, message, status}`, com mensagem em pt-BR para o LLM. **Conversa:** o Tutor explica a falha ao aluno em pt-BR (PO-10, QA-01) e tem erros próprios (422, 503, 502). **Apresentação:** estados de erro da tela, inclusive "agent-api fora do ar". | A Integração converte status e exceções em `dict` ([seção 7.1](#71-o-que-a-camada-anticorrupção-traduz)); a Conversa converte o `dict` em mensagem; a Apresentação, em estado de tela. |
| TM-10 | **Data da prova** | **Estudo:** atributo `exam_date` do Aluno (opcional), base de `days_to_exam`. **Integração:** argumento de `create_user` e de `update_user` (alterável desde a D-47) e campo do perfil. **Conversa:** pode existir como fato da memória longa ("minha prova é dia 20"). **Apresentação:** a contagem regressiva, derivada dos dias até a prova do progresso. | Nenhuma tradução automática: o mesmo dado pode ter **duas fontes** (Estudo e memória longa). O Estudo é a fonte única da verdade (issue #4); o Estudo prevalece e o Tutor informa a data cadastrada (FN-10, D-15 decidida em 2026-11-23). |

Dez termos. O glossário já qualifica "histórico", "sessão", "memória" e "resposta" em sua [seção 8](glossario.md#8-termos-ambíguos); esta tabela acrescenta **o que cada contexto entende** e **como o sentido é traduzido ao cruzar a fronteira**. Esta tabela atende a D-17.

### 7.1 O que a camada anticorrupção traduz

| O que traduz | Lado da conversa (MCP) | Lado do estudo (HTTP) | Observação |
|---|---|---|---|
| Protocolo | chamada de tool MCP (streamable-http) | requisição HTTP/JSON, um método do client por endpoint | F2-01, F2-02 |
| Identidade | `user_id` da chamada | id na rota do endpoint | FN-04; a tática de injeção está em aberto |
| Erros | `dict` `{ok: false, error, message, status}` em pt-BR | 404, 409, 422, 5xx, timeout e conexão recusada | Os valores de `error` e o `status` nos casos sem resposta HTTP (timeout, conexão recusada) são definidos em F2-01 (#26) |
| Resiliência | a tool devolve um resultado, nunca uma exceção | timeout curto e retry só em método seguro (GET) ou idempotente | P-03 (premissa): 1,5 s por tentativa e 1 retry, com exceção explícita para `POST /users/{id}/questions/next` (só leitura) |
| Linguagem para o LLM | descrições das tools ("use SEMPRE... NUNCA invente...") e aviso de estimativa | (o Estudo não conhece tools) | O texto é parte do contrato de segurança (ADR-0001, #7) |
| Validação de argumentos | `n` entre 1 e 10, `selected` como lista de strings | (o Estudo valida de novo, 422) | F2-02 |
| **Não traduz:** o sucesso | a saída é o `dict` do client | o JSON do Estudo | **Observação:** a ACL é fina no caminho feliz (salvo se a #28 decidir filtrar os campos proibidos: item 7 da seção 10). O vocabulário do Estudo chega ao Tutor como é; se mudar, a tool, o prompt e os testes de contrato (#28) mudam juntos. |

## 8. Mapeamento dos serviços do docker-compose

Critério de aceite: cada serviço do compose está mapeado a um contexto. Os sete serviços são os previstos no ROADMAP (Fase 6) e na issue #44.

| Serviço | Tipo | Contexto | Porta | Papel e justificativa |
|---|---|---|---|---|
| `study-api` | Contexto | BC-01 Estudo | 8001 | Implementa o contexto |
| `agent-api` | Contexto | BC-02 Conversa | 8000 | Implementa o contexto |
| `mcp-server` | Contexto | BC-03 Integração | 8002 | Implementa o contexto (camada anticorrupção) |
| `frontend` | Contexto | BC-04 Apresentação | 3000 | Implementa o contexto |
| `postgres` | Suporte (dados) | Usado pelo Estudo (banco da aplicação: questões, tentativas, simulados) e pela Conversa (vetores do Mem0); o Langfuse usa um banco separado | a definir na #44 | Instância de infraestrutura compartilhada, **sem modelo compartilhado**: cada contexto acessa só o que é seu (PD-14), com bancos e usuários separados: `study` (`study_app`), `memory` (`memory_app`) e `langfuse` (`langfuse_app`) (D-21), criados por `infra/postgres-init/` (#43, [ADR-0020](../adr/0020-init-do-postgres-por-script-shell-idempotente.md)). |
| `redis` | Suporte (dados) | Usado pela Conversa (memória curta, AG-06) | a definir na #44 | Acessado só pela porta `ShortMemory` |
| `langfuse` | Suporte (observabilidade) | Usado pela Conversa; é o sistema externo EX-02, hospedado no compose | a definir na #44 (a 3000 é do frontend, RC-06) | Recebe os traces; opcional (RNF-08) |

Sete serviços: quatro implementam contextos e três são infraestrutura de suporte, sem linguagem nem modelo de domínio próprios; por isso não são contextos. Fica fora deste documento a ordem de subida e os healthchecks (#44) e a visão de implantação (#47).

## 9. Justificativa: serviços separados e quando um monólito modular bastaria

Insumo para o ADR-0005 da #7 ("Serviços separados com contextos delimitados (vs. monólito modular)"). **Este documento não é o ADR**: a decisão, as alternativas formais e o status são da #7.

### 9.1 Forças a favor de serviços separados

| # | Força | Base |
|---|---|---|
| 1 | **Isolamento estrutural do gabarito.** Só o processo do Estudo enxerga `correct_keys`; o processo do Tutor, exposto a prompt injection, não os tem. (Credenciais separadas por banco: D-21, decidida por delegação em 2026-11-25.) | RNF-01, RNF-05, T-01 |
| 2 | **Determinismo x não determinismo.** O Estudo é puro e testável sem I/O; a Conversa depende de LLM, Redis e Mem0. Cada serviço tem testes herméticos com fakes. | RNF-15, RNF-17 |
| 3 | **Falhas e degradação independentes.** Mem0 e Langfuse opcionais, Study API fora do ar com mensagem clara, MCP subindo depois, cada serviço reiniciando sozinho. | RNF-08, RNF-09, RNF-10, RNF-26, QA-01, QA-04 |
| 4 | **Orçamentos de desempenho diferentes.** O Estudo responde em p95 < 300 ms sem LLM; o chat tem orçamento de até 20 s dominado pelo LLM. | RNF-13, RNF-14 |
| 5 | **MCP decidido.** O protocolo exige um servidor de tools; a troca de qualquer item da stack exige ADR. | RC-01, ADR-0002 (#7) |
| 6 | **Pilhas e ciclos de vida diferentes.** Python com SQL, LangGraph com LLM, Next.js com TypeScript. | RC-01 |
| 7 | **As transações não cruzam a fronteira.** `Attempt`, `ReviewState` e `MockExam` ficam todos no Estudo, então separar serviços não obriga a consistência distribuída. | NM-01, NM-02, RNF-06 |
| 8 | **Objetivo de portfólio.** O produto deve ser explicável em entrevista, com as decisões de arquitetura visíveis (inclui DDD com fronteiras explícitas). | Especificação do produto, RNF-27 |

### 9.2 Custos

| # | Custo (consequência negativa) | Base |
|---|---|---|
| 1 | Sete serviços no compose para subir, observar e manter, com healthchecks e ordem de inicialização. | RNF-20, #44 |
| 2 | Um salto de rede a mais por turno (Conversa, Integração, Estudo); a segurança prevalece sobre a latência. | T-01, RNF-14 (cada ida e volta de tool até 0,5 s) |
| 3 | Falhas distribuídas a tratar: timeouts, retries, tradução de erros e tools ainda não carregadas. | F2-01, RNF-09, RNF-10 |
| 4 | **Contratos duplicados:** o mesmo vocabulário (`QuestionPublic`, `ProgressOut`, `ChatResponse`) é escrito em até quatro lugares; risco de divergência. Mitigação: os nomes vêm do glossário, e os testes de contrato (#14, #28) pegam a deriva. | PD-14 (sem código compartilhado) |
| 5 | Operar quatro serviços e três de suporte com equipe de uma pessoa: custo desproporcional ao tamanho do domínio. | PD-16, issue #5 |

### 9.3 Quando um monólito modular bastaria

Um monólito modular (um deploy do lado Python, com os contextos como pacotes e as fronteiras protegidas por regra de dependência) bastaria **se**:

- o objetivo fosse só entregar a funcionalidade, e não demonstrar a separação de contextos;
- a execução local num processo único atendesse ao produto (RNF-26: MVP local, sem alta disponibilidade, que é Won't);
- o isolamento do gabarito pudesse ser garantido por fronteira de código (fitness function de dependência, como a INV-41) e por permissão de banco com a mesma força do isolamento por processo;
- o protocolo MCP não fosse exigido (hoje é a RC-01), de modo que o Tutor chamasse o Estudo por uma porta dentro do mesmo processo;
- não houvesse necessidade de escala nem de implantação independentes (a evolução para a AWS é só desenho, F8-02, #50).

O frontend continuaria separado em qualquer cenário (Next.js, TypeScript e RNF-07).

**O que se manteria num monólito modular:** as mesmas fronteiras (pacotes `estudo` e `conversa`), o mesmo modelo publicado como interface interna, a ACL como adaptador entre os dois e as mesmas regras de fronteira FN-01 a FN-09. Mudaria o meio (chamada de função em vez de HTTP e MCP), não a linguagem de cada contexto.

### 9.4 Avaliação por fronteira (proposta)

| Fronteira | Justificativa para processos separados | Por quê | Se fosse o mesmo deploy |
|---|---|---|---|
| Estudo x Conversa (e Integração) | **Forte** | Isolamento do gabarito, determinismo, falhas independentes (forças 1 a 4 e 7) | Perde-se o isolamento por processo, a compensar com regra de dependência e permissão de banco |
| Conversa x Integração | **Fraca do ponto de vista de domínio** | A ACL poderia ser um adaptador dentro da Conversa. O que sustenta o processo separado é a decisão pelo MCP (RC-01, ADR-0002) e o início independente (RNF-10) | A ACL vira um adaptador interno; some o salto MCP |
| Conversa x Apresentação | **Média** | Pilha diferente (Next.js) e exposição mínima (RNF-07); é separação de tecnologia, não de domínio | Inviável como mesmo processo (linguagens diferentes) |

### 9.5 Alternativas a registrar no ADR-0005

Sem decidir: **A.** serviços separados, um por contexto (ROADMAP e especificação); **B.** monólito modular no lado Python mais o frontend; **C.** variante intermediária: study-api isolada e um único serviço que reúne Conversa e Integração (a ACL como parte interna desse serviço), mantendo o isolamento Estudo x Conversa com um serviço a menos. O ADR deve registrar consequências negativas reais (critério da #7).

## 10. Pendências e observações

1. **ROADMAP x issue #4.** O [ROADMAP](../../ROADMAP.md) lista **três** contextos (Estudo, Conversa e Integração); a issue #4 acrescenta a **Apresentação**. Este documento segue a issue. O ROADMAP **não foi alterado** (fora do escopo); a correção é do responsável.
2. **Apresentação como contexto.** Ela não tem modelo de domínio próprio, nem agregados, eventos ou invariantes (PD-15): é só consumidora. Foi mantida como contexto por decisão da issue #4. Na prática, é um downstream puro e conformista (RL-01).
3. **Coerência com o C4 (#6).** O critério de aceite de que o context map é coerente com o C4 só pode ser verificado quando o HLD existir; a #6 deve conferir contra a tabela abaixo. Os nomes dos contêineres são os dos serviços do compose (seção 8).

   | Seta esperada no C4 nível 2 | Protocolo | Relacionamento |
   |---|---|---|
   | frontend para agent-api | HTTP, pelas rotas `api/chat` e `api/progress` | RL-01 |
   | agent-api para mcp-server | MCP streamable-http, inclusive o progresso (`get_progress`, ADR-0012) | RL-02 |
   | mcp-server para study-api | HTTP/JSON | RL-03 |
   | agent-api para o provedor do LLM | API do provedor do LLM (D-25) | RL-05 |
   | agent-api para langfuse | SDK do Langfuse, só com chaves | RL-06 |
   | study-api para postgres | SQL | (suporte) |
   | agent-api para redis | Redis | (suporte) |
   | agent-api para postgres | SQL (pgvector, pelo Mem0) | (suporte) |

4. **Estilo interno de cada contexto:** definido na #5 em [estilo-arquitetural.md](../arquitetura/estilo-arquitetural.md) (Clean/Hexagonal nos quatro serviços, decisão de quem responde pelo projeto de 2026-11-23; ADR-0008 aceito; camadas decididas por delegação na D-38 e confirmadas por quem responde pelo projeto em 2026-11-25).
5. **O que ficou para outras issues, sem invadir:** HLD e C4 (#6), ADRs (#7), threat model (#9) e DAS (#10). Esta issue antecipa referências a elas.
6. **Defasagens encontradas sem corrigir** (fora do escopo): (a) o ROADMAP lista três contextos (item 1); (b) o modelo de leitura RM-06 ([event-storming.md](event-storming.md#7-modelos-de-leitura)) indica o frontend como consumidor do histórico da conversa, mas o RNF-07 limita o navegador às rotas `api/chat` e `api/progress` (registrado como D-22); (c) as fontes divergiam sobre o caminho do progresso até a Conversa (D-20, decidida em 2026-11-23: pela tool `get_progress`).
7. **Defesa em profundidade na Integração (decisão da #28).** A issue #28 pede decidir e documentar se a tool `next_questions` filtra os campos proibidos mesmo que a Study API os envie por engano. Em aberto: se a resposta for sim, a saída deixa de ser exatamente o `dict` do client (F2-02, #27) e o RNF-01 ganha uma segunda camada de proteção. A decisão fica a registrar na #28.

## 11. Impacto nas perguntas em aberto

Esta seção foi escrita antes das decisões de 2026-11-23 de quem responde pelo projeto (D-01, D-02, D-10, D-13 em parte, D-15, D-16, D-17, D-19 e D-20 já foram decididas: ver [duvidas-em-aberto.md](duvidas-em-aberto.md#1-perguntas-em-aberto)); as opções abaixo ficam como registro do que a fronteira muda. A tabela mostra onde a **fronteira de contexto** muda a pergunta e as opções **por contexto**, para quem responde pelo projeto decidir. Em 2026-11-25 as demais, inclusive D-21 e D-22, foram decididas pelo Tech Lead por delegação e aprovadas por quem responde pelo projeto. D-20, D-21 e D-22 são perguntas **novas** desta issue, registradas em [duvidas-em-aberto.md](duvidas-em-aberto.md#1-perguntas-em-aberto).

| ID | Contextos tocados | O que a fronteira muda | Opções por contexto (sem decidir) |
|---|---|---|---|
| D-01 | Estudo, Conversa, Apresentação | O id nasce no Estudo (`POST /users`), mas o campo de `user_id` fica na Apresentação e o `/chat` o exige na entrada. Qualquer solução altera o contrato entre Conversa e Apresentação (CT-03 ou CT-04). | **Estudo:** continua o único que emite o id. **Conversa:** devolve o id no corpo do `/chat` (campo novo em CT-03). **Apresentação:** lê o id do retorno e o grava no campo, ou o aluno o digita (situação atual do RF-19). |
| D-02 | Estudo, Integração | Alterar nome, nível ou data da prova é um comando novo do Estudo, com endpoint novo (CT-01) e, se for por conversa, uma tool nova (CT-02), o que muda o RF-14 ("9 tools"). Também reabre a D-15. | **Estudo:** (a) sem alteração no MVP; (b) comando, endpoint e evento novos. **Integração:** uma tool nova, só na opção (b). **Conversa:** sem mudança de contrato. |
| D-10 | Estudo, Integração, Conversa | O `submit` não leva `user_id` (CT-01), e sem autenticação o `user_id` de `POST /chat` e de `GET /progress/{user_id}` vem do campo da tela e não prova quem é o aluno (FN-04). Quem pode garantir a posse do simulado: o Estudo, que guarda o `MockExam` e o `user_id` do dono; a Integração e a Conversa só podem fornecer o `user_id` do sistema (FN-04). | **Estudo:** passar a conferir o dono (exige `user_id` no contrato do `submit`). **Integração e Conversa:** encaminhar o `user_id` do sistema. Alternativa: risco aceito até a autenticação (RC-07, EXT-04, #55). |
| D-13 | Estudo, Integração, Apresentação | O feedback por questão na submissão define o que o `MockExamResult` carrega depois da resposta (FN-01). Um `GET /mock-exams/{id}` seria requisito novo: endpoint no CT-01, tool no CT-02 (RF-14) e uso no painel. | **Estudo:** (a) nada de novo; (b) feedback por questão no `MockExamResult`; (c) novo endpoint. **Decidido em parte (D-13):** (b), e o resultado se relê por um `GET /users/{user_id}/mock-exams/{id}` (PD-23, confirmada). **Integração:** tool nova só em (c). **Apresentação:** exibe o resultado quando existir. |
| D-15 | Estudo, Conversa | **Decidido (D-15): o Estudo prevalece (FN-10).** A data da prova tem duas fontes: `exam_date` (Estudo) e um fato da memória longa (Conversa). A issue #4 define o Estudo como fonte única da verdade; a pergunta é como a Conversa se comporta (TM-10). | **Estudo:** única fonte; o Tutor consulta `get_user_profile`. **Conversa:** (a) a extração (PO-05) não grava a data como fato; (b) a grava como dica e o Estudo prevalece na divergência. A Integração é sem estado e não concilia. |
| D-16 | Estudo, Conversa | **Decidido: manter como está (eventos só documentados; PD-02).** Se os eventos ganharem registro ou publicação, o dono do registro é o contexto do evento: Estudo (9 eventos) e Conversa (3). Publicar eventos entre contextos criaria um relacionamento novo, por linguagem publicada de eventos, hoje inexistente (PD-02: só há requisição e resposta). | **Estudo:** tabela de eventos ou log de auditoria. **Conversa:** log ou traces no Langfuse. **Entre contextos:** só se houver consumidor; hoje não há. |
| D-17 | Estudo, Conversa, Integração, Apresentação | Era a pergunta **para esta issue**: termos com sentido diferente e a tradução na fronteira. | **Atendida** pela [seção 7](#7-mesma-palavra-contextos-diferentes) (TM-01 a TM-10) e pela [seção 7.1](#71-o-que-a-camada-anticorrupção-traduz); **aprovada** por quem responde pelo projeto em 2026-11-23, com três ajustes (RL-04 retirada, contagens vigentes, D-21 e D-27 mantidas abertas). |
| D-19 | Estudo, Conversa, Apresentação | A fila de revisão sai do Estudo (`ReviewQueueOut`), mas o navegador só alcança `api/chat` e `api/progress`. A escolha muda o contrato de um ou mais contextos. | **Estudo:** o `ProgressOut` passa a incluir a lista (passa sem tradução por Conversa e Apresentação). **Conversa:** rota nova na agent-api, com o mesmo dilema do caminho da D-20. **Apresentação:** exibe só a contagem. **Decidido (D-19):** o `ProgressOut` traz a contagem mais uma prévia de até 5 itens; sem rota nova. |
| D-20 | Conversa, Integração, Estudo | Define se existe RL-04. Pela tool `get_progress`: a ACL é o único caminho, o `/progress` depende de `tools_loaded` (RNF-10) e ganha um salto. HTTP direto: a Conversa passa a depender de CT-01 e a duplicar timeouts e tradução de erros. | **Conversa:** (a) cliente MCP chamando `get_progress` fora do laço do LLM; (b) cliente HTTP próprio. **Integração:** na (a), sem mudança (a tool está prevista, RF-14). **Estudo:** na (b), ganha um segundo consumidor. **Decidido (D-20):** a opção (a), sem RL-04 (ADR-0012, aceito por delegação em 2026-11-25). |
| D-21 | Estudo, Conversa | O Mem0 usa "mesmo Postgres" (#30). Credenciais e banco compartilhados enfraquecem o isolamento do gabarito (FN-06, força 1 da seção 9.1): o processo do Tutor poderia ler a tabela `questions`. | **Estudo:** banco ou esquema próprio, com papel de acesso só da study-api. **Conversa:** banco ou esquema próprio para os vetores do Mem0, com papel próprio. **Compartilhar:** tudo no mesmo banco e papel, com isolamento só por convenção. **Decidido (D-21):** bancos e usuários separados na mesma instância. |
| D-22 | Conversa, Apresentação | O `GET /history/{thread_id}` existe (CT-03), mas não há rota de proxy prevista para ele; o RM-06 lista o frontend como consumidor. | **Conversa:** mantém o endpoint para eval e diagnóstico. **Apresentação:** (a) não recarrega o histórico da conversa; (b) ganha uma rota `api/history` (requisito novo). **Decidido (D-22):** (a); o endpoint serve ao eval e ao diagnóstico. |
| D-61 | Estudo, Integração, Conversa, Apresentação | O reporte de questão (RF-35, #80) é uma escrita nova no Estudo; o canal decide qual contrato muda. | **Integração e Conversa:** (a) tool `report_question` (CT-02 e a A1 do ADR-0013). **Apresentação:** (b) rota de proxy nova (muda o RNF-07). **Fora do produto:** (c) issue no GitHub; (d) sem registro. **Estudo:** guarda o reporte em (a) e (b). **Decidido (D-61, 2026-11-26):** (a), na issue de implementação do reporte, com o ADR novo que revê a A1 do ADR-0013. |

Sem impacto de fronteira (intra-Estudo ou transversais): D-03, D-04, D-05, D-06, D-07, D-08, D-09, D-11, D-12, D-14 e D-18. Depois das decisões de 2026-11-23, a D-03 ganha impacto de fronteira: o rascunho do simulado no Redis é da Conversa, e a Study API não lê o Redis (FN-06): a D-48 decidiu que a agent-api grava e envia o rascunho (ADR-0014).

## 12. Alterações nos documentos da #3

Mudanças mínimas, só o que a confirmação exigiu:

| Arquivo | Alteração |
|---|---|
| [event-storming.md](event-storming.md) | Coluna "Contexto candidato" passou a "Contexto", e os valores de EV-05 e EV-11 perdem a ressalva entre parênteses (a ressalva está nas TM-02 e TM-05); parágrafos que tratavam o contexto como candidato (seção 1, introdução do catálogo, nota sobre EV-03 e seção 10) apontam para este documento; o Propósito (linha 3) ganhou um link para este documento; o título da seção 10 passou a "Eventos pivotais (indícios de fronteira)" |
| [agregados-e-invariantes.md](agregados-e-invariantes.md) | Coluna "Contexto candidato (a confirmar na #4)" passou a "Contexto (confirmado na #4)"; a nota de AG-06 e AG-07 registra a proposta da Conversa sem agregado de domínio |
| [glossario.md](glossario.md) | Linhas **Study API** e **mcp-server** com o contexto confirmado; a linha "Contextos candidatos" virou **Contexto delimitado**; três termos novos na seção 7 (**Mapa de contexto**, **Camada anticorrupção (ACL)**, **Modelo publicado**); regra de "Memória" aponta para a TM-01 |
| [storytelling.md](storytelling.md) | Duas frases que tratavam os contextos como candidatos apontam para este documento |
| [duvidas-em-aberto.md](duvidas-em-aberto.md) | PD-07 atualizada; novas premissas PD-14 a PD-16 e perguntas D-20 a D-22; D-10 ampliada ao `user_id` de `POST /chat` e de `GET /progress/{user_id}`; D-17 marcada como atendida; contagens e mapa pergunta-issue atualizados |
| [README.md](README.md) | Índice, nota sobre os contextos, ordem de leitura e rótulos de apoio |

## 13. Critérios de aceite da issue #4

| Critério | Onde está |
|---|---|
| Contextos e responsabilidades (Estudo, Conversa, Integração, Apresentação) | [seção 3](#3-os-contextos) |
| Context Map em Mermaid com tipos de relacionamento e direção das dependências | [seção 4](#4-context-map) |
| Modelo publicado de cada contexto e o que nunca atravessa | [seção 5](#5-modelo-publicado-contratos) e [seção 6](#6-o-que-nunca-atravessa-a-fronteira) |
| Mesma palavra em contextos diferentes e a tradução | [seção 7](#7-mesma-palavra-contextos-diferentes) |
| Justificativa de serviços separados e quando um monólito modular bastaria | [seção 9](#9-justificativa-serviços-separados-e-quando-um-monólito-modular-bastaria) |
| Cada serviço do compose mapeado a um contexto | [seção 8](#8-mapeamento-dos-serviços-do-docker-compose) |
| Context map coerente com o C4 da #6 | Pronto para citação na [seção 10](#10-pendências-e-observações), item 3; a verificação final é da #6 |

Contagens vigentes (depois das decisões de 2026-11-23 e de 2026-11-25): 4 contextos; 5 relacionamentos (3 entre contextos e 2 externos); 4 modelos publicados; 10 regras de fronteira; 10 termos com sentido diferente; 7 serviços do compose (4 contextos e 3 de suporte); 7 agregados, 13 eventos, 12 comandos e 75 invariantes, cada um em exatamente um contexto (Estudo: 10 eventos, 9 comandos e 66 invariantes; Conversa: 3, 3 e 9); 30 requisitos não funcionais com contexto principal (5 do Estudo, 9 da Conversa, 1 da Integração, 1 da Apresentação e 14 transversais, conforme a tabela da seção 3.6). As perguntas e as premissas são contadas em [duvidas-em-aberto.md](duvidas-em-aberto.md).
