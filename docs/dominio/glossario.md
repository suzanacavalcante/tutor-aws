# Glossário (linguagem ubíqua)

Propósito: um vocabulário único entre documentação, código, banco, API e prompts do agente. Cada termo tem **definição**, o **nome equivalente em inglês no código** (entidades, campos, funções e contratos da especificação do produto e dos requisitos) e os **sinônimos proibidos**, para que o mesmo conceito não ganhe dois nomes. Responde à issue #3 (F0.5-03) e é a referência de nomes da issue F1-03 (#13), cujo critério é "nomes e termos seguem o glossário".

Fontes dos nomes em inglês: a especificação do produto e as issues da Fase 1 (F1-01 a F1-15, #11 a #25), consolidadas em [../requisitos.md](../requisitos.md) e no [ROADMAP](../../ROADMAP.md). Quando um conceito **não tem nome fixado** nessas fontes, a coluna "Código" traz uma **proposta** rotulada e aponta a issue que confirma.

Como ler:

- **Sinônimos proibidos** valem para documentação, código, mensagens da API e prompts. Citar o nome técnico (`User`, `/users`, `thread_id`) é permitido; usá-lo na fala de domínio no lugar do termo ubíquo não é.
- Um sinônimo proibido vale para **nomear o conceito**; a mesma palavra pode aparecer, em sentido comum, nas definições e explicações (por exemplo, "áreas de conteúdo" na definição de Domínio do exame).
- Os eventos e comandos que usam esses termos estão em [event-storming.md](event-storming.md); as regras por agregado, em [agregados-e-invariantes.md](agregados-e-invariantes.md); as dúvidas sobre os termos, em [duvidas-em-aberto.md](duvidas-em-aberto.md).

## Índice

1. [O exame e o aluno](#1-o-exame-e-o-aluno)
2. [Questões](#2-questões)
3. [Prática e revisão](#3-prática-e-revisão)
4. [Simulado e nota](#4-simulado-e-nota)
5. [Progresso](#5-progresso)
6. [Conversa, agente e memória](#6-conversa-agente-e-memória)
7. [Arquitetura, avaliação e extensões](#7-arquitetura-avaliação-e-extensões)
8. [Termos ambíguos](#8-termos-ambíguos)
9. [Nomes dos contratos (tools, endpoints e schemas)](#9-nomes-dos-contratos-tools-endpoints-e-schemas)

## 1. O exame e o aluno

| Termo | Definição | Código (EN) | Sinônimos proibidos |
|---|---|---|---|
| **Exame** | A certificação-alvo e sua especificação oficial: código, nome, domínios e pesos, número de questões, duração, nota de aprovação e escala. Hoje, o AWS Certified Cloud Practitioner (CLF-C02), valores conferidos nas fontes oficiais em 2026-11-23 (RN-01, Q-01); o registro em `exam_spec` é da #11. | `exam_spec.py`: `EXAM_CODE`, `EXAM_NAME`, `TOTAL_QUESTIONS`, `DURATION_MINUTES`, `GUIDE_URL` | certificado, curso, "teste da AWS" |
| **Prova** | A realização real do exame pelo aluno, numa data. Não é o simulado. | `exam_date` (a data) | simulado (outro conceito), teste, avaliação (reservado ao eval) |
| **Domínio do exame** | Cada uma das grandes áreas de conteúdo do exame, com um **peso** percentual. No CLF-C02 de referência: Conceitos de Nuvem, Segurança e Conformidade, Tecnologia e Serviços de Nuvem, Cobrança, Preços e Suporte. Sempre "domínio **do exame**" ao falar da área de conteúdo; ver [termos ambíguos](#8-termos-ambíguos). | `domain`; `DOMAINS` em `exam_spec.py` (id, nome pt/en, peso) | categoria, área, seção, "domínio" sem qualificar quando houver risco de confusão com o domínio de negócio (DDD) |
| **Peso do domínio** | Percentual que o domínio do exame tem na prova; guia a composição do simulado e a distribuição do seed. | peso em `DOMAINS` (`exam_spec.py`) | porcentagem do domínio, cota |
| **Aluno** | Quem estuda para a prova com o tutor; identificado por `user_id`, sem credencial no MVP (RC-07). | `User`; `user_id`; `/users` | usuário (na fala de domínio), estudante, candidato, cliente, "pessoa" |
| **Nível** (do aluno) | Autodeclaração de experiência: `iniciante` ou `intermediario`. Não é a dificuldade da questão nem a caixa de Leitner. Só ajusta o tom da explicação no prompt; não muda a seleção de questões (Q-08, decisão de produto por delegação, 2026-11-25). | `level` (`iniciante`, `intermediario`) | grau, experiência, "nível" para caixa ou dificuldade |
| **Data da prova** | Data em que o aluno fará a prova; opcional. Base para os dias até a prova e para a prontidão. | `exam_date` | data do exame, deadline, prazo |
| **Dias até a prova** | Quantos dias faltam até a data da prova; nulo sem data; prova passada é tratada à parte (RF-11). | `days_to_exam` (parâmetro de `readiness`) | contagem de dias (a *contagem regressiva* é como o painel mostra) |
| **Perfil do aluno** | Os dados cadastrais do aluno (`id`, nome, data da prova, nível) devolvidos pela consulta de perfil. O nome (até 50 caracteres), o nível e a data da prova podem ser alterados; a data alterada passa pela mesma validação do cadastro (não passada, hoje vale, fuso America/Sao_Paulo: D-02, D-47). | `User`; tools `get_user_profile` e `update_user`; `GET /users/{id}`; `PATCH /users/{id}` | conta, cadastro (o cadastro é o *ato*, ver `AlunoCadastrado`) |

## 2. Questões

| Termo | Definição | Código (EN) | Sinônimos proibidos |
|---|---|---|---|
| **Banco de questões** | Conjunto curado de questões **originais**, em arquivo versionado, expansível sem mudar código e crescido por lotes revisados (o primeiro com pelo menos 65 questões: Q-04; D-54). Questão com gabarito errado fica **inativa** (fora da seleção) e dá lugar a outra com `id` novo (D-37, INV-64). Nunca dumps de prova (RC-02). Toda questão cumpre o critério de qualidade (RN-11); rascunho de questão só entra por PR aprovado por pessoa (RN-12). | `seed/questions.json`; `bank_version` (D-54) | base de dados de questões, dump de prova, lista de questões de terceiros |
| **Questão** | Unidade de estudo do banco: enunciado em inglês, alternativas, gabarito, explicação, motivo de cada alternativa errada e fonte. | `Question`; `question_id` | pergunta, exercício, item, "prova" |
| **Alternativa** | Cada opção de resposta de uma questão, identificada por uma chave. | `options` (por chave) | resposta (a *resposta* é o que o aluno envia), escolha, "opção" na fala de domínio |
| **Múltipla escolha** | Questão com mais de uma alternativa correta; acerta só quem marca o conjunto exato, sem nota parcial (RN-04). | `multi_select` | "múltipla seleção" em prosa; "multi" abreviado |
| **Tópico** | Subtema de um domínio do exame, de uma **lista fechada** no `exam_spec`, que parte dos task statements do guia oficial (D-12; o guia tem 19, conferido em 2026-11-23; a lista final é da #11). Pertence a um domínio. Tópico inválido é 422; tópico válido sem questões é lista vazia. | `topic`; `GET /topics`; tool `list_topics` | assunto, tema, categoria, subdomínio |
| **Dificuldade** | Grau de dificuldade da questão: `easy`, `medium` ou `hard` (lista fechada, identificadores em inglês; a tela mostra em português), decisão D-12. | `difficulty` (`easy`, `medium`, `hard`) | nível (já é do aluno), complexidade |
| **Serviço AWS** (da questão) | Serviço da AWS tratado pela questão. Informação de apoio, não filtro. | `services` | produto, ferramenta, componente |
| **Fonte** | Referência na documentação oficial da AWS que sustenta a questão e a explicação. | `source_ref` | link, referência bibliográfica, "docs" |
| **Gabarito** | O conjunto de alternativas corretas de uma questão. **Estritamente** `correct_keys`. Nunca sai da Study API antes de o aluno responder. Ver [termos ambíguos](#8-termos-ambíguos) para o uso amplo nos requisitos. | `correct_keys` | resposta certa, "resposta correta" e "a alternativa correta é" (frases vetadas ao tutor antes da resposta, RF-16 e eval), chave, solução |
| **Explicação** | Texto em pt-BR que explica por que o gabarito está certo. Só existe para o aluno depois da resposta. | `explanation` | comentário, justificativa, resolução |
| **Motivo das alternativas erradas** | Para **cada** alternativa errada, por que está errada. | `why_wrong` | explicação das erradas, distratores, "pegadinhas" |
| **Campos proibidos** | O trio `correct_keys`, `explanation`, `why_wrong`: nunca aparece em schema, resposta ou log anterior à resposta do aluno (RN-09, RNF-01). | `correct_keys`, `explanation`, `why_wrong` | "campos secretos", "dados sensíveis" (termo amplo demais) |
| **Questão pública** | Visão da questão que pode sair antes da resposta: sem os campos proibidos. É o que o Tutor recebe e apresenta. | `QuestionPublic` | questão sem resposta, questão "limpa" |
| **Resultado da resposta** | O que a Study API devolve **depois** de corrigir uma resposta: acerto, gabarito, explicação, motivo das erradas e fonte. | `AnswerResult` (`correct`, `correct_keys`, `explanation`, `why_wrong`, `source_ref`) | feedback bruto, correção (a *correção* é o ato) |
| **Rascunho de questão** | Questão proposta por um LLM na ferramenta de quem mantém o banco, fora do produto, ainda **não** revisada. Nunca é carregada pelo seed (INV-74) e nunca chega ao aluno; vira questão do banco só quando uma pessoa a confere contra a fonte e o critério de qualidade e aprova o PR do lote (RN-11, RN-12, [ADR-0015](../adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md), aceito). Não confundir com o rascunho do simulado. | marcador `draft: true` e pasta `question-drafts/` (do ADR-0015) | questão do LLM, questão provisória, questão gerada (na fala de domínio); "rascunho" sem qualificar quando o rascunho do simulado também está no texto (ver [termos ambíguos](#8-termos-ambíguos)) |
| **Reporte de questão** | Registro de que um aluno acha uma questão errada (gabarito, ambiguidade, fonte desatualizada), feito pela conversa e guardado no Estudo para quem mantém o banco. Não altera a questão (INV-75); a correção, se houver, é por PR (D-37). Canal: tool `report_question` (D-61), implementada na #86 (RF-35), que grava em `question_reports`. | `question_report` (proposta); tool `report_question` (D-61) | denúncia, reclamação, contestação, correção (a *correção* é o ato de corrigir a resposta), feedback |

## 3. Prática e revisão

| Termo | Definição | Código (EN) | Sinônimos proibidos |
|---|---|---|---|
| **Resposta** (do aluno) | As alternativas que o aluno marca ao responder uma questão. Sem qualificação, "resposta" é isto; para o texto do tutor use "mensagem do tutor" ([termos ambíguos](#8-termos-ambíguos)). | `selected` (lista de chaves; em `AnswerRequest`) | palpite, escolha, seleção solta, "reply" do tutor |
| **Correção** | Ato de avaliar a resposta contra o gabarito, de forma exata e determinística, **fora do LLM** (RC-04). | `grade(question, selected)` | avaliação (reservado ao eval), julgamento, checagem pelo modelo |
| **Tentativa** | Registro de uma resposta do aluno a uma questão, com o resultado da correção, o momento e, se vier de simulado, o simulado; **premissa (PD-05): só se acrescenta, nunca se altera**. É o histórico de estudo. | `Attempt` (`user_id`, `question_id`, `selected`, `correct`, `answered_at`, `mock_exam_id?`) | resposta (histórica), submissão (é do simulado), registro, histórico (sozinho) |
| **Caixa de Leitner** | Faixa (de 1 ao teto, 5 por proposta da issue #16) em que uma questão está no sistema de revisão espaçada: acertar sobe uma caixa; errar volta à **caixa 1**; a primeira resposta a uma questão parte da caixa 1 (`CAIXA_INICIAL`, D-04). Cada caixa tem um intervalo até a próxima revisão. | `box` (check 1..5); `update_leitner` | nível, estágio, fase (do projeto), "bucket", pilha |
| **Estado de revisão** | Situação de uma questão para um aluno no sistema de Leitner: a caixa e a próxima revisão. Único por (aluno, questão). | `ReviewState` (`user_id`, `question_id`, `box`, `due_at`) | agendamento, cartão, "card" |
| **Próxima revisão** | Momento em que a questão deve voltar: agora mais o intervalo da caixa. O evento `RevisaoAgendada` registra o agendamento. | `due_at`; `next_due(box, now)` | prazo, data de vencimento (em prosa; `due_at` no código) |
| **Revisão vencida** | Questão cuja próxima revisão já passou (`due_at <= agora`). É **estado derivado do tempo**, não um evento. Tem prioridade na seleção. | `due_at <= now` | revisão atrasada, pendente, "expirada" |
| **Fila de revisão** | Lista das questões com revisão vencida do aluno, sem gabarito. O progresso traz a contagem e uma prévia de até 5 itens (id, domínio, tópico e `due_at`, sem texto de questão: D-19). | `ReviewQueueOut`; `GET /users/{id}/review-queue`; tool `get_review_queue` | lista de pendências, backlog |
| **Revisão espaçada** | Técnica de rever a questão em intervalos crescentes; no projeto é implementada pelas caixas de Leitner (RF-08). | `ReviewState`; `update_leitner`; `next_due` | repetição espaçada, flashcard (é a extensão RF-23) |
| **Seleção de questões** | Escolha das próximas questões: revisões vencidas primeiro, depois domínio de menor acerto, nunca a recém-respondida, respeitando filtros (RN-07). | `pick_next_questions`; `NextQuestionsRequest` (`n`, `domain?`, `topic?`) | sorteio solto (a `seed` injetada torna a seleção determinística: mesma entrada e mesma `seed`, mesma saída; RF-05), recomendação |

## 4. Simulado e nota

| Termo | Definição | Código (EN) | Sinônimos proibidos |
|---|---|---|---|
| **Simulado** | Conjunto de questões respondido e corrigido de uma vez. É **completo** (proporcional aos pesos dos domínios do exame, 65 questões) ou **de domínio**. Nunca chamado de "prova" (esta é o exame real). | `MockExam` (`id`, `user_id`, `items`, `started_at`, `finished_at?`, `score_pct?`, `estimated_scaled_score?`, `kind`, `status`, `deadline_at`); itens em `mock_exam_items` (`position`, `question_id`, `scored`, #13); `mock_exam_id` | prova, teste, quiz, "exame simulado", "mock" na fala de domínio |
| **Simulado completo** | Simulado de 65 questões (50 pontuadas e 15 **não pontuadas**, as não pontuadas sem identificação até a submissão: ver Questão não pontuada), proporcional aos pesos do exame. Tem **prazo** de 90 minutos e só pode haver um em andamento por aluno (D-07). Só existe com pelo menos 65 questões no banco e com questões ativas suficientes em cada domínio (16, 19, 22 e 8); senão, a criação retorna 409 com o motivo (Q-04, D-58, RF-31). Questões em simulados de domínio em andamento não impedem a criação (INV-59, decisão de 2026-11-25, #80). | `MockExam` do tipo completo (proposta) | prova, simulado oficial |
| **Questão não pontuada** | Uma das 15 questões do simulado completo que **não** entram no percentual de acerto do simulado, na nota estimada, no resultado por domínio, no "aprovado", no acerto geral, na prontidão nem em nada que é por domínio no progresso; entram na revisão espaçada e no progresso **por tópico** (RN-10). Quais são é sorteado e gravado na criação e não muda (INV-68); o marcador fica oculto até a submissão, quando o resultado as revela (D-13, INV-69). As outras 50 são as **questões pontuadas**. Não existe no simulado de domínio nem no estudo avulso. É um **papel** da questão naquele simulado completo, não um atributo da `Question`: a mesma questão, respondida no estudo avulso ou em outro simulado, conta normalmente. **Proposta (#73):** o marcador não é um quarto campo proibido (o termo continua sendo o trio da seção 8), mas segue o mesmo regime de fronteira no simulado completo (FN-01). | Nome público: `scored`, por questão, em `MockExamQuestionFeedback` dentro do `MockExamResult` (#14), só depois da submissão; armazenamento: `mock_exam_items.scored` (#13). A proposta `unscored_question_ids` foi substituída. | questão extra, questão bônus, questão de teste, questão experimental, questão que não vale |
| **Simulado de domínio** | Simulado de um só domínio do exame, com 10 questões (ou todas as disponíveis, se houver menos), todas pontuadas, sem prazo, com seleção pela regra da D-11; pode haver vários em andamento por aluno (D-07). O resultado traz percentual de acerto e faixa, **sem** nota estimada e **sem** "aprovado" (D-51, decisão de produto por delegação, 2026-11-25). | `MockExam` do tipo domínio (proposta) | mini simulado, quiz |
| **Simulado em andamento** | Simulado criado e ainda não finalizado nem abandonado. Enquanto dura, suas questões ficam fora do estudo avulso: o endpoint avulso responde 409 e a seleção as exclui (D-08). | estado de `MockExam` (proposta) | simulado aberto, pendente |
| **Simulado abandonado** | Estado do sistema (o aluno não cancela): o completo sem submissão até o prazo mais 2 minutos; o de domínio sem submissão 7 dias depois de iniciado. Descarta o rascunho, não grava tentativas, libera a trava das questões e não conta no limite de um completo por vez, no progresso nem na taxa de aprovação (D-50, decisão de produto por delegação, 2026-11-25). | estado de `MockExam` (proposta) | cancelado (não existe cancelar) |
| **Prazo do simulado** | Limite duro de 90 minutos do simulado completo, contado pelo servidor, nunca pelo LLM; ao estourar, a `agent-api` envia o rascunho sozinha; a tolerância de 2 minutos vale só para o envio automático da `agent-api` (`finish_mode` automático); depois do prazo, o envio manual é recusado com 409 (D-07); sem envio automático até o prazo mais 2 minutos, o simulado vira abandonado (D-49, RF-29). | `deadline_at` (proposta); `started_at` | cronômetro (é como a interface o mostra), timeout (é termo técnico de rede) |
| **Rascunho do simulado** | Respostas parciais de um simulado em andamento, guardadas no Redis antes do envio (D-03). Não é histórico de estudo: só a submissão grava tentativas. Gravado pelo código da `agent-api` a partir das mensagens do aluno; TTL: prazo mais 15 minutos no completo e 7 dias no de domínio; a `agent-api` o lê para enviar (D-48, [ADR-0014](../adr/0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)). | nome a definir no LLD da #29 | respostas salvas, tentativa parcial |
| **Composição do simulado** | Quantas questões de cada domínio do exame entram no simulado: método do maior resto, soma exata do total (RN-05). Quais questões entram em cada domínio é outra função, a seleção do simulado: sorteio com `seed`, preferindo as menos vistas (D-11). | `mock_exam_composition(total, weights)` | distribuição aleatória, "mix" |
| **Simulado público** | Visão do simulado entregue ao aluno: questões públicas, sem gabarito. | `MockExamPublic` | simulado sem gabarito |
| **Submissão** (do simulado) | Envio das respostas de um simulado para correção; acontece uma única vez por simulado, por pedido do aluno ou, no simulado completo, automaticamente ao fim do prazo. Questões em branco contam como erradas (D-03). | `MockExamSubmit` (`answers`: `{question_id: selected}`); `POST /users/{user_id}/mock-exams/{id}/submit`; tool `submit_mock_exam` | entrega, envio, "finalização" (é o resultado, não o ato) |
| **Simulado finalizado** | Simulado cuja submissão já foi corrigida (`finished_at` preenchido); é o estado que o evento `SimuladoFinalizado` registra. Não aceita nova submissão (409). | `finished_at` | encerrado, concluído, fechado |
| **Percentual de acerto** | Acertos dividido pelo total, em %. | `score_pct` | porcentagem de acerto (em campos), taxa de acerto |
| **Resultado por domínio** | Percentual de acerto de cada domínio do exame no simulado, mais uma **faixa** por domínio (forte, atenção ou fraco), com aviso de baixa amostra. **Não** é uma nota de 100 a 1000: a nota estimada é só do simulado completo (D-09, D-51). | `domain_results` (proposta); faixas `forte`, `atencao`, `fraco` (propostas); cortes na PD-19 | nota por domínio (sugere a escala de 100 a 1000), nota parcial, score por área |
| **Faixa por domínio** | Classificação do percentual de acerto de um domínio no simulado: forte, atenção ou fraco. Cortes propostos (PD-19), ajustáveis. Com poucas questões no domínio, leva o aviso de baixa amostra. | `band` (proposta) | nota, conceito |
| **Nota estimada** | Estimativa (100 a 1000) obtida mapeando linearmente a proporção de acertos para a escala; **não é a nota oficial da AWS**, que usa escala própria (RC-03, RN-03). Sempre acompanhada do aviso de estimativa. | `estimated_scaled_score`; `score_exam(correct, total)` | nota oficial, nota real, pontuação da AWS, "score" solto, previsão de aprovação |
| **Aviso de estimativa** | Texto obrigatório que acompanha toda nota de simulado dizendo que é estimativa (RC-03). | `estimate_notice` (proposta; campo de `MockExamResult`, confirmar em F1-04, #14) | disclaimer, nota de rodapé |
| **Questão repetida** | Questão pontuada de um simulado completo que o aluno já tinha respondido fora dele (avulsa ou em outro simulado; "vista" é "respondida", PD-24). O resultado traz a contagem ("40 das 50 pontuadas"), calculada pela Study API na submissão; a partir do limiar (10 das 50 pontuadas, D-59), a nota estimada leva também "estimativa menos confiável: questões repetidas" (RF-32, INV-73). | `repeated_scored_count` (proposta; campo de `MockExamResult`, confirmar em F1-04, #14) | questão duplicada (duplicata é repetição dentro do mesmo simulado, proibida pela INV-26), questão decorada, questão vista (ambíguo) |
| **Nota de aprovação** | Nota mínima do exame real (referência: 700 de 1000), usada como valor de referência, não como previsão. | `PASSING_SCALED_SCORE` | nota de corte, média |
| **Escala da nota** | Intervalo da nota estimada (100 a 1000). | `SCALE_MIN`, `SCALE_MAX` | pontuação máxima, teto (a palavra *teto* é da caixa de Leitner) |
| **Resultado do simulado** | O que a Study API devolve ao corrigir um simulado: percentual de acerto, resultado por domínio, nota estimada (só do simulado completo), aviso e, por questão, gabarito, explicação e motivo das erradas, revelando as 15 não pontuadas (D-13). | `MockExamResult` | relatório, boletim |
| **Simulado aprovado** | Simulado finalizado cuja nota estimada é igual ou maior que a nota de aprovação (700). É um rótulo do simulado, **não** previsão de aprovação no exame real. Só se aplica ao simulado completo (PD-20, confirmada; D-51). | `estimated_scaled_score >= PASSING_SCALED_SCORE` (proposta) | previsão de aprovação, chance de aprovação |
| **Taxa de aprovação nos simulados** | Simulados aprovados dividido por simulados finalizados, em % (D-05). Não é o percentual de acerto por tópico ou por domínio nem o acerto geral. Simulados abandonados e de domínio não entram (D-50, D-51). | `mock_pass_rate` (proposta) | percentual geral (ambíguo), acerto geral (é outra métrica) |
| **Histórico de simulados** | Lista dos simulados finalizados do próprio aluno, do mais recente ao mais antigo (últimos 10 no progresso), com data, tipo, percentual, nota estimada com aviso (só o completo), aprovado e resultado por domínio; o de domínio só com percentual e faixa. É uma lista; gráfico fica para depois. Decisões D-13 e D-56 (por delegação, 2026-11-25, decisão de produto); PD-22 confirmada (RF-30). | `mock_history` (proposta) | evolução, boletim |

## 5. Progresso

| Termo | Definição | Código (EN) | Sinônimos proibidos |
|---|---|---|---|
| **Progresso** | Visão derivada do histórico de estudo do aluno: percentual de acerto por domínio e tópico, total respondido, dias até a prova, pontos fracos, prontidão, revisões vencidas e taxa de aprovação nos simulados. Não é uma entidade persistida (PD-04). | `ProgressOut`; `GET /users/{id}/progress`; tool `get_progress`; `GET /progress/{user_id}` (agent-api) | desempenho, estatísticas, dashboard (é o *painel*), "evolução" |
| **Cronograma de estudo** | Ordem sugerida do que estudar até a prova, calculada pela Study API a partir do progresso (sem LLM): por dia (até 7 dias) ou por semana, com os tópicos a estudar, a revisar e já vistos. É uma sugestão, não uma previsão de aprovação nem uma entidade persistida. ([ADR-0018](../adr/0018-cronograma-calculado-pela-study-api-dentro-do-progresso.md)) | `study_plan` (campo de `ProgressOut`); `build_study_plan` | plano de estudos, roteiro, agenda |
| **Acerto** | Resposta correta. O percentual de acerto por tópico e por domínio usa todas as tentativas do aluno (D-06); o do simulado é por simulado (D-05). | `correct` (em `Attempt`) | sucesso, "ponto" (de nota) |
| **Percentual de acerto por tópico e por domínio** | Acertos sobre respostas, por tópico ou por domínio do exame, usando todas as tentativas (de estudo avulso e de simulado). **Por tópico:** inclui as 15 questões não pontuadas do simulado completo. **Por domínio:** só questões pontuadas (item 2 da D-52, decisão de quem responde pelo projeto de 2026-11-25, que mantém a decisão 2 da #73). É outra métrica que a taxa de aprovação nos simulados. | campos de `ProgressOut` (nomes: #14, #22) | taxa de acerto, desempenho |
| **Acerto geral** | Percentual de acerto de todas as tentativas pontuadas do aluno, avulsas e de simulado. Aparece no painel e alimenta a prontidão; é outra métrica que a taxa de aprovação nos simulados (D-52 item 1, decisão de produto por delegação, 2026-11-25). | campo de `ProgressOut` (nome: #14, #22) | percentual geral, taxa de acerto |
| **Ponto fraco** | Tópico ou domínio do exame com percentual de acerto abaixo de 70%, com mínimo de 3 respostas (tópico) ou 10 (domínio). Lista do pior ao melhor; o Tutor recebe no máximo 3; com poucos dados, "ainda sem dados suficientes" (D-06). Segue o percentual de acerto por tópico ou por domínio: no tópico conta as não pontuadas, no domínio não (D-52 item 2). Os valores são da PD-18, ajustada e confirmada por delegação em 2026-11-25; ajustáveis. | `weak_spots` (proposta de nome; confirmar em F1-04, #14, e F1-12, #22) | lacuna, fraqueza, deficiência, "tópico ruim" |
| **Prontidão** | Classificação do estado de preparo do aluno em `inicial`, `em_progresso` ou `quase_pronto`, por uma regra pura (acerto geral, cobertura mínima por domínio, dias até a prova; limiares na #17). Não é previsão de aprovação. | `readiness(progress, days_to_exam)` | preparo, maturidade, chance de aprovação, probabilidade de passar |

## 6. Conversa, agente e memória

| Termo | Definição | Código (EN) | Sinônimos proibidos |
|---|---|---|---|
| **Tutor** | O agente de IA (LLM) que conversa com o aluno em pt-BR. Conversa, apresenta, explica e sugere; **nunca** escolhe questão, corrige nem calcula nota (regra de ouro). | agent-api; grafo LangGraph de 3 nós (`recall`, `agent`, `remember`) | bot, chatbot, assistente, IA (sozinho), professor |
| **Conversa** | Troca de mensagens entre aluno e tutor, identificada por `thread_id`. | `thread_id`; `POST /chat` | chat (é a *interface*), thread (na fala de domínio), diálogo |
| **Mensagem** | Texto enviado pelo aluno ou pelo tutor numa conversa. A mensagem do aluno é validada (não vazia, tamanho máximo). A do tutor volta em `reply`. | `message` (aluno); `reply` (tutor) | prompt (é a instrução do sistema), input |
| **Modo cadastro** | Estado do Tutor quando o `POST /chat` chega sem `user_id`: só `create_user` é exposta. O id devolvido pela tool é lido pelo **código** (nunca pelo texto do LLM), guardado na sessão e devolvido na resposta; depois do cadastro `create_user` sai da lista (D-01). | sem entidade; campo `user_id` da resposta do `/chat` | registro, onboarding |
| **Sessão de estudo** | Conceito narrativo: uma sequência de interações do aluno numa conversa. **Não** é entidade da Study API (interpretação deste glossário: o ROADMAP pede "uma sessão de estudo" no storytelling, e nenhum requisito define a sessão como entidade); no Langfuse, `session_id = thread_id`. | sem entidade; `session_id` (Langfuse) | sessão (sem qualificar), "aula" |
| **Tool** (ferramenta MCP) | Operação que o Tutor chama, exposta pelo mcp-server, para agir na Study API. Cada decisão do domínio passa por uma tool. | as 11 tools: `create_user`, `update_user`, `get_user_profile`, `list_topics`, `next_questions`, `submit_answer`, `start_mock_exam`, `submit_mock_exam`, `get_review_queue`, `get_progress`, `report_question` (11ª, D-61, implementada na #86) | função, plugin, comando (é termo de Event Storming), ação |
| **Tools usadas** | Lista das tools realmente executadas num turno (derivada das `ToolMessage`), devolvida ao frontend para exibir badges. | `tools_used` | tool calls (chamadas emitidas pelo modelo, que podem nem chegar a executar) |
| **Memória curta** | Histórico recente da **conversa**, guardado por `thread_id`, limitado a uma janela de N mensagens e a um TTL. Vive no Redis. | `ShortMemory` (port); `thread_id`; `SHORT_MEMORY_WINDOW`; `SHORT_MEMORY_TTL`; `GET /history/{thread_id}` | contexto (sozinho), cache, histórico (sozinho: ver [termos ambíguos](#8-termos-ambíguos)) |
| **Memória longa** | Conjunto de **fatos duráveis do aluno** que sobrevivem entre conversas; melhor esforço (RNF-08); escopo por `user_id`; nunca grava gabarito nem conteúdo de questão. | `LongMemory` (port); Mem0 + pgvector | memória (sozinha), RAG (é outra coisa: RF-22), perfil |
| **Fato do aluno** | Informação durável extraída da conversa ("confundo S3 com EBS", "minha prova é dia 20") e guardada na memória longa. | "fact" (Mem0): sem entidade própria no domínio | preferência, anotação, lembrete |
| **Chat** | Interface de conversa do frontend (campo de `user_id`, mensagens, indicador de "digitando", badges das tools usadas). Não é a conversa em si (ver **Conversa**). | frontend (porta 3000); rota de proxy `api/chat` | conversa (é o conteúdo), janela |
| **Painel de progresso** | Parte do frontend, ao lado do chat, que exibe o progresso do aluno (barras de percentual de acerto por domínio do exame, contagem regressiva até a prova, questões respondidas, fila de revisão e prontidão) e se atualiza após cada resposta do tutor (RF-20). | frontend; rota de proxy `api/progress` | dashboard, relatório |

## 7. Arquitetura, avaliação e extensões

| Termo | Definição | Código (EN) | Sinônimos proibidos |
|---|---|---|---|
| **Study API** | Serviço que detém as regras de estudo e é a **fonte única da verdade**: questões, correção, Leitner, simulados, progresso, histórico de estudo. Implementa o contexto **Estudo** (confirmado na #4: [contextos-delimitados.md](contextos-delimitados.md)). | study-api (porta 8001) | backend, serviço de estudo, API de questões |
| **mcp-server** | Serviço que expõe as 11 tools ao Tutor e traduz entre o modelo da conversa e o da Study API (porta 8002). Implementa o contexto **Integração**, a camada anticorrupção (confirmado na #4). | mcp-server (FastMCP, streamable-http) | gateway, proxy |
| **Regra de ouro** | O LLM nunca inventa questão, gabarito nem nota; só conversa e explica sobre o que a API devolveu. A tool que devolve questões nunca retorna o gabarito. Rascunho de questão escrito por LLM não é exceção: só chega ao aluno depois de aprovação humana por PR (RN-12). | RC-04, RNF-01, RNF-02 | "guardrail" (é um recurso, não o princípio) |
| **Contexto delimitado** | Fronteira explícita dentro da qual um modelo e uma linguagem têm um só significado. Os quatro do projeto, confirmados na #4: **Estudo** (study-api), **Conversa** (agent-api), **Integração** (mcp-server, camada anticorrupção) e **Apresentação** (frontend). Os três primeiros constam do ROADMAP; o quarto, da issue #4. Detalhados em [contextos-delimitados.md](contextos-delimitados.md). | study-api, agent-api, mcp-server, frontend; `BC-01` a `BC-04` | módulo, camada (quando for contexto); "contexto" para a janela de mensagens do LLM (é a **memória curta**) |
| **Mapa de contexto** | Diagrama e tabela que mostram os contextos delimitados, quem depende de quem e o tipo de cada relacionamento (cliente-fornecedor, conformista, camada anticorrupção, serviço de host aberto, linguagem publicada). Documento vivo. | seção 4 de [contextos-delimitados.md](contextos-delimitados.md#4-context-map); `RL-01` a `RL-06` | diagrama de arquitetura (é o C4, issue #6) |
| **Camada anticorrupção (ACL)** | Tradução na fronteira que impede o modelo de um contexto de contaminar o de outro. No projeto, é o papel do contexto Integração: traduz protocolo, erros e identidade entre a conversa e a Study API. É uma ACL **fina**: o modelo do Estudo (`QuestionPublic`, `ProgressOut` e os demais) passa sem tradução. | mcp-server (FastMCP); `RL-03` | filtro, adaptador genérico |
| **Modelo publicado** | O que um contexto expõe aos demais (endpoints, tools, rotas, schemas e mensagens de erro), na linguagem dele; é a única forma de depender dele. O que não está no modelo publicado não atravessa a fronteira. | `CT-01` a `CT-04` (seção 5 de [contextos-delimitados.md](contextos-delimitados.md#5-modelo-publicado-contratos)) | contrato interno, API interna |
| **Cenário** (do eval) | Roteiro de conversa com turnos usado para avaliar o tutor automaticamente; descrito em JSON e em Gherkin. | `eval/dataset.json`; `eval/features/*.feature` | teste (é o termo da suíte unitária), caso |
| **Turno** (do eval) | Uma mensagem do cenário, com as tools esperadas e os termos esperados e proibidos. | `expect_tools`, `expect_terms`, `forbid_terms` | passo, rodada |
| **Flashcard** e **Questão do dia** | Extensões opcionais (RF-23, Could). Definição a detalhar na issue EXT-02 (#53); fora do MVP. | a definir | (sem restrição até serem detalhadas) |

## 8. Termos ambíguos

Termos que têm mais de um sentido no projeto. A regra de uso resolve a ambiguidade; ela foi **aprovada** por quem responde pelo projeto em 2026-11-23 (D-14).

| Termo | Sentidos | Regra de uso |
|---|---|---|
| **Domínio** | (1) área de conteúdo do exame (`domain`); (2) o domínio de negócio, no sentido do DDD ("modelagem do domínio", "regra de domínio"); (3) a camada de código `domain/` (regras puras). | Sentido 1: sempre "domínio **do exame**". Sentido 2: "domínio de negócio" ou "domínio do problema". Sentido 3: "camada de domínio" ou `domain/`. |
| **Resposta** | (1) as alternativas marcadas pelo aluno (`selected`); (2) a resposta HTTP de um endpoint; (3) o texto que o tutor devolve (`reply`). | Sem qualificação, "resposta" é o sentido 1. Sentido 2: "resposta da API" ou "retorno". Sentido 3: "mensagem do tutor". |
| **Gabarito** | (1) estrito: `correct_keys`; (2) amplo, nos requisitos: o trio `correct_keys` + `explanation` + `why_wrong` (por exemplo, "anti-vazamento de gabarito" em RNF-01). | "Gabarito" é só o sentido 1. Para o trio, use **campos proibidos**. Quando um requisito diz "gabarito" no sentido amplo, leia como "campos proibidos". |
| **Histórico** | (1) histórico de estudo: as tentativas do aluno e o histórico de simulados (RF-30, PD-22); (2) histórico da conversa: a memória curta (`GET /history/{thread_id}`). | Sempre qualificar: "histórico de estudo" ou "histórico da conversa". |
| **Nível** | (1) nível do aluno (`level`); (2) dificuldade da questão (`difficulty`); (3) caixa de Leitner (`box`). | "Nível" é só o sentido 1; use **dificuldade** e **caixa**. |
| **Nota** | (1) percentual de acerto; (2) nota estimada (100 a 1000); (3) nota de aprovação (700). | Sempre o termo completo: percentual de acerto, nota estimada, nota de aprovação. "Nota" sozinha só em "nota do simulado" (= nota estimada). "Nota por domínio" não existe: use resultado por domínio (D-09). |
| **Sessão** | (1) sessão de estudo (conceito narrativo); (2) `session_id` do Langfuse (= `thread_id`). | Sentido 1 só com o qualificador "de estudo". O identificador técnico é `thread_id`. |
| **Memória** | (1) memória curta (Redis, conversa); (2) memória longa (Mem0, fatos do aluno). | Nunca "memória" sozinha; ver também a [TM-01](contextos-delimitados.md#7-mesma-palavra-contextos-diferentes), que registra como o termo muda entre contextos. |
| **Rascunho** | (1) rascunho do simulado: respostas parciais no Redis (D-48); (2) rascunho de questão: questão proposta por LLM, ainda não revisada (ADR-0015). | Qualificar na primeira menção: "rascunho do simulado" ou "rascunho de questão". Num texto que trata só de um deles, as menções seguintes podem dizer só "rascunho"; onde os dois aparecem, qualificar sempre. |
| **Questão** | (1) a questão do banco (`Question`); (2) a "questão de simulado": a mesma `Question` tratada dentro de um `MockExam`. | É sempre a mesma entidade; "questão de simulado" é só um papel. Não criar um segundo termo. "Questão não pontuada" (seção 4) também é um papel da mesma `Question` dentro de um simulado completo. |

## 9. Nomes dos contratos (tools, endpoints e schemas)

Cobertura dos contratos da API: cada nome público remete a termos deste glossário.

### Study API (porta 8001)

| Endpoint | Tool MCP | Schemas | Termos |
|---|---|---|---|
| `POST /users` | `create_user` | `UserCreate` | Aluno, Nível, Data da prova |
| `PATCH /users/{id}` | `update_user` | `UserUpdate` (nome, nível e data da prova) | Aluno, Nível, Data da prova, Perfil do aluno |
| `GET /users/{id}` | `get_user_profile` | (perfil) | Perfil do aluno |
| `GET /topics` | `list_topics` | `TopicsOut` | Domínio do exame, Peso do domínio, Tópico |
| `POST /users/{id}/questions/next` | `next_questions` | `NextQuestionsRequest`, `QuestionPublic` | Seleção de questões, Questão pública |
| `POST /users/{id}/answers` | `submit_answer` | `AnswerRequest`, `AnswerResult` | Resposta, Correção, Tentativa, Resultado da resposta |
| `GET /users/{id}/review-queue` | `get_review_queue` | `ReviewQueueOut` | Fila de revisão, Revisão vencida |
| `POST /users/{id}/mock-exams` | `start_mock_exam` | `MockExamPublic` | Simulado, Composição do simulado, Questão não pontuada |
| `POST /users/{user_id}/mock-exams/{id}/submit` | `submit_mock_exam` | `MockExamSubmit`, `MockExamResult` | Submissão, Resultado do simulado, Nota estimada, Questão não pontuada, Questão repetida |
| `GET /users/{user_id}/mock-exams/{id}` | (nenhuma; PD-23) | `MockExamResult` | Resultado do simulado, Histórico de simulados |
| `GET /users/{id}/progress` | `get_progress` | `ProgressOut` | Progresso, Ponto fraco, Prontidão |
| `GET /health` | (não é tool) | (saúde do serviço) | (técnico) |

### agent-api (porta 8000)

| Endpoint | Contrato | Termos |
|---|---|---|
| `POST /chat` | entrada `{user_id?, message, thread_id?}`; saída `{thread_id, reply, tools_used, user_id?}` (o `user_id` volta no cadastro: D-01) | Aluno, Mensagem, Conversa, Tools usadas |
| `GET /history/{thread_id}` | histórico da conversa, para o eval e o diagnóstico; exige o `user_id` dono (D-22, D-44) | Memória curta, Conversa |
| `GET /progress/{user_id}` | progresso repassado da Study API | Progresso |
| `GET /health` | inclui `tools_loaded` | (técnico) |

### Frontend (porta 3000)

| Rota de proxy | Contrato | Termos |
|---|---|---|
| `api/chat` | repassa `POST /chat` da agent-api; o navegador só alcança o backend por aqui (RNF-07) | Chat, Conversa, Mensagem |
| `api/progress` | repassa `GET /progress/{user_id}` da agent-api | Painel de progresso, Progresso |

### Funções puras de regras (`rules.py`)

| Função | Termos |
|---|---|
| `pick_next_questions` | Seleção de questões, Revisão vencida |
| `update_leitner`, `next_due` | Caixa de Leitner, Próxima revisão |
| `mock_exam_composition` | Composição do simulado, Peso do domínio |
| `grade` | Correção, Múltipla escolha |
| `score_exam` | Percentual de acerto, Nota estimada |
| `readiness` | Prontidão, Dias até a prova |

### Configuração por ambiente

| Variável | Termo |
|---|---|
| `QUESTION_LANG`, `TUTOR_LANG` | Questão (idioma em inglês) e Tutor (conversa em pt-BR) |
| `SHORT_MEMORY_WINDOW`, `SHORT_MEMORY_TTL` | Memória curta |
| `AGENT_MAX_ITERATIONS`, `MAX_MESSAGE_CHARS` | Tutor, Mensagem |
| `CAIXA_INICIAL` (constante, #16) | Caixa de Leitner |
| Variáveis do provedor do LLM (nomes definidos na #45; D-25, D-65) | Tutor (modelo e, se houver, credencial do provedor do LLM; a credencial nunca vai para o código: RNF-03) |
