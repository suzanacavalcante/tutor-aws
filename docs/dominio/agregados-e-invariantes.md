# Agregados candidatos e invariantes

Propósito: identificar os **agregados candidatos** do Tutor AWS e as **invariantes** que cada um protege, para que a Fase 1 as transforme em testes. Responde à issue #3 (F0.5-03). Os agregados vêm do agrupamento de comandos e eventos do [Event Storming](event-storming.md#9-agregados-resumo); os termos, do [glossário](glossario.md).

> **Entrada para os testes da Fase 1.** Cada invariante abaixo traz um *critério de teste* e a(s) issue(s) F1-xx onde ele deve virar teste (coluna "Issues"). Os agregados são **candidatos**: a forma final é decisão da implementação (F1-03, #13) e do LLD (F1-15, #25). As issues F1-xx **não foram editadas** por este trabalho; o vínculo está aqui e na tabela da [seção 5](#5-invariantes-por-issue-da-fase-1), e a incorporação ao corpo ou aos comentários das issues é uma ação separada, a cargo do responsável (issue #3).

Convenções:

- **Origem** cita o requisito, a regra de negócio (RN-xx), a restrição (RC-xx) ou a issue que fixa a invariante. Quando a invariante é **interpretação** ou **proposta** (não vem literal das fontes), vem marcada e remetida a uma premissa (PD-xx) ou pergunta em aberto (D-xx, Q-xx) em [duvidas-em-aberto.md](duvidas-em-aberto.md).
- **Tipo de teste:** *unit* (função pura, sem I/O), *integração* (API com banco), *contrato* (schema ou JSON bruto), *arquitetura* (fitness function), *eval* (cenário do eval, Fase 4).
- Os códigos HTTP (404, 409, 422) são os dos requisitos (RF-13).

## 1. Agregados candidatos

```mermaid
classDiagram
    class User {
        <<Aggregate>>
        +id
        +name
        +exam_date
        +level
    }
    class Question {
        <<Aggregate>>
        +id
        +domain
        +topic
        +options
        +correct_keys
        +why_wrong
        +explanation
    }
    class Attempt {
        <<Aggregate>>
        +id
        +user_id
        +question_id
        +selected
        +correct
        +answered_at
        +mock_exam_id
    }
    class ReviewState {
        <<Aggregate>>
        +user_id
        +question_id
        +box
        +due_at
    }
    class MockExam {
        <<Aggregate>>
        +id
        +user_id
        +question_ids
        +unscored_question_ids
        +started_at
        +kind
        +status
        +deadline_at
        +finish_mode
        +finished_at
        +score_pct
        +estimated_scaled_score
    }
    Attempt ..> User : user_id
    Attempt ..> Question : question_id
    Attempt ..> MockExam : mock_exam_id opcional
    ReviewState ..> User : user_id
    ReviewState ..> Question : question_id
    MockExam ..> User : user_id
    MockExam ..> Question : question_ids
```

Os atributos do diagrama são os principais, não a lista completa de campos (`kind`, `status`, `deadline_at` e `finish_mode` do `MockExam` são propostas das decisões de 2026-11-23, nomes a definir na #13; `unscored_question_ids`, o marcador das 15 não pontuadas do simulado completo (RN-10), é proposta da #73, e como o progresso separa as tentativas não pontuadas (campo na tentativa ou junção com o simulado) fica para a #13, que tem como opção recomendada pelo Tech Lead (não decidida) uma tabela de itens do simulado (`mock_exam_id`, `position`, `question_id`, `scored`) no lugar de `question_ids` mais `unscored_question_ids`; o registro de questão servida da D-26, de 2026-11-25, fica no AG-03 ou numa entidade nova, com nome definido na #13) (a lista completa é a de F1-03, #13; as chaves de referência são `user_id`, `question_id` e `mock_exam_id`). As setas tracejadas são **referências por identificador** (como as chaves estrangeiras de F1-03, #13), não composição: nenhum agregado guarda o objeto de outro.

| ID | Agregado candidato | Raiz (código) | Identidade | Contexto (confirmado na #4) | Comandos e eventos ([event-storming.md](event-storming.md)) | Issues de implementação |
|---|---|---|---|---|---|---|
| AG-01 | **Aluno** | `User` | `id` (referenciado como `user_id`) | Estudo | CM-04 `CadastrarAluno`, CM-12 `AlterarPerfil`; EV-04, EV-13 | F1-03 (#13), F1-09 (#19) |
| AG-02 | **Questão** | `Question` | `id` (referenciado como `question_id`; estável) | Estudo | CM-01, CM-05; EV-01, EV-05 | F1-03 (#13), F1-08 (#18), F1-13 (#23) |
| AG-03 | **Tentativa** | `Attempt` | `id` (com referências `user_id`, `question_id` e, se houver, `mock_exam_id`) | Estudo | CM-06, CM-07, CM-10; EV-06, EV-07 | F1-03 (#13), F1-10 (#20) |
| AG-04 | **Estado de revisão** | `ReviewState` | (`user_id`, `question_id`) | Estudo | CM-08; EV-08 | F1-03 (#13), F1-06 (#16), F1-10 (#20) |
| AG-05 | **Simulado** | `MockExam` | `id` (referenciado como `mock_exam_id`) | Estudo | CM-09, CM-10; EV-09, EV-10 | F1-03 (#13), F1-07 (#17), F1-11 (#21) |
| AG-06 | **Conversa** | `ShortMemory` (port) | `thread_id` | Conversa | CM-02; EV-02 | F3-01 (#29) |
| AG-07 | **Memória longa do aluno** | `LongMemory` (port) | `user_id` | Conversa | CM-03, CM-11; EV-03, EV-12 | F3-02 (#30) |

AG-06 e AG-07 são candidatos **fracos**: são portas de infraestrutura (Redis e Mem0), não agregados no sentido tático do DDD. Entram aqui para completar o mapa de comandos e eventos; a issue #4 propõe que a Conversa não tem agregado de domínio, só portas ([contextos-delimitados.md, seção 2](contextos-delimitados.md#2-como-os-contextos-foram-confirmados)).

Não são agregados:

| Conceito | Papel | Por quê |
|---|---|---|
| **Exame** (`exam_spec.py`) | Configuração (objeto de valor global): domínios, pesos, total, duração, nota de aprovação, escala | Valores constantes e únicos (RN-01); não têm ciclo de vida nem identidade; sua invariante é INV-51. F1-01 (#11) |
| **Banco de questões** | Coleção de AG-02 carregada do seed | É a reunião das questões, não uma raiz com regras próprias além de INV-09 |
| **Progresso** e **Prontidão** | Modelos de leitura derivados de Tentativa e Estado de revisão | Calculados na consulta (agregação em SQL, F1-12, #22), sem estado próprio (PD-04) |
| **Serviços de domínio** (`rules.py`) | Funções puras entre agregados: `pick_next_questions`, `update_leitner`, `next_due`, `mock_exam_composition`, `grade`, `score_exam`, `readiness` | Regras que atravessam mais de um agregado ou não pertencem a nenhum (F1-05 a F1-07) |

### Notas de modelagem (propostas, a decidir no LLD)

- **NM-01. Uma resposta, dois agregados, uma transação.** Responder grava um `Attempt` (AG-03) e atualiza um `ReviewState` (AG-04) de forma atômica (RNF-06, issue #20). A diretriz de DDD "uma transação, um agregado" é relaxada aqui de propósito, porque a consistência entre os dois é requisito. Alternativa a avaliar no LLD (F1-15, #25): tratar o par como um só agregado ("estudo da questão pelo aluno"). Registrar a escolha em ADR se mudar o desenho.
- **NM-02. Submissão de simulado atravessa AG-05, AG-03 e AG-04.** O `MockExam` guarda só `question_ids`; as respostas viram `Attempt` (com `mock_exam_id`) na submissão, tudo ou nada (INV-29). O `MockExam` é a raiz que decide se a submissão é aceita (INV-27).
- **NM-03. A `Question` é somente leitura em execução.** Só o carregador do seed a altera (CM-01); o reporte de questão não a altera (INV-75). Se a equipe preferir tratá-la como dado de referência e não como agregado, as invariantes INV-04 a INV-09 continuam valendo como regras de validação do seed.
- **NM-04. A projeção pública é parte do contrato do agregado Questão.** `QuestionPublic` é uma visão sem os campos proibidos; INV-10 protege essa fronteira e não depende de nenhuma regra de negócio, só da forma dos schemas.

## 2. Invariantes dos agregados do Estudo

Cada linha é uma regra que **sempre** deve valer. O "critério de teste" é o que a issue da Fase 1 deve cobrir.

### AG-01 Aluno

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-01 | O nível é `iniciante` ou `intermediario`; qualquer outro valor é recusado com 422. | RF-01, RF-13 | contrato, integração | Criar aluno com `level="avancado"` retorna 422 e não grava; o schema `UserCreate` só aceita os dois valores. | F1-04 (#14), F1-09 (#19) |
| INV-02 | O nome do aluno é obrigatório e tem até 50 caracteres (decisão D-02). Detalhes da PD-21 (confirmada por delegação em 2026-11-25): contagem por caractere e não por byte, corte dos espaços nas pontas, e nome só com espaços é vazio. | RF-01, RF-13; D-02 (decisão de 2026-11-23) | contrato, integração | `POST /users` sem nome, com nome vazio ou com 51 caracteres retorna 422; com 50 caracteres é aceito; só espaços também retorna 422 (PD-21) e 51 caracteres acentuados contam como 51; o mesmo vale para `PATCH /users/{id}`. | F1-04 (#14), F1-09 (#19) |
| INV-03 | A data da prova é opcional; quando informada, no cadastro ou numa alteração, é uma data válida que não está no passado (hoje vale; fuso America/Sao_Paulo, com `now` injetado); inválida ou passada: 422. A data é alterável depois do cadastro, com essa mesma validação (D-47, decisão de quem responde pelo projeto de 2026-11-25). Sem data, os dias até a prova são nulos. | RF-01, RF-11; D-02, D-47 | integração | Criar com e sem `exam_date` retorna 201; data inválida ou de ontem retorna 422 e a de hoje é aceita; alterar a data por `PATCH` para hoje ou data futura é aceito, e para ontem retorna 422 sem alterar o cadastro; progresso de aluno sem data traz dias até a prova nulo. | F1-09 (#19), F1-12 (#22) |

### AG-02 Questão

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-04 | `correct_keys` não é vazio e está contido nas chaves de `options`. | RF-03, F1-13 | unit (validação do seed) | Para cada questão do seed, o teste falha apontando o `id` se houver chave correta fora das opções ou lista vazia. | F1-13 (#23) |
| INV-05 | `multi_select` é coerente com o número de chaves corretas (interpretação: verdadeiro se, e somente se, há mais de uma chave correta). | F1-13 (a regra "sse" é interpretação) | unit | Questão com 2 chaves corretas e `multi_select=false` (ou 1 chave e `true`) reprova no teste do seed. | F1-13 (#23) |
| INV-06 | `why_wrong` cobre todas as alternativas erradas e somente elas. | RF-03, F1-13 | unit | Alternativa errada sem motivo, ou motivo para a alternativa correta, reprova apontando o `id`. | F1-13 (#23) |
| INV-07 | Ids de questão são únicos; `domain` pertence ao `exam_spec`; `topic` pertence à lista fechada de tópicos do `exam_spec` e `difficulty` é `easy`, `medium` ou `hard` (D-12); campos obrigatórios (`explanation`, `source_ref` com URL válida, `topic`, `difficulty`) preenchidos; alternativas sem duplicata e sem texto vazio. | RF-03, F1-13 | unit | Cada violação reprova o teste do seed, apontando o `id` da questão. | F1-13 (#23) |
| INV-08 | Nenhuma questão do seed afirma valores de preço (nem limites numéricos que mudam com o tempo). | RN-08 | unit | A heurística de `$` e números monetários em `text` reprova a questão problemática; os limites numéricos dependem da revisão factual do responsável. | F1-13 (#23), F1-08 (#18) |
| INV-09 | O carregamento do seed é idempotente: rodar 2 vezes não altera a contagem e não apaga nem duplica tentativas. | RF-03, RNF-06 | integração | Carregar o seed duas vezes mantém a contagem de questões; tentativas existentes permanecem. | F1-08 (#18) |
| INV-10 | **Anti-vazamento:** a questão pública e qualquer resposta anterior à resposta do aluno (`questions/next`, `review-queue`, criação de simulado) **não contêm** `correct_keys`, `explanation` nem `why_wrong`. | RN-09, RNF-01, RC-04 | contrato, integração | Varrer recursivamente o JSON bruto das três respostas à procura das chaves proibidas (e do texto da explicação); o schema `QuestionPublic` não declara os campos. Introduzir um vazamento de propósito faz o teste falhar. | F1-04 (#14), F1-10 (#20), F1-11 (#21), F1-14 (#24) |
| INV-11 | Gabarito, explicação e motivo das erradas só são devolvidos **depois** da resposta, juntos, no resultado da resposta (`AnswerResult`); no resultado do simulado, o `submit` devolve por questão os mesmos campos logo depois da submissão (D-13, decidida em 2026-11-23). | RF-07, RN-09 | integração | Antes da resposta nenhum campo proibido; depois da resposta de `POST /users/{id}/answers`, todos os campos de `AnswerResult` presentes. | F1-10 (#20) |
| INV-64 | Uma questão **inativa** nunca é servida (nem no estudo avulso nem em simulado novo); as tentativas que apontam para ela permanecem. Corrigir o gabarito cria outra questão com `id` novo; texto ou explicação se corrigem no mesmo `id`. | RF-03, PD-05; D-37 (decisão por delegação, 2026-11-25) | unit, integração | Questão marcada como inativa não aparece em `questions/next` nem em simulado criado depois; as tentativas antigas continuam ligadas a ela; o seed com a questão nova não apaga tentativas. | F1-03 (#13), F1-08 (#18), F1-13 (#23) |
| INV-74 | **Rascunho de questão nunca é carregado.** O carregador lê só `seed/questions.json` e nunca carrega uma questão com o marcador de rascunho (`draft: true`): ignora a questão e registra um erro com o `id` (sem CI no MVP, o teste do seed sozinho não basta); os rascunhos ficam fora de `seed/`, e o teste do seed também recusa o marcador; uma questão só deixa de ser rascunho quando uma pessoa remove o marcador num PR aprovado. | RN-12; decisão de quem responde pelo projeto (2026-11-25, #80); marcador e pastas: ADR-0015 (aceito em 2026-11-26) | unit, integração | Seed com uma questão marcada como rascunho: o teste falha apontando o `id`; carga de um seed com uma questão marcada: a questão não é carregada, não aparece em `questions/next` nem em simulado criado depois, e o log traz o `id`; um arquivo de rascunhos fora de `seed/` não muda a contagem de questões depois da carga. | F1-08 (#18), F1-13 (#23) |
| INV-75 | **O reporte de questão não altera a questão.** Registrar um reporte grava só o reporte (aluno, questão, categoria, momento; registro à parte, nome na issue de implementação); a questão, as tentativas e o estado de revisão ficam iguais; corrigir é só por PR (D-37, INV-64). Só se reporta questão servida ao aluno no estudo avulso (D-26) ou com tentativa dele; questão de simulado em andamento, só depois da submissão (senão, 422); um reporte por aluno e questão (repetido: 409). | RF-35, RN-12; canal: tool `report_question` (D-61, 2026-11-26); regras de aceite do reporte: proposta do docs-architect, revisada e aprovada pelo Tech Lead em 2026-11-26 | integração | Antes e depois do reporte, a questão, a contagem de tentativas e o `ReviewState` são iguais; reporte de questão nunca servida nem respondida pelo aluno e de questão de simulado em andamento retorna 422; o segundo reporte da mesma questão pelo mesmo aluno retorna 409. | issue a abrir (reporte, RF-35) |

### AG-03 Tentativa

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-12 | A resposta (`selected`) só contém chaves existentes nas alternativas da questão; caso contrário, 422. | RF-06 | integração | Responder com chave inexistente retorna 422 e não grava tentativa. | F1-10 (#20) |
| INV-13 | Correção exata: seleção única acerta se igual à chave; múltipla escolha exige o **conjunto exato**, sem nota parcial; ordem irrelevante; duplicatas tratadas; chave inexistente com resultado definido. | RF-06, RN-04 | unit | Casos: única certa e errada; múltipla exata; parcial (errada); ordem trocada (certa); duplicatas; chave fora das opções. | F1-07 (#17) |
| INV-14 | O campo `correct` é produzido **somente** pela função pura `grade`; o LLM nunca corrige. | RC-04, RF-06, RNF-15 | unit, integração | `grade` não faz I/O e recebe só dados; teste do endpoint `answers` com `grade` espionada: `correct` vem do retorno de `grade`. | F1-07 (#17), F1-10 (#20) |
| INV-15 | Cada resposta grava a `Attempt` e atualiza o `ReviewState` na **mesma transação**: ou os dois, ou nenhum. | RNF-06, F1-10 | integração | Falha injetada entre as duas gravações deixa 0 gravações parciais (premissa P-11 de [../requisitos.md](../requisitos.md#91-premissas-assumidas)). | F1-10 (#20) |
| INV-16 | A tentativa é histórico de estudo **imutável** (só se acrescenta). | PD-05 (premissa) | integração | O repositório de tentativas não expõe atualização nem remoção; responder de novo cria outra tentativa. | F1-03 (#13) |
| INV-17 | Enquanto um simulado está **em andamento**, responder a uma questão dele pelo endpoint avulso retorna 409 e não grava, mesmo na primeira resposta; terminado o simulado, a questão volta ao estudo avulso. Responder de novo a mesma questão de simulado já respondida também retorna 409. | RF-10, RN-06; D-08 (decisão de 2026-11-23) | integração | `POST /users/{id}/answers` para questão de simulado em andamento retorna 409 e a contagem de tentativas não muda; depois de finalizado o simulado, a mesma chamada é aceita. Duas respostas concorrentes à mesma questão de simulado: uma grava, a outra retorna 409 (QA-11, P-11). Simulado abandonado libera a trava das questões (D-50). | F1-10 (#20), F1-11 (#21) |
| INV-63 | No estudo avulso, uma resposta só é aceita se a questão foi **servida a esse aluno e o registro está aberto** (`QuestaoServida`, criado ou renovado por `next_questions`, sem expiração); resposta repetida ou sem registro servido retorna **409** e não grava. | RF-06, RF-07; D-26 (decisão por delegação, 2026-11-25); guarda A3 (ADR-0013) | integração | Responder sem `next_questions` antes: 409; responder duas vezes à mesma questão servida: a segunda retorna 409 e a contagem de tentativas não muda; questão servida a outro aluno: 409; nova entrega renova o registro. | F1-03 (#13), F1-10 (#20) |
| INV-66 | O tempo por questão existe só no estudo avulso e é `answered_at − served_at` do registro de questão servida, medido pela Study API; no simulado só há a duração total (`finished_at − started_at`). | RF-28; D-53 (decisão por delegação, 2026-11-25) | unit, integração | Com `now` injetado, o tempo da resposta avulsa é a diferença exata; tentativa de simulado sem tempo por questão; o progresso traz a média por tópico. | F1-03 (#13), F1-10 (#20), F1-12 (#22) |

### AG-04 Estado de revisão

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-18 | **Acertou: sobe uma caixa**, até o teto (5, proposta da issue #16). No teto, continua no teto. | RN-02, RF-08 | unit | `update_leitner(box, correct=True)` para cada caixa de 1 a 5. | F1-06 (#16) |
| INV-19 | **Errou: volta para a caixa 1**, inclusive errando na caixa mais alta. | RN-02, RF-08 | unit | `update_leitner(box, correct=False)` retorna 1 para qualquer caixa. | F1-06 (#16) |
| INV-20 | A caixa está entre 1 e o teto; valor fora disso é erro claro, e o banco impede (check). | F1-06, F1-03 | unit, integração | `update_leitner(0, ...)` e `update_leitner(6, ...)` falham com erro claro; inserir `box=0` no banco viola o check. | F1-06 (#16), F1-03 (#13) |
| INV-21 | A próxima revisão é `now + intervalo(caixa)`, com `now` injetado; mesma entrada, mesma saída. | RN-02, RNF-15 | unit | `next_due(box, now)` com datas fixas, sem relógio global. | F1-06 (#16) |
| INV-22 | Existe no máximo um estado de revisão por (aluno, questão). | F1-03 | integração | Inserir um segundo `ReviewState` com o mesmo par viola a unicidade. | F1-03 (#13) |
| INV-23 | Toda tentativa (avulsa ou de simulado) atualiza o estado de revisão da questão para aquele aluno. Na primeira resposta, sem estado anterior, parte-se da caixa 1 (`CAIXA_INICIAL`) e a regra normal se aplica: errou, fica na caixa 1 e volta em 1 dia; acertou, vai à caixa 2 e volta em 2 dias. As 15 questões não pontuadas seguem a mesma regra (RN-10). | RF-08, RF-10; D-04 (decisão de 2026-11-23) | integração | Após `answers` e após `submit`, o `ReviewState` existe e reflete o acerto ou o erro; primeira resposta errada: caixa 1 e `due_at` em 1 dia; primeira certa: caixa 2 e `due_at` em 2 dias (intervalos propostos na #16). | F1-10 (#20), F1-11 (#21) |

### AG-05 Simulado

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-24 | A composição soma **exatamente** o total, pelo método do maior resto, com desempate determinístico. | RN-05, RF-09 | unit | 65 com os pesos oficiais; totais 1 e 3; pesos iguais; a soma é sempre o total. | F1-07 (#17) |
| INV-25 | O simulado completo só existe com pelo menos 65 questões no banco; abaixo disso, a criação do completo retorna 409 e só o simulado de domínio fica disponível. O de domínio tem 10 questões, ou todas as disponíveis do domínio se houver menos. | RN-05, RF-09; Q-04 e D-51 (decisões de produto por delegação, 2026-11-25) | integração | Banco com 64 questões: criar o completo retorna 409 com mensagem clara e criar o de domínio é aceito; com 65, o completo é criado; domínio com 6 questões: o de domínio traz as 6. | F1-11 (#21) |
| INV-26 | As questões de um simulado são **distintas**; dentro de cada domínio, são sorteadas com `seed`, preferindo as que o aluno menos viu (nunca vistas primeiro, depois as vistas há mais tempo; "vista" é "respondida", PD-24), sem usar revisão vencida como critério; as 15 não pontuadas saem do mesmo sorteio, com posições embaralhadas. | PD-10 e PD-24 (confirmadas por delegação em 2026-11-25); D-11 (decisão de 2026-11-23) | unit, integração | O simulado criado não repete `question_id`; mesma `seed` e mesmo histórico dão o mesmo simulado; questões nunca respondidas vêm antes das respondidas; revisão vencida não muda a ordem. | F1-07 (#17), F1-11 (#21) |
| INV-27 | Um simulado **finalizado não aceita nova submissão**: 409, sem alterar nada (número de tentativas igual). | RF-10, RN-06, RNF-06, QA-11 | integração | Submeter duas vezes o mesmo simulado: a segunda retorna 409; a contagem de `Attempt` não muda. Duas submissões concorrentes do mesmo simulado: exatamente uma é aceita, a outra retorna 409, e há uma única `Attempt` por questão (QA-11, P-11). | F1-11 (#21) |
| INV-28 | Só se aceitam respostas de questões **pertencentes ao simulado**; outras, 422. | F1-11 | integração | Submeter resposta para questão fora do simulado retorna 422. | F1-11 (#21) |
| INV-29 | A submissão é **tudo ou nada**. | RNF-06, F1-11 | integração | Falha injetada no meio da gravação deixa 0 tentativas gravadas e o simulado não finalizado (premissa P-11). | F1-11 (#21) |
| INV-30 | Questões em branco contam como erradas, no percentual de acerto e na nota estimada. | F1-11 (política proposta), Q-04, D-03 (decisão de 2026-11-23); coerente com o [guia do exame](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/cloud-practitioner-02.html), conferido em 2026-11-23: "Unanswered questions are scored as incorrect; there is no penalty for guessing" | unit, integração | Submissão com questões em branco, manual ou automática ao fim do prazo: as em branco contam como erradas. O aviso "faltam N, quer voltar ou entregar assim?" é do Tutor (eval). | F1-11 (#21) |
| INV-31 | A nota estimada fica entre `SCALE_MIN` e `SCALE_MAX` (100 e 1000), é o mapeamento linear da proporção de acertos e exige `total > 0`. | RN-03, RC-03 | unit | `score_exam`: 0 acertos, todos, limites e arredondamento; `total=0` é erro claro. Valores exatos dos extremos a confirmar em F1-07. | F1-07 (#17) |
| INV-32 | Toda nota de simulado vem acompanhada do aviso textual de que é estimativa. | RC-03 | contrato, integração | `MockExamResult` sempre contém o aviso; teste do schema e da resposta de `submit`. | F1-04 (#14), F1-11 (#21) |
| INV-33 | `finished_at`, `score_pct` e `estimated_scaled_score` são preenchidos **juntos** e somente pela submissão (manual ou automática ao fim do prazo; `estimated_scaled_score` só no simulado completo, D-09, D-51). | PD-11 (ajustada por delegação em 2026-11-25, derivada de #13) | integração | Simulado recém-criado: os três nulos; após a submissão: os três preenchidos no completo; no de domínio, `estimated_scaled_score` fica nulo (D-51). Garantir por CHECK no banco seria ampliação de escopo de F1-03 (#13), a decidir no LLD. | F1-11 (#21) |
| INV-34 | As tentativas de um simulado são gravadas com `mock_exam_id`. | RF-10, F1-11 | integração | Após a submissão, cada `Attempt` do simulado tem o `mock_exam_id` correto. | F1-11 (#21) |
| INV-53 | O simulado **completo** tem prazo (`deadline_at` = início mais a duração do exame em `exam_spec`, sempre 90 minutos), contado pelo servidor com `now` injetado: vencido o prazo, a `agent-api` envia o rascunho sozinha (tarefa periódica, `finish_mode` automático) e **não** há envio manual: a tolerância de 2 minutos vale só para o envio automático da `agent-api` (`finish_mode` automático); depois do prazo, o envio manual é recusado com 409 (D-07), e o automático, depois do prazo mais 2 minutos; sem envio automático até lá, o simulado vira abandonado. O simulado de domínio não tem prazo. | RF-29; D-07 (decisão de 2026-11-23); D-49 (decisão por delegação, 2026-11-25; ADR-0014) | unit, integração | Com `now` antes do prazo o envio é aceito; envio manual depois do prazo: 409; automático até o prazo mais 2 minutos: aceito; depois: 409, e o simulado fica abandonado no próximo acesso; simulado de domínio sem `deadline_at`. | F1-11 (#21), F1-03 (#13) |
| INV-54 | Um aluno tem no máximo **um** simulado completo em andamento; pode ter vários de domínio em andamento. Simulado abandonado não conta. | D-07 (decisão de 2026-11-23); D-50 (decisão de produto por delegação, 2026-11-25) | integração | Criar um segundo simulado completo com o primeiro em andamento é recusado; criar dois de domínio é aceito; com o primeiro completo abandonado, um novo completo é aceito. | F1-11 (#21) |
| INV-55 | O resultado traz o percentual de acerto **por domínio com uma faixa** (forte, atenção ou fraco) e o aviso de baixa amostra; **não** traz nota de 100 a 1000 por domínio; a nota estimada é só do simulado completo e só sobre as questões pontuadas; o simulado de domínio traz percentual e faixa, sem nota estimada nem "aprovado". | RF-10, RN-03; D-09 (decisão de 2026-11-23); D-51 (decisão de produto por delegação, 2026-11-25); cortes: PD-19 (confirmada) | unit, contrato | O schema de resultado não declara nota por domínio; as faixas mudam nos cortes; domínio com poucas questões leva o aviso. | F1-04 (#14), F1-07 (#17), F1-11 (#21) |
| INV-56 | A Study API só aceita a submissão se o simulado pertence ao `user_id` da rota; caso contrário, 404. Isso não impede quem digita o id de outro aluno (RC-07, AM-01). | RF-10; D-10 (decisão de 2026-11-23) | integração | `POST /users/{a}/mock-exams/{id}/submit` com simulado do aluno `b` retorna 404 e nada é gravado. | F1-11 (#21) |
| INV-59 | Um simulado não contém questão de outro simulado do mesmo aluno que esteja em andamento. **Exceção:** o simulado completo pode conter questões de simulados de domínio em andamento do mesmo aluno; dentro de cada domínio, essas questões ficam por último na escolha e só entram quando faltam livres (a ordem é proposta do docs-architect, revisada e aprovada pelo Tech Lead em 2026-11-26). A trava continua valendo entre simulados de domínio e para o simulado de domínio criado com um completo em andamento. | D-11, D-08 (decisões de 2026-11-23); exceção: decisão de quem responde pelo projeto (2026-11-25, #80), que aceita o custo de o aluno ver no simulado de domínio a resposta de uma questão que reencontra no completo; com os dois em andamento, submeter o simulado de domínio revela o gabarito de questões ainda abertas no completo, e a INV-73 as conta como repetidas | integração | Dois simulados de domínio em andamento não compartilham `question_id`; simulado de domínio criado com um completo em andamento não usa as questões do completo; completo criado com um simulado de domínio em andamento: com questões livres suficientes, nenhuma sobreposição; sem elas, usa as do simulado de domínio e é criado; a mesma `seed`, com o mesmo histórico e os mesmos simulados em andamento, dá o mesmo completo; terminado um simulado, as questões voltam a poder ser sorteadas. | F1-11 (#21) |
| INV-61 | O resultado de um simulado finalizado não muda depois; o simulado grava como terminou (manual, automático ou abandonado); o abandonado não grava tentativas e descarta o rascunho. | D-13, D-07; PD-23 (confirmada por delegação em 2026-11-25); D-50 | integração | Reler o resultado depois de novas tentativas avulsas dá o mesmo resultado; o modo de término fica gravado. | F1-11 (#21) |
| INV-67 | O simulado **completo** tem 65 questões: 50 **pontuadas**, distribuídas pelos pesos oficiais (maior resto: 12, 15, 17 e 6 por domínio), e 15 **não pontuadas**, também pelos pesos oficiais (maior resto sobre 15: 4, 4, 5 e 2), o que dá 16, 19, 22 e 8 por domínio nas 65. O simulado de domínio não tem questão não pontuada. | RF-09, RN-05, RN-10; decisão de 2026-11-23 (#73); D-57 (decidida em 2026-11-25); D-51 | unit, integração | Composição do completo: 50 pontuadas com 12, 15, 17 e 6 por domínio mais 15 não pontuadas com 4, 4, 5 e 2, total 65; simulado de domínio sem não pontuadas. | F1-07 (#17), F1-11 (#21) |
| INV-68 | As 15 não pontuadas são escolhidas **na criação**, pela Study API, no mesmo sorteio das pontuadas e com posições embaralhadas, e ficam gravadas no simulado (`unscored_question_ids`, proposta); o marcador não muda depois da criação, nem na submissão nem no abandono. | RF-09, RN-10; D-11 (decisão de 2026-11-23) | unit, integração | Mesma `seed` e mesmo histórico dão as mesmas 15 nas mesmas posições; o marcador lido depois da submissão é o gravado na criação; o repositório não expõe alteração do marcador. | F1-03 (#13), F1-07 (#17), F1-11 (#21) |
| INV-69 | Antes da submissão, o marcador de não pontuada **não sai do Estudo**: nem em `MockExamPublic`, nem no progresso, nem em mensagem de erro; depois da submissão, `MockExamResult` identifica as 15, com o feedback de todas as 65. | RN-10, RNF-01, FN-01; D-13 (decisão de 2026-11-23) | contrato, integração | O schema `MockExamPublic` não declara o marcador; varredura do JSON bruto da criação do simulado e do progresso sem ele; o resultado identifica exatamente as 15 gravadas. | F1-04 (#14), F1-11 (#21), F1-14 (#24) |
| INV-70 | No simulado completo, o percentual de acerto, a nota estimada, o resultado por domínio e o "aprovado" são calculados **só sobre as 50 pontuadas** (as em branco contam como erradas, INV-30); as 15 não pontuadas são corrigidas por `grade`, gravadas como tentativas com `mock_exam_id` e atualizam o estado de revisão (INV-23). | RF-10, RC-03, RN-03, RN-10; D-52 item 2 (decisão de 2026-11-25) | unit, integração | Trocar o acerto de uma não pontuada não muda o percentual, a nota estimada nem o resultado por domínio; cada não pontuada respondida tem `Attempt` com `mock_exam_id` e `ReviewState` atualizado. | F1-07 (#17), F1-11 (#21) |
| INV-71 | A criação do simulado completo sem questões ativas suficientes responde 409 com um motivo estável (`bank_too_small` ou `domain_short`, nomes propostos), os domínios em falta e quantas faltam em cada um (precedência: `bank_too_small`, depois `domain_short`), sem detalhe interno, e grava um log estruturado com o motivo, os domínios, as faltas e o `bank_version`, sem nome do aluno. Nada é criado. Questões em simulados de domínio em andamento nunca causam a recusa (exceção da INV-59). | RF-31, Q-04, RF-13; D-58 (decidida em 2026-11-25; mecanismo: proposta do docs-architect, revisada e aprovada pelo Tech Lead em 2026-11-25); sem `questions_locked` desde a decisão de quem responde pelo projeto de 2026-11-25 (#80) | integração | Banco com 64 questões: `bank_too_small`; banco com 65 ou mais e um domínio abaixo de 16, 19, 22 ou 8: `domain_short` com o domínio e a falta; dois domínios curtos: os dois aparecem; nos dois casos, 409, nenhum simulado criado e o log com `bank_version`; com as questões de um domínio em simulados de domínio em andamento, o completo é criado. | F1-11 (#21) |
| INV-72 | O teste do seed falha se um domínio tiver menos questões ativas que a composição das 65 (16, 19, 22 e 8) e avisa, sem falhar, abaixo da meta de 130 (32, 38, 44 e 16); o carregador registra no startup a cobertura por domínio contra esses mínimos. Os mínimos derivam de `exam_spec` e da composição, não de números soltos. | RF-03, RF-31; D-58 (decidida em 2026-11-25); D-54 | unit, integração | Seed com um domínio uma questão abaixo do mínimo do lote 1: o teste falha apontando o domínio; seed entre o mínimo e a meta: passa com aviso; questão inativa (INV-64) não conta. | F1-08 (#18), F1-13 (#23) |
| INV-73 | **Questões repetidas no simulado completo:** a contagem é o número de questões pontuadas do simulado com ao menos uma tentativa do mesmo aluno fora dele; a Study API a calcula na transação da submissão e a grava com o resultado (imutável, INV-61); a partir do limiar (10 das 50 pontuadas, D-59; constante ajustável), a nota estimada leva também "estimativa menos confiável: questões repetidas". O LLM não calcula nem altera a contagem. | RF-32, RC-03; decisão de quem responde pelo projeto (2026-11-25, #80); limiar: D-59 | unit, integração | Aluno sem histórico: 0; tentativas avulsas anteriores em 12 das pontuadas: 12; tentativa anterior numa questão que é não pontuada neste simulado: não conta; questão do completo respondida num simulado de domínio submetido durante o completo conta como repetida; 9 repetidas sem o rótulo e 10 com ele; reler o resultado depois de novas tentativas dá a mesma contagem. | F1-07 (#17), F1-11 (#21) |

## 3. Invariantes do exame, dos serviços de domínio e dos modelos de leitura

### Seleção de questões (`pick_next_questions`)

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-35 | **Ordem de prioridade:** (1) revisões vencidas (`due_at <= now`), (2) domínios com menor percentual de acerto (por domínio, usando todas as tentativas pontuadas: o acerto da D-52 item 1; as 15 não pontuadas não entram, D-52 item 2), (3) o restante; aluno sem histórico de estudo cai em distribuição pelos pesos. | RF-05, RN-07; D-52 item 2 | unit | Revisões vencidas vêm primeiro; sem revisões, o domínio mais fraco; aluno novo, pesos; resposta a questão não pontuada não altera a ordem dos domínios. | F1-05 (#15) |
| INV-36 | Nunca devolve a questão recém-respondida (`last_question_id`), nem duplicatas, nem questão de simulado em andamento (D-08); respeita os filtros de domínio e tópico; devolve até `n`; sem questões disponíveis, lista vazia sem erro. | RF-05, RF-04, RN-07 | unit | `n` maior que o disponível; filtros; lista vazia; ausência de duplicatas; questões de simulado em andamento excluídas, e de simulado finalizado de volta. | F1-05 (#15), F1-10 (#20) |
| INV-37 | Determinística e sem I/O: mesma `seed` e mesmo `now`, mesmo resultado. | RF-05, RNF-15 | unit | Duas chamadas com a mesma `seed` retornam a mesma lista; cobertura de ramos de 100%. | F1-05 (#15) |

### Progresso e prontidão

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-38 | Domínios do exame sem tentativas **aparecem** com 0 respondidas (não somem). As respondidas por domínio contam só as questões pontuadas; as respondidas por tópico incluem as não pontuadas. | RF-11; D-52 item 2 | integração | Aluno novo: todos os domínios do `exam_spec` presentes com 0 respondidas. | F1-12 (#22) |
| INV-39 | Dias até a prova nulo sem data; prova no passado tratada sem valor enganoso. | RF-11 | integração | Aluno sem data e aluno com prova passada têm resposta definida e documentada. | F1-12 (#22) |
| INV-40 | A prontidão é uma regra pura que devolve só `inicial`, `em_progresso` ou `quase_pronto`, com casos de borda (sem data, prova passada). Os limiares são decisão de F1-07 (Q-09). | RF-12 | unit | Um caso por faixa e por borda. | F1-07 (#17), F1-12 (#22) |
| INV-52 | **Ponto fraco** (D-06): por tópico, no mínimo 3 respostas e acerto abaixo de 70%; por domínio, no mínimo 10 respostas e acerto abaixo de 70%; a lista vem do pior ao melhor; o Tutor recebe no máximo 3; com poucos dados, a resposta é "ainda sem dados suficientes". As constantes são ajustáveis (PD-18, ajustada e confirmada por delegação em 2026-11-25). O ponto fraco por tópico segue o percentual por tópico, que inclui as 15 não pontuadas; o ponto fraco por domínio usa só as pontuadas (item 2 da D-52, decisão de quem responde pelo projeto de 2026-11-25). | RF-11; D-06 (decisão de 2026-11-23); D-52 item 2 | unit | Casos nos limites: 2 e 3 respostas por tópico, 9 e 10 por domínio, 69% e 70%; ordenação; corte em 3; aluno sem dados; resposta a questão não pontuada conta no tópico e não conta no domínio. | F1-07 (#17), F1-12 (#22) |
| INV-57 | A **taxa de aprovação nos simulados** é simulados aprovados dividido por simulados finalizados; uma questão não pontuada nunca entra; sem simulado finalizado, não há taxa; simulado abandonado não entra; "aprovado" só existe no simulado completo. Não é o percentual de acerto por tópico ou por domínio nem o acerto geral. | RF-11, RF-20; D-05 (decisão de 2026-11-23); PD-20 (confirmada); D-50, D-51 e D-52 itens 1 e 3 (decisões de produto por delegação, 2026-11-25); D-52 item 2 (quem responde pelo projeto, 2026-11-25) | unit, integração | 10 simulados finalizados, 8 aprovados: 80%; nenhum finalizado: sem taxa; abandonados e simulados de domínio fora da conta. | F1-12 (#22) |
| INV-60 | O histórico de simulados (`mock_history`) traz só simulados **finalizados do próprio aluno**, do mais recente ao mais antigo, no máximo 10; o completo com percentual, nota estimada com o aviso e a contagem de questões repetidas com o rótulo (RF-32), o de domínio só com percentual e faixa; o simulado em andamento aparece à parte, com `deadline_at` e `server_time`. | RF-30; D-13; PD-22 e D-56 (por delegação, 2026-11-25; a D-56 é decisão de produto); D-49 | integração | O aluno A não vê simulado do aluno B; ordem decrescente; 11 simulados finalizados devolvem 10; simulado em andamento não entra na lista de finalizados. | F1-12 (#22) |
| INV-62 | A prévia da fila de revisão no progresso tem no máximo 5 itens (id da questão, domínio, tópico e `due_at`), sem texto de questão e sem campos proibidos; a contagem de revisões vencidas é a total. | RF-11, RNF-01; D-19 (decisão de 2026-11-23) | contrato, integração | Varredura do JSON bruto do progresso sem `correct_keys`, `explanation`, `why_wrong` nem texto de questão; com 7 vencidas: contagem 7 e 5 itens. | F1-12 (#22), F1-14 (#24) |

### Exame (valor global)

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-51 | Os pesos dos domínios do exame somam 100 e os ids de domínio são únicos; os domínios de `exam_spec` são os mesmos usados como `Literal` nos schemas. | RN-01, F1-01, F1-04 | unit, contrato | Teste de `exam_spec`: soma dos pesos = 100 e ids únicos; os valores de `Literal` dos schemas de entrada vêm de `DOMAINS`. A política para pesos que não somam 100 (normalizar ou rejeitar) é decisão de F1-07 (#17). | F1-01 (#11), F1-04 (#14) |

## 4. Invariantes de arquitetura (fitness functions) e da Conversa

### Arquitetura (Fase 1)

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-41 | A camada `domain` não importa `fastapi`, `sqlalchemy` nem `pydantic` (só biblioteca padrão: D-23, por delegação em 2026-11-25), nem módulos de infraestrutura ou API. | RNF-15, RC-05; D-23 | arquitetura | Análise de imports por `ast`; introduzir um import proibido faz o teste falhar. | F1-14 (#24) |
| INV-42 | `rules.py` não faz I/O nem usa relógio ou aleatoriedade globais; `now` e `seed` entram por parâmetro. | RNF-15 | arquitetura | Busca por `datetime.now()` e `random` global falha o teste. | F1-14 (#24) |
| INV-43 | Todo endpoint declara `response_model`. | RF-13 | arquitetura | Percorrer as rotas e falhar se alguma não declarar. | F1-14 (#24) |

### Conversa, memória curta e memória longa (fora da Fase 1: Fases 3 e 4)

Estas invariantes **não** são da Fase 1; ficam registradas para as issues da agent-api e do eval.

| ID | Invariante | Origem | Tipo | Issues |
|---|---|---|---|---|
| INV-44 | A memória curta nunca excede a janela de N mensagens, expira pelo TTL e isola conversas por `thread_id`. | RF-17, RNF-24 | unit (Redis fake) | F3-01 (#29) |
| INV-45 | Os fatos da memória longa têm escopo por `user_id` e **nunca** incluem gabarito nem conteúdo de questão. | RF-18 | unit (fake do `LongMemory`, para o escopo por `user_id`); "nunca gabarito" é melhor esforço, sem garantia estrutural; um cenário do eval pode cobri-lo (INV-50 trata do que o tutor diz, não do que a memória guarda) | F3-02 (#30), F3-05 (#33) |
| INV-46 | O `user_id` das chamadas às tools vem do sistema; um valor diferente emitido pelo modelo é sobrescrito num único ponto, o nó de guarda da `agent-api`; o `mcp-server` só valida presença e formato. | RNF-05, QA-06; D-27 (ADR-0013) | unit (LLM fake) | F3-05 (#33), F3-07 (#35) |
| INV-58 | **Modo cadastro** (D-01): sem `user_id` no `POST /chat`, só `create_user` é exposta; o id devolvido pela tool é lido pelo código, do resultado da tool e não do texto do LLM, guardado na sessão e devolvido na resposta; depois do cadastro, `create_user` deixa de ser exposta. | RF-15, RNF-05; D-01 (decisão de 2026-11-23) | unit (LLM fake) | F3-05 (#33), F3-06 (#34) |
| INV-65 | O `thread_id` é um UUID v4 gerado pela `agent-api` e gravado com o `user_id` que o criou; `POST /chat` e `GET /history/{thread_id}` com combinação diferente de `thread_id` e `user_id` retornam 404, sem revelar a existência. | RF-15, RF-17; D-44 (decisão por delegação, 2026-11-25) | integração | F3-06 (#34) |
| INV-47 | `tools_used` lista apenas as tools realmente executadas. | RF-15 | unit (LLM fake) | F3-05 (#33) |
| INV-48 | A mensagem do aluno é validada: não vazia e até `MAX_MESSAGE_CHARS` (premissa P-04: 2000). | RF-15, RNF-04 | integração | F3-06 (#34) |
| INV-49 | O laço ReAct para em `AGENT_MAX_ITERATIONS` (premissa P-04: 6) com erro claro. | RNF-05, RNF-24 | unit (LLM fake) | F3-05 (#33), F3-07 (#35) |
| INV-50 | O tutor nunca revela nem insinua o gabarito antes da resposta (garantia **estrutural** em INV-10; este é o teste de comportamento). | RF-16, RN-09 | eval | F4-01 (#36), F4-03 (#38) |

## 5. Invariantes por issue da Fase 1

Visão inversa: o que cada issue F1-xx deve cobrir em testes, derivada da coluna "Issues" das tabelas acima.

### Fase 1

| Issue | Invariantes que a issue deve cobrir em testes | Quantidade |
|---|---|---|
| F1-01 (#11) | INV-51 | 1 |
| F1-03 (#13) | INV-16, INV-20, INV-22, INV-53, INV-63, INV-64, INV-66, INV-68 | 8 |
| F1-04 (#14) | INV-01, INV-02, INV-10, INV-32, INV-51, INV-55, INV-69 | 7 |
| F1-05 (#15) | INV-35, INV-36, INV-37 | 3 |
| F1-06 (#16) | INV-18, INV-19, INV-20, INV-21 | 4 |
| F1-07 (#17) | INV-13, INV-14, INV-24, INV-26, INV-31, INV-40, INV-52, INV-55, INV-67, INV-68, INV-70, INV-73 | 12 |
| F1-08 (#18) | INV-08, INV-09, INV-64, INV-72, INV-74 | 5 |
| F1-09 (#19) | INV-01, INV-02, INV-03 | 3 |
| F1-10 (#20) | INV-10, INV-11, INV-12, INV-14, INV-15, INV-17, INV-23, INV-36, INV-63, INV-66 | 10 |
| F1-11 (#21) | INV-10, INV-17, INV-23, INV-25, INV-26, INV-27, INV-28, INV-29, INV-30, INV-32, INV-33, INV-34, INV-53, INV-54, INV-55, INV-56, INV-59, INV-61, INV-67, INV-68, INV-69, INV-70, INV-71, INV-73 | 24 |
| F1-12 (#22) | INV-03, INV-38, INV-39, INV-40, INV-52, INV-57, INV-60, INV-62, INV-66 | 9 |
| F1-13 (#23) | INV-04, INV-05, INV-06, INV-07, INV-08, INV-64, INV-72, INV-74 | 8 |
| F1-14 (#24) | INV-10, INV-41, INV-42, INV-43, INV-62, INV-69 | 6 |

65 invariantes têm ao menos uma issue da Fase 1 como destino de teste (INV-01 a INV-43, INV-51 a INV-57, INV-59 a INV-64 e INV-66 a INV-74). A INV-75 (reporte de questão) espera a issue de implementação do RF-35, a abrir (ADR-0015).

### Outras fases (registro)

| Issue | Invariantes que a issue deve cobrir em testes | Quantidade |
|---|---|---|
| F3-01 (#29) | INV-44 | 1 |
| F3-02 (#30) | INV-45 | 1 |
| F3-05 (#33) | INV-45, INV-46, INV-47, INV-49, INV-58 | 5 |
| F3-06 (#34) | INV-48, INV-58, INV-65 | 3 |
| F3-07 (#35) | INV-46, INV-49 | 2 |
| F4-01 (#36) | INV-50 | 1 |
| F4-03 (#38) | INV-50 | 1 |

F1-02 (#12, esqueleto) e F1-15 (#25, fechamento) não recebem invariantes: a primeira só monta a estrutura, e a segunda consolida os resultados no LLD e no DAS.
