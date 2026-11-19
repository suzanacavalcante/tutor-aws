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
        +started_at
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

Os atributos do diagrama são os principais, não a lista completa de campos (a lista completa é a de F1-03, #13; as chaves de referência são `user_id`, `question_id` e `mock_exam_id`). As setas tracejadas são **referências por identificador** (como as chaves estrangeiras de F1-03, #13), não composição: nenhum agregado guarda o objeto de outro.

| ID | Agregado candidato | Raiz (código) | Identidade | Contexto (confirmado na #4) | Comandos e eventos ([event-storming.md](event-storming.md)) | Issues de implementação |
|---|---|---|---|---|---|---|
| AG-01 | **Aluno** | `User` | `id` (referenciado como `user_id`) | Estudo | CM-04 `CadastrarAluno`; EV-04 | F1-03 (#13), F1-09 (#19) |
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
- **NM-03. A `Question` é somente leitura em execução.** Só o carregador do seed a altera (CM-01). Se a equipe preferir tratá-la como dado de referência e não como agregado, as invariantes INV-04 a INV-09 continuam valendo como regras de validação do seed.
- **NM-04. A projeção pública é parte do contrato do agregado Questão.** `QuestionPublic` é uma visão sem os campos proibidos; INV-10 protege essa fronteira e não depende de nenhuma regra de negócio, só da forma dos schemas.

## 2. Invariantes dos agregados do Estudo

Cada linha é uma regra que **sempre** deve valer. O "critério de teste" é o que a issue da Fase 1 deve cobrir.

### AG-01 Aluno

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-01 | O nível é `iniciante` ou `intermediario`; qualquer outro valor é recusado com 422. | RF-01, RF-13 | contrato, integração | Criar aluno com `level="avancado"` retorna 422 e não grava; o schema `UserCreate` só aceita os dois valores. | F1-04 (#14), F1-09 (#19) |
| INV-02 | O nome do aluno é obrigatório (não vazio). | RF-01, RF-13 (interpretação: o limite de tamanho não está nas fontes, ver D-02) | contrato, integração | `POST /users` sem nome ou com nome vazio retorna 422. | F1-04 (#14), F1-09 (#19) |
| INV-03 | A data da prova é opcional; quando informada, é uma data válida (inválida: 422); sem data, os dias até a prova são nulos. | RF-01, RF-11 | integração | Criar com e sem `exam_date` retorna 201; data inválida retorna 422; progresso de aluno sem data traz dias até a prova nulo. Data no passado: ver D-02. | F1-09 (#19), F1-12 (#22) |

### AG-02 Questão

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-04 | `correct_keys` não é vazio e está contido nas chaves de `options`. | RF-03, F1-13 | unit (validação do seed) | Para cada questão do seed, o teste falha apontando o `id` se houver chave correta fora das opções ou lista vazia. | F1-13 (#23) |
| INV-05 | `multi_select` é coerente com o número de chaves corretas (interpretação: verdadeiro se, e somente se, há mais de uma chave correta). | F1-13 (a regra "sse" é interpretação) | unit | Questão com 2 chaves corretas e `multi_select=false` (ou 1 chave e `true`) reprova no teste do seed. | F1-13 (#23) |
| INV-06 | `why_wrong` cobre todas as alternativas erradas e somente elas. | RF-03, F1-13 | unit | Alternativa errada sem motivo, ou motivo para a alternativa correta, reprova apontando o `id`. | F1-13 (#23) |
| INV-07 | Ids de questão são únicos; `domain` pertence ao `exam_spec`; campos obrigatórios (`explanation`, `source_ref` com URL válida, `topic`, `difficulty`) preenchidos; alternativas sem duplicata e sem texto vazio. | RF-03, F1-13 | unit | Cada violação reprova o teste do seed, apontando o `id` da questão. | F1-13 (#23) |
| INV-08 | Nenhuma questão do seed afirma valores de preço (nem limites numéricos que mudam com o tempo). | RN-08 | unit | A heurística de `$` e números monetários em `text` reprova a questão problemática; os limites numéricos dependem da revisão factual do responsável. | F1-13 (#23), F1-08 (#18) |
| INV-09 | O carregamento do seed é idempotente: rodar 2 vezes não altera a contagem e não apaga nem duplica tentativas. | RF-03, RNF-06 | integração | Carregar o seed duas vezes mantém a contagem de questões; tentativas existentes permanecem. | F1-08 (#18) |
| INV-10 | **Anti-vazamento:** a questão pública e qualquer resposta anterior à resposta do aluno (`questions/next`, `review-queue`, criação de simulado) **não contêm** `correct_keys`, `explanation` nem `why_wrong`. | RN-09, RNF-01, RC-04 | contrato, integração | Varrer recursivamente o JSON bruto das três respostas à procura das chaves proibidas (e do texto da explicação); o schema `QuestionPublic` não declara os campos. Introduzir um vazamento de propósito faz o teste falhar. | F1-04 (#14), F1-10 (#20), F1-11 (#21), F1-14 (#24) |
| INV-11 | Gabarito, explicação e motivo das erradas só são devolvidos **depois** da resposta, juntos, no resultado da resposta (`AnswerResult`); o que o `submit` devolve por questão é a D-13. | RF-07, RN-09 | integração | Antes da resposta nenhum campo proibido; depois da resposta de `POST /users/{id}/answers`, todos os campos de `AnswerResult` presentes. | F1-10 (#20) |

### AG-03 Tentativa

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-12 | A resposta (`selected`) só contém chaves existentes nas alternativas da questão; caso contrário, 422. | RF-06 | integração | Responder com chave inexistente retorna 422 e não grava tentativa. | F1-10 (#20) |
| INV-13 | Correção exata: seleção única acerta se igual à chave; múltipla escolha exige o **conjunto exato**, sem nota parcial; ordem irrelevante; duplicatas tratadas; chave inexistente com resultado definido. | RF-06, RN-04 | unit | Casos: única certa e errada; múltipla exata; parcial (errada); ordem trocada (certa); duplicatas; chave fora das opções. | F1-07 (#17) |
| INV-14 | O campo `correct` é produzido **somente** pela função pura `grade`; o LLM nunca corrige. | RC-04, RF-06, RNF-15 | unit, integração | `grade` não faz I/O e recebe só dados; teste do endpoint `answers` com `grade` espionada: `correct` vem do retorno de `grade`. | F1-07 (#17), F1-10 (#20) |
| INV-15 | Cada resposta grava a `Attempt` e atualiza o `ReviewState` na **mesma transação**: ou os dois, ou nenhum. | RNF-06, F1-10 | integração | Falha injetada entre as duas gravações deixa 0 gravações parciais (premissa P-11 de [../requisitos.md](../requisitos.md#91-premissas-assumidas)). | F1-10 (#20) |
| INV-16 | A tentativa é histórico de estudo **imutável** (só se acrescenta). | PD-05 (premissa) | integração | O repositório de tentativas não expõe atualização nem remoção; responder de novo cria outra tentativa. | F1-03 (#13) |
| INV-17 | Responder, pelo endpoint avulso, a mesma questão de um simulado a que o aluno já respondeu retorna 409 e não grava. | RF-10, RN-06 | integração | `POST /users/{id}/answers` repetido para a questão de simulado já respondida retorna 409; a contagem de tentativas não muda. Duas respostas concorrentes à mesma questão de simulado: uma grava, a outra retorna 409 (QA-11, P-11). Primeira resposta avulsa a questão de simulado: ver D-08. | F1-10 (#20) |

### AG-04 Estado de revisão

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-18 | **Acertou: sobe uma caixa**, até o teto (5, proposta da issue #16). No teto, continua no teto. | RN-02, RF-08 | unit | `update_leitner(box, correct=True)` para cada caixa de 1 a 5. | F1-06 (#16) |
| INV-19 | **Errou: volta para a caixa 1**, inclusive errando na caixa mais alta. | RN-02, RF-08 | unit | `update_leitner(box, correct=False)` retorna 1 para qualquer caixa. | F1-06 (#16) |
| INV-20 | A caixa está entre 1 e o teto; valor fora disso é erro claro, e o banco impede (check). | F1-06, F1-03 | unit, integração | `update_leitner(0, ...)` e `update_leitner(6, ...)` falham com erro claro; inserir `box=0` no banco viola o check. | F1-06 (#16), F1-03 (#13) |
| INV-21 | A próxima revisão é `now + intervalo(caixa)`, com `now` injetado; mesma entrada, mesma saída. | RN-02, RNF-15 | unit | `next_due(box, now)` com datas fixas, sem relógio global. | F1-06 (#16) |
| INV-22 | Existe no máximo um estado de revisão por (aluno, questão). | F1-03 | integração | Inserir um segundo `ReviewState` com o mesmo par viola a unicidade. | F1-03 (#13) |
| INV-23 | Toda tentativa (avulsa ou de simulado) atualiza o estado de revisão da questão para aquele aluno. | RF-08, RF-10 | integração | Após `answers` e após `submit`, o `ReviewState` existe e reflete o acerto ou o erro. A caixa inicial na primeira resposta: ver D-04. | F1-10 (#20), F1-11 (#21) |

### AG-05 Simulado

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-24 | A composição soma **exatamente** o total, pelo método do maior resto, com desempate determinístico. | RN-05, RF-09 | unit | 65 com os pesos oficiais; totais 1 e 3; pesos iguais; a soma é sempre o total. | F1-07 (#17) |
| INV-25 | O total do simulado é limitado ao tamanho do banco, com política documentada. | RN-05, RF-09 | integração | Banco com menos questões que o total configurado: o simulado é criado conforme a política (ver Q-04). | F1-11 (#21) |
| INV-26 | As questões de um simulado são **distintas**. | PD-10 (premissa) | integração | O simulado criado não repete `question_id`. | F1-11 (#21) |
| INV-27 | Um simulado **finalizado não aceita nova submissão**: 409, sem alterar nada (número de tentativas igual). | RF-10, RN-06, RNF-06, QA-11 | integração | Submeter duas vezes o mesmo simulado: a segunda retorna 409; a contagem de `Attempt` não muda. Duas submissões concorrentes do mesmo simulado: exatamente uma é aceita, a outra retorna 409, e há uma única `Attempt` por questão (QA-11, P-11). | F1-11 (#21) |
| INV-28 | Só se aceitam respostas de questões **pertencentes ao simulado**; outras, 422. | F1-11 | integração | Submeter resposta para questão fora do simulado retorna 422. | F1-11 (#21) |
| INV-29 | A submissão é **tudo ou nada**. | RNF-06, F1-11 | integração | Falha injetada no meio da gravação deixa 0 tentativas gravadas e o simulado não finalizado (premissa P-11). | F1-11 (#21) |
| INV-30 | **Proposta, não decidida:** questões não respondidas contam como erradas. | F1-11 (proposta), Q-04 | unit, integração | Submissão parcial: as não respondidas contam como erradas no percentual e na nota. Depende da decisão do responsável (Q-04). | F1-11 (#21) |
| INV-31 | A nota estimada fica entre `SCALE_MIN` e `SCALE_MAX` (100 e 1000), é o mapeamento linear da proporção de acertos e exige `total > 0`. | RN-03, RC-03 | unit | `score_exam`: 0 acertos, todos, limites e arredondamento; `total=0` é erro claro. Valores exatos dos extremos a confirmar em F1-07. | F1-07 (#17) |
| INV-32 | Toda nota de simulado vem acompanhada do aviso textual de que é estimativa. | RC-03 | contrato, integração | `MockExamResult` sempre contém o aviso; teste do schema e da resposta de `submit`. | F1-04 (#14), F1-11 (#21) |
| INV-33 | `finished_at`, `score_pct` e `estimated_scaled_score` são preenchidos **juntos** e somente pela submissão. | PD-11 (premissa, derivada de #13) | integração | Simulado recém-criado: os três nulos; após a submissão: os três preenchidos. Garantir por CHECK no banco seria ampliação de escopo de F1-03 (#13), a decidir no LLD. | F1-11 (#21) |
| INV-34 | As tentativas de um simulado são gravadas com `mock_exam_id`. | RF-10, F1-11 | integração | Após a submissão, cada `Attempt` do simulado tem o `mock_exam_id` correto. | F1-11 (#21) |

## 3. Invariantes do exame, dos serviços de domínio e dos modelos de leitura

### Seleção de questões (`pick_next_questions`)

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-35 | **Ordem de prioridade:** (1) revisões vencidas (`due_at <= now`), (2) domínios com menor percentual de acerto, (3) o restante; aluno sem histórico de estudo cai em distribuição pelos pesos. | RF-05, RN-07 | unit | Revisões vencidas vêm primeiro; sem revisões, o domínio mais fraco; aluno novo, pesos. | F1-05 (#15) |
| INV-36 | Nunca devolve a questão recém-respondida (`last_question_id`), nem duplicatas; respeita os filtros de domínio e tópico; devolve até `n`; sem questões disponíveis, lista vazia sem erro. | RF-05, RF-04, RN-07 | unit | `n` maior que o disponível; filtros; lista vazia; ausência de duplicatas. | F1-05 (#15), F1-10 (#20) |
| INV-37 | Determinística e sem I/O: mesma `seed` e mesmo `now`, mesmo resultado. | RF-05, RNF-15 | unit | Duas chamadas com a mesma `seed` retornam a mesma lista; cobertura de ramos de 100%. | F1-05 (#15) |

### Progresso e prontidão

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-38 | Domínios do exame sem tentativas **aparecem** com 0 respondidas (não somem). | RF-11 | integração | Aluno novo: todos os domínios do `exam_spec` presentes com 0 respondidas. | F1-12 (#22) |
| INV-39 | Dias até a prova nulo sem data; prova no passado tratada sem valor enganoso. | RF-11 | integração | Aluno sem data e aluno com prova passada têm resposta definida e documentada. | F1-12 (#22) |
| INV-40 | A prontidão é uma regra pura que devolve só `inicial`, `em_progresso` ou `quase_pronto`, com casos de borda (sem data, prova passada). Os limiares são decisão de F1-07 (Q-09). | RF-12 | unit | Um caso por faixa e por borda. | F1-07 (#17), F1-12 (#22) |

### Exame (valor global)

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-51 | Os pesos dos domínios do exame somam 100 e os ids de domínio são únicos; os domínios de `exam_spec` são os mesmos usados como `Literal` nos schemas. | RN-01, F1-01, F1-04 | unit, contrato | Teste de `exam_spec`: soma dos pesos = 100 e ids únicos; os valores de `Literal` dos schemas de entrada vêm de `DOMAINS`. A política para pesos que não somam 100 (normalizar ou rejeitar) é decisão de F1-07 (#17). | F1-01 (#11), F1-04 (#14) |

## 4. Invariantes de arquitetura (fitness functions) e da Conversa

### Arquitetura (Fase 1)

| ID | Invariante | Origem | Tipo | Critério de teste (entrada para a Fase 1) | Issues |
|---|---|---|---|---|---|
| INV-41 | A camada `domain` não importa `fastapi`, `sqlalchemy` (nem `pydantic`, se decidido) nem módulos de infraestrutura ou API. | RNF-15, RC-05 | arquitetura | Análise de imports por `ast`; introduzir um import proibido faz o teste falhar. | F1-14 (#24) |
| INV-42 | `rules.py` não faz I/O nem usa relógio ou aleatoriedade globais; `now` e `seed` entram por parâmetro. | RNF-15 | arquitetura | Busca por `datetime.now()` e `random` global falha o teste. | F1-14 (#24) |
| INV-43 | Todo endpoint declara `response_model`. | RF-13 | arquitetura | Percorrer as rotas e falhar se alguma não declarar. | F1-14 (#24) |

### Conversa, memória curta e memória longa (fora da Fase 1: Fases 3 e 4)

Estas invariantes **não** são da Fase 1; ficam registradas para as issues da agent-api e do eval.

| ID | Invariante | Origem | Tipo | Issues |
|---|---|---|---|---|
| INV-44 | A memória curta nunca excede a janela de N mensagens, expira pelo TTL e isola conversas por `thread_id`. | RF-17, RNF-24 | unit (Redis fake) | F3-01 (#29) |
| INV-45 | Os fatos da memória longa têm escopo por `user_id` e **nunca** incluem gabarito nem conteúdo de questão. | RF-18 | unit (fake do `LongMemory`, para o escopo por `user_id`); "nunca gabarito" é melhor esforço, sem garantia estrutural; um cenário do eval pode cobri-lo (INV-50 trata do que o tutor diz, não do que a memória guarda) | F3-02 (#30), F3-05 (#33) |
| INV-46 | O `user_id` das chamadas às tools vem do sistema; um valor diferente emitido pelo modelo é sobrescrito. | RNF-05, QA-06 | unit (LLM fake) | F3-05 (#33), F3-07 (#35) |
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
| F1-03 (#13) | INV-16, INV-20, INV-22 | 3 |
| F1-04 (#14) | INV-01, INV-02, INV-10, INV-32, INV-51 | 5 |
| F1-05 (#15) | INV-35, INV-36, INV-37 | 3 |
| F1-06 (#16) | INV-18, INV-19, INV-20, INV-21 | 4 |
| F1-07 (#17) | INV-13, INV-14, INV-24, INV-31, INV-40 | 5 |
| F1-08 (#18) | INV-08, INV-09 | 2 |
| F1-09 (#19) | INV-01, INV-02, INV-03 | 3 |
| F1-10 (#20) | INV-10, INV-11, INV-12, INV-14, INV-15, INV-17, INV-23, INV-36 | 8 |
| F1-11 (#21) | INV-10, INV-23, INV-25, INV-26, INV-27, INV-28, INV-29, INV-30, INV-32, INV-33, INV-34 | 11 |
| F1-12 (#22) | INV-03, INV-38, INV-39, INV-40 | 4 |
| F1-13 (#23) | INV-04, INV-05, INV-06, INV-07, INV-08 | 5 |
| F1-14 (#24) | INV-10, INV-41, INV-42, INV-43 | 4 |

44 invariantes têm ao menos uma issue da Fase 1 como destino de teste (INV-01 a INV-43 e INV-51).

### Outras fases (registro)

| Issue | Invariantes que a issue deve cobrir em testes | Quantidade |
|---|---|---|
| F3-01 (#29) | INV-44 | 1 |
| F3-02 (#30) | INV-45 | 1 |
| F3-05 (#33) | INV-45, INV-46, INV-47, INV-49 | 4 |
| F3-06 (#34) | INV-48 | 1 |
| F3-07 (#35) | INV-46, INV-49 | 2 |
| F4-01 (#36) | INV-50 | 1 |
| F4-03 (#38) | INV-50 | 1 |

F1-02 (#12, esqueleto) e F1-15 (#25, fechamento) não recebem invariantes: a primeira só monta a estrutura, e a segunda consolida os resultados no LLD e no DAS.
