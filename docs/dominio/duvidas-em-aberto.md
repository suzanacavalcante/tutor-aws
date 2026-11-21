# Dúvidas de domínio em aberto e premissas

Propósito: registrar o que o trabalho de descoberta do domínio (Domain Storytelling, Event Storming e glossário) **não conseguiu fechar** e alimentar o refinamento das issues seguintes. Responde ao item "registrar dúvidas de domínio em aberto" da issue #3 (F0.5-03).

Regra deste documento: **nenhuma pergunta foi decidida aqui.** Toda pergunta em aberto tem quem decide e qual issue ou requisito ela afeta; as respostas devem ser levadas ao responsável do projeto (ou ao tech lead, quando for escolha técnica) e registradas no requisito, ADR ou LLD correspondente. IDs: `D-NN` (pergunta em aberto) e `PD-NN` (premissa) são rótulos de apoio **deste diretório**; não substituem os `Q-NN` e `P-NN` de [../requisitos.md](../requisitos.md), que continuam valendo.

## 1. Perguntas em aberto

| ID | Pergunta em aberto | Por que importa | Quem decide | Impacta |
|---|---|---|---|---|
| D-01 | O `POST /chat` exige `user_id` e o frontend tem um campo de `user_id`, mas o critério do projeto é "cadastro via conversa", e é a tool `create_user` que devolve o id. Como o aluno obtém o `user_id` **antes** de se cadastrar, e como o id devolvido chega de volta ao campo do chat e ao painel? Observação: o `user_id` das chamadas às tools vem do sistema (RNF-05). | Sem resposta, o fluxo de cadastro por conversa (história 1) não fecha de ponta a ponta. | Responsável, ao implementar a agent-api e o frontend | RF-01, RF-15, RF-19, RNF-05, RC-07; F3-05 (#33), F3-06 (#34), F5-02 (#40) |
| D-02 | Depois do cadastro, o aluno pode alterar nome, nível ou data da prova? Hoje só existem `POST /users` e `GET /users/{id}`. Uma data da prova **no passado** é aceita no cadastro (o RF-11 trata "prova passada" só na leitura)? Há limite de tamanho do nome? | Define se existe o comando "alterar data da prova" e o evento correspondente, e as validações do schema. | Responsável | RF-01, RF-11, INV-02, INV-03; F1-03 (#13), F1-04 (#14), F1-09 (#19) |
| D-03 | A Study API não guarda que uma questão foi **apresentada** (EV-05 não deixa estado). Uma questão entregue e não respondida pode ser entregue de novo no pedido seguinte? A regra de não repetição só cobre a recém-**respondida**. | Afeta a experiência (repetir a mesma questão sem querer) e a necessidade de persistir apresentações. | Responsável, ao implementar a seleção | RF-05, RN-07; F1-05 (#15), F1-10 (#20) |
| D-04 | Na **primeira** resposta a uma questão ainda sem estado de revisão, em que caixa o estado começa? Um acerto na primeira vez entra na revisão (e em qual caixa)? | As regras de Leitner definem as transições, mas não o ponto de partida. | Responsável, ao implementar F1-06 | RF-08, RN-02, INV-23; F1-06 (#16) |
| D-05 | O percentual de **acerto** do progresso considera a última tentativa por questão ou todas as tentativas? As tentativas feitas em simulado entram no percentual por domínio e na prontidão? | Muda os números do painel e da prontidão; a issue #22 pede que a definição seja documentada. | Responsável, ao implementar F1-12 | RF-11, RF-12; F1-12 (#22) |
| D-06 | Como se define **ponto fraco**: limiar de acerto, mínimo de amostras, por domínio, por tópico ou ambos? | Alimenta o progresso, a prontidão e as sugestões do tutor. Relaciona-se com Q-09 (limiares de prontidão). | Responsável | RF-11, RF-12, Q-09; F1-12 (#22), F1-07 (#17) |
| D-07 | O **simulado** tem cronômetro? O `exam_spec` guarda a duração do exame (90 min de referência) e o `MockExam` guarda `started_at`, mas nada diz se o tempo é limite, só informação, ou se um simulado iniciado e nunca submetido expira. Pode haver mais de um simulado em andamento por aluno? Existe cancelar ou abandonar? | Define estados do simulado (em andamento, finalizado, abandonado?) e novas invariantes. | Responsável | RF-09, RF-10; F1-01 (#11), F1-11 (#21) |
| D-08 | Responder pelo endpoint avulso (`POST /users/{id}/answers`) a uma questão de simulado **ainda não respondida**: é permitido, recusado com 409 ou recusado com 422? O RN-06 diz que a questão de simulado só é respondida pelo fluxo do simulado, mas o RF-10 só fixa o 409 para **repetir** a resposta. | O código HTTP e a regra afetam o teste de F1-10 (INV-17) e o comportamento do tutor. | Responsável, ao implementar F1-10 e F1-11 | RF-10, RN-06; F1-10 (#20), F1-11 (#21) |
| D-09 | O que é exatamente a **nota por domínio** no resultado do simulado: percentual de acerto por domínio, nota estimada de 100 a 1000 por domínio, ou os dois? O `score_exam(correct, total)` é genérico, e a nota estimada é do simulado inteiro (RN-03). | Define o schema `MockExamResult`, o painel e o texto do tutor; a nota por domínio também deve levar o aviso de estimativa? | Responsável | RF-10, RN-03, RC-03; F1-04 (#14), F1-07 (#17), F1-11 (#21), F5-03 (#41) |
| D-10 | `POST /mock-exams/{id}/submit` não leva `user_id` na rota, e `GET /users/{id}` expõe qualquer aluno, pois não há autenticação no MVP (RC-07). Pelo mesmo motivo, o `user_id` de `POST /chat` e de `GET /progress/{user_id}`, que vem do campo da tela, não prova quem é o aluno (FN-04 em [contextos-delimitados.md](contextos-delimitados.md#6-o-que-nunca-atravessa-a-fronteira)). Como garantir que o simulado submetido é do aluno que está conversando (o `user_id` do chat)? É risco aceito (débito técnico)? | Risco de autorização (OWASP) e coerência com "nenhum dado de outro usuário exposto" (issue #19). | Responsável e threat model | RC-07, RNF-05; F1-11 (#21), #9 (threat model), EXT-04 (#55) |
| D-11 | Dentro de cada domínio, **como** o simulado escolhe as questões: aleatório com `seed`, prioriza não respondidas, prioriza revisões vencidas? Pode repetir questões de um simulado anterior? O RF-09 só fixa **quantas** por domínio. | Define a política de seleção do simulado e o determinismo do teste. | Responsável | RF-09, RN-05; F1-07 (#17), F1-11 (#21) |
| D-12 | Quais são os valores válidos de `difficulty`? `topic` é uma lista fechada (do guia do exame) ou livre, derivada do banco (`GET /topics`)? O que é um filtro de tópico "inválido" (422) e o que é um tópico válido sem questões (lista vazia)? | Fecha o schema `QuestionPublic`, a validação do seed (INV-07) e o 422 do RF-04. | Responsável | RF-03, RF-04; F1-08 (#18), F1-13 (#23), F1-09 (#19), F1-10 (#20) |
| D-13 | Depois que um simulado é finalizado, **não há como rever o resultado**: a nota só vem na resposta do `submit`, e reenviar retorna 409. Se a resposta se perde (falha de rede), o aluno fica sem o resultado. Também não há lista dos simulados do aluno, que ajudaria a mostrar a evolução da nota. É necessário algo como `GET /mock-exams/{id}`? (Seria requisito novo.) Também não está dito se o resultado do simulado traz gabarito, explicação e motivo por questão; as fontes divergem: o RNF-01 cita o feedback de `submit`, enquanto RF-10, #14 e #21 não listam gabarito, explicação nem motivo no `MockExamResult`; se não vierem, o aluno não vê por que errou no simulado. | Lacuna de fluxo exposta pela história 5; envolve a tool, o painel e o 409. | Responsável (decide se vira requisito) | RF-10, RN-06; F1-11 (#21), F2-02 (#27) |
| D-14 | Aceitar a padronização de termos ambíguos proposta no [glossário, seção 8](glossario.md#8-termos-ambíguos) (gabarito estrito x "campos proibidos", "domínio do exame", histórico de estudo x da conversa, "nota" sempre qualificada)? Se sim, ajustar os requisitos numa próxima revisão (não alterados aqui). | A linguagem ubíqua só funciona se o requisito, o código e o prompt usarem o mesmo termo. | Responsável | RNF-01, RF-07, RF-16; F1-03 (#13), F3-05 (#33) |
| D-15 | A **data da prova** existe na Study API (`exam_date`) e também como fato na Memória longa ("minha prova é dia 20"). Se divergirem, qual prevalece? O tutor deve consultar o perfil (`get_user_profile`) em vez de confiar na memória? A issue #4 define o Estudo como fonte única da verdade. | Risco de duas verdades sobre o mesmo dado e de o tutor afirmar uma data errada. | Responsável e tech lead (candidato a ADR) | RF-01, RF-18; F3-05 (#33), F3-06 (#34), #4, #7 |
| D-16 | Os eventos de domínio ficarão apenas **documentados** (conceituais) ou terão registro (log de auditoria, tabela de eventos, publicação)? Os RF-08 e RF-10 pedem só "documentar" `RevisaoAgendada` e `SimuladoFinalizado`. | Decide se há infraestrutura de eventos no MVP (hoje a premissa PD-02 é que não). | Tech lead (LLD e, se mudar, ADR) | RF-08, RF-10; F1-06 (#16), F1-11 (#21), F1-15 (#25), #7 |
| D-17 | **Para a issue #4 (atendida em [contextos-delimitados.md, seção 7](contextos-delimitados.md#7-mesma-palavra-contextos-diferentes); aguarda a validação do responsável):** termos que mudam de sentido entre contextos (memória curta e longa, progresso, sessão de estudo, questão apresentada) e como cada um se traduz na fronteira (o mcp-server como camada anticorrupção); `QuestaoApresentada` e `RespostaCorrigida` são os pontos em que dados cruzam do Estudo para a Conversa ([event-storming.md, seção 10](event-storming.md#10-eventos-pivotais-indícios-de-fronteira)). | É o insumo direto do Context Map. | Tech lead, na issue #4 | #4, #7 |
| D-18 | As histórias e o Event Storming foram feitos por **derivação documental**, sem oficina com especialistas (PD-01). Quem valida o resultado e quando? Faz sentido ouvir ao menos um aluno real que estuda para o CLF-C02 antes de aprovar a Fase 0.5? | O método presume especialistas do domínio; sem validação, o risco é cristalizar a visão da documentação. | Responsável | #3, #10 (aprovação da Fase 0.5) |
| D-19 | O painel de progresso deve exibir a "fila de revisão" (RF-20, #41), mas o navegador só alcança `api/chat` e `api/progress` (RNF-07), e o `GET /progress/{user_id}` (#34) repassa o progresso, que traz só a **contagem** de revisões vencidas (#22). De onde o painel obtém a fila: o progresso passa a incluir a lista, a agent-api ganha uma rota de fila, ou o painel exibe só a contagem? | Hoje não há rota que entregue a fila ao frontend; RF-20 e os contratos divergem. | Responsável | RF-08, RF-20, RNF-07; F1-12 (#22), F3-06 (#34), F5-03 (#41) |
| D-20 | O `GET /progress/{user_id}` da agent-api (proxy fino para o progresso da Study API) chega ao Estudo pela tool `get_progress`, via mcp-server (a camada anticorrupção, único caminho entre Conversa e Estudo), ou por HTTP direto da agent-api à study-api? A issue #34 pede "via MCP client ou HTTP; decidir e documentar". | Define se existe o relacionamento RL-04 do Context Map (segunda dependência da Conversa sobre o Estudo, fora da camada anticorrupção), se o painel passa a depender de `tools_loaded` (RNF-10) e onde ficam timeouts e tradução de erros do progresso. | Tech lead (candidato a ADR) | RNF-07, RNF-10; F3-06 (#34), #6, #7; [contextos-delimitados.md](contextos-delimitados.md#11-impacto-nas-perguntas-em-aberto) |
| D-21 | O Mem0 usa "mesmo Postgres" (#30) e a extensão `vector` fica "no banco da aplicação" (#43). As tabelas do Mem0 e as do Estudo ficam no mesmo banco e com as mesmas credenciais, ou em banco ou esquema separados, com papel de acesso próprio por contexto? | Com credenciais compartilhadas, o isolamento do gabarito entre Estudo e Conversa fica só por convenção (PD-14): o processo do Tutor poderia ler a tabela de questões. | Tech lead e threat model | RNF-01, RNF-05; F3-02 (#30), F6-01 (#43), F6-02 (#44), #6, #7, #9 |
| D-22 | O `GET /history/{thread_id}` da agent-api é consumido por quem? O RM-06 lista o frontend, mas o RNF-07 limita o navegador a `api/chat` e `api/progress` e a F5-01 (#39) só prevê essas duas rotas. O frontend precisa recarregar o histórico da conversa (rota de proxy nova, que seria requisito novo) ou o endpoint serve só ao eval e ao diagnóstico? | Hoje o endpoint não tem consumidor no navegador. | Responsável | RF-17, RNF-07; F3-06 (#34), F5-01 (#39) |

| D-23 | A camada `domain` da study-api pode usar `pydantic` (validação e entidades) ou fica só com a biblioteca padrão (`dataclasses`)? A issue #24 trata como "se decidido". A proposta do [estilo arquitetural](../arquitetura/estilo-arquitetural.md#6-regra-de-dependência) é só biblioteca padrão. | Muda a regra de dependência verificada pela fitness function e o esforço de mapear entidade <-> schema. | Tech lead | F1-02 (#12), F1-14 (#24), RNF-15 |
| D-24 | A fitness function de dependência (#24) trata só `app/domain` (parte da regra 1). Devem ser verificadas por script também a regra entre `infrastructure` e `api` e as regras dos demais serviços (agent-api, mcp-server, frontend), ou valem só por revisão de PR? | Sem verificação, a regra de dependência dos outros serviços é só convenção; ampliar a #24 muda o seu escopo. | Tech lead | F1-14 (#24), F2-01 (#26), F3-06 (#34), RNF-22, ADR-0008 |

24 perguntas em aberto (D-01 a D-24). A D-17 foi atendida pela issue #4 e permanece na lista até a validação do responsável; D-20 a D-22 foram acrescentadas pela issue #4 e D-23 e D-24, pela issue #5. O impacto das fronteiras de contexto em cada pergunta está em [contextos-delimitados.md, seção 11](contextos-delimitados.md#11-impacto-nas-perguntas-em-aberto).

### Perguntas já registradas em `requisitos.md` que tocam o domínio

Não são repetidas como D-NN; ficam como referência para o refinamento.

| ID | Resumo | Onde aparece neste diretório |
|---|---|---|
| [Q-01](../requisitos.md#92-perguntas-em-aberto) | A versão vigente do exame é o CLF-C02, com os mesmos domínios e pesos? | [glossário](glossario.md#1-o-exame-e-o-aluno): Exame, Domínio do exame |
| [Q-04](../requisitos.md#92-perguntas-em-aberto) | Questões não respondidas contam como erradas? Tamanho do simulado com banco menor que o exame? | INV-25, INV-30; HS-14 |
| [Q-08](../requisitos.md#92-perguntas-em-aberto) | Os níveis mudam o comportamento ou só são registrados? | [glossário](glossario.md#1-o-exame-e-o-aluno): Nível |
| [Q-09](../requisitos.md#92-perguntas-em-aberto) | Limiares de prontidão | INV-40; D-06 |
| [Q-11](../requisitos.md#92-perguntas-em-aberto) | Dados pessoais armazenados, retenção e exclusão | [event-storming.md](event-storming.md#8-sistemas-externos): EX-01 |
| [Seção 9.3](../requisitos.md#93-encaminhamentos-para-outras-issues) | Tradução de resposta livre em chaves; `remember` bloqueia a resposta? | HS-13, HS-15 |

## 2. Premissas assumidas neste diretório

Decisões de modelagem **não** previstas literalmente na especificação, nos requisitos nem nas issues, assumidas para o documento fazer sentido. Devem ser validadas pelo responsável; cada uma é rotulada como **premissa** onde aparece.

| ID | Premissa | Onde aparece |
|---|---|---|
| PD-01 | As histórias, o Event Storming e o glossário foram derivados de documentos, sem oficina com especialistas; são "to be" (sem "as is"). O responsável faz o papel de especialista. | [storytelling.md](storytelling.md#1-notação-e-método), [event-storming.md](event-storming.md#1-método-e-limitações), D-18 |
| PD-02 | Os eventos de domínio são **conceituais**: não há barramento nem publicação no MVP; "documentar" um evento é descrevê-lo no fluxo e na regra. | [event-storming.md](event-storming.md#1-método-e-limitações), D-16 |
| PD-03 | `QuestaoApresentada` não deixa estado persistido, e o simulado entrega as questões junto de `SimuladoIniciado`, sem gerar `QuestaoApresentada` à parte. | EV-05, D-03 |
| PD-04 | **Revisão vencida**, **prontidão**, **ponto fraco** e **progresso** são estados derivados, calculados na consulta; não são eventos persistidos nem entidades. `ProgressoAtualizado` é um evento lógico sem registro. | EV-11, [agregados-e-invariantes.md](agregados-e-invariantes.md#1-agregados-candidatos) |
| PD-05 | A **tentativa** é histórico de estudo imutável (só se acrescenta). | INV-16 |
| PD-06 | Os nomes em português de eventos e comandos pertencem à linguagem ubíqua; não são nomes de classes ou funções. Em políticas, o disparo por comando (e não só por evento) é uma simplificação do método. | [event-storming.md](event-storming.md#6-políticas) |
| PD-07 | Os nomes dos contextos (Estudo, Conversa, Integração, Apresentação) eram **candidatos** na #3; a issue #4 os **confirmou** em [contextos-delimitados.md](contextos-delimitados.md), sujeitos à aprovação do responsável. | [event-storming.md](event-storming.md#4-catálogo-de-eventos), [agregados-e-invariantes.md](agregados-e-invariantes.md#1-agregados-candidatos) |
| PD-08 | As histórias mostram **Tutor** e **Study API** como atores (sistemas); a tool MCP aparece como referência, não como ator, para manter o nível de abstração. | [storytelling.md](storytelling.md#1-notação-e-método) |
| PD-09 | `QuestaoRespondida` e `RespostaCorrigida` ocorrem na mesma transação (o par é conceitualmente dois eventos, e a gravação é atômica: RNF-06). | EV-06, EV-07, NM-01 |
| PD-10 | As questões de um simulado são distintas entre si. | INV-26 |
| PD-11 | `finished_at`, `score_pct` e `estimated_scaled_score` do simulado são preenchidos juntos e só pela submissão. | INV-33 |
| PD-12 | Rejeições (404, 409, 422) são respostas de erro, não eventos de domínio. | [event-storming.md](event-storming.md#1-método-e-limitações), PO-09 |
| PD-13 | No simulado, os eventos por questão (`QuestaoRespondida`, `RespostaCorrigida`, `RevisaoAgendada`) acontecem **na submissão**, não à medida que o aluno responde no chat. | CM-10 |
| PD-14 | **Propriedade dos dados e ausência de Shared Kernel.** Cada contexto acessa apenas os dados que são seus; nenhum código ou schema de domínio é compartilhado entre contextos; o PostgreSQL é uma instância de infraestrutura compartilhada, não um modelo compartilhado. Se o Estudo e o Mem0 usam o mesmo banco e as mesmas credenciais é a D-21. | [contextos-delimitados.md](contextos-delimitados.md#8-mapeamento-dos-serviços-do-docker-compose), FN-06, D-21 |
| PD-15 | **Integração e Apresentação sem modelo de domínio.** A Integração é sem estado e sem regras (só traduz) e a Apresentação só exibe e repassa; por isso nenhuma tem agregados, eventos, comandos nem invariantes do catálogo. O estado do navegador (`user_id` e `thread_id`) é estado de interface. | [contextos-delimitados.md](contextos-delimitados.md#2-como-os-contextos-foram-confirmados) |
| PD-16 | **Equipe de uma pessoa.** Os padrões de relacionamento do Context Map descrevem acoplamento de modelo e de contrato, não negociação entre equipes (a equipe é de uma pessoa, issue #5); os contextos são desenhados como se tivessem donos distintos, para manter os modelos independentes. | [contextos-delimitados.md](contextos-delimitados.md#4-context-map) |

16 premissas (PD-01 a PD-16).

## 3. Como as perguntas alimentam o refinamento

| Issue | Perguntas a levar ao refinamento |
|---|---|
| #3 (esta issue) | D-18 |
| #4 (Bounded Contexts) | D-15, D-17; impacto de fronteira também em D-01, D-02, D-10, D-13, D-16, D-19, D-20, D-21 e D-22 |
| #5 (estilo arquitetural) | D-23, D-24 |
| #6 (HLD, C4) | D-20, D-21 |
| #7 (ADRs) | D-15, D-16, D-17, D-20, D-21 |
| #9 (threat model) | D-10, D-21 |
| #10 (DAS e aprovação da Fase 0.5) | D-18 |
| #12 (F1-02, esqueleto da study-api) | D-23 |
| #24 (F1-14, fitness functions) | D-23, D-24 |
| #11 (F1-01, `exam_spec`) | Q-01, D-07 |
| #13 (F1-03, modelo) | D-02, D-14 |
| #14 (F1-04, schemas) | D-02, D-09 |
| #15 (F1-05, seleção) | D-03 |
| #16 (F1-06, Leitner) | D-04, D-16 |
| #17 (F1-07, simulado, nota e prontidão) | D-06, D-09, D-11, Q-09 |
| #18 (F1-08) e #23 (F1-13) | D-12 |
| #19 (F1-09, `/users` e tópicos) | D-02, D-12 |
| #20 (F1-10, respostas) | D-03, D-08, D-12 |
| #21 (F1-11, simulado) | D-07, D-08, D-09, D-10, D-11, D-13, D-16, Q-04 |
| #22 (F1-12, progresso) | D-05, D-06, D-19 |
| #25 (F1-15, fechamento) | D-16 |
| #27 (F2-02, tools) | D-13 |
| #30 (F3-02, memória longa) | D-21 |
| #33 (F3-05, grafo) | D-01, D-14, D-15 |
| #34 (F3-06, endpoints HTTP) | D-01, D-15, D-19, D-20, D-22 |
| #39 (F5-01, rotas de proxy) | D-22 |
| #40 (F5-02, chat) | D-01 |
| #41 (F5-03, painel) | D-09, D-19 |
| #43 (F6-01, init do Postgres) e #44 (F6-02, compose) | D-21 |
| #55 (EXT-04, autenticação) | D-10 |
