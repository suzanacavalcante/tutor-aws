# Domain Storytelling

Propósito: contar, na linguagem do domínio, as histórias centrais do Tutor AWS antes de modelar o código. Cada história mostra **quem faz o quê, com qual objeto de trabalho**, e deixa explícito o que cabe ao **Tutor (agente de IA, LLM)** e o que cabe à **Study API** (a regra de ouro: o LLM nunca inventa questão, gabarito nem nota). Responde à issue #3 (F0.5-03) e alimenta o [Event Storming](event-storming.md), o [glossário](glossario.md) e os [agregados e invariantes](agregados-e-invariantes.md).

Os requisitos citados (RF-xx, RN-xx, RC-xx, RNF-xx) estão em [../requisitos.md](../requisitos.md). Os termos em **negrito** na primeira ocorrência estão definidos no [glossário](glossario.md).

## 1. Notação e método

A notação segue o Domain Storytelling ensinado na FIAP (linguagem pictográfica), adaptada a texto e Mermaid para renderizar no GitHub:

| Elemento | Como aparece aqui |
|---|---|
| **Ator** | Nomeado pela função, não por pessoa: retângulo no diagrama, coluna "Ator" na tabela. |
| **Objeto de trabalho** | O que o ator usa ou produz (mensagem, questão, tentativa...): entre parênteses no rótulo da seta, ou nó arredondado quando só existe como resultado de uma atividade. |
| **Atividade** | Verbo no presente, na seta; sempre uma ação de um ator sobre um objeto de trabalho. |
| **Número sequencial** | Ordem da história, `1.`, `2.`... no rótulo da seta e na coluna "Nº" da tabela. |
| **Anotação** | Coluna "Referências": requisito, endpoint, tool MCP ou regra que a atividade aplica. |

Regras do método respeitadas:

- **Sem condicionais.** Cada variação vira uma história própria (por isso há histórias 4 e 5, variações das histórias 2 e 3).
- **Um ator por função.** "Aluno" e não o nome de uma pessoa.
- **Escopo "nível do mar".** As histórias contam o objetivo do aluno; detalhes técnicos (transações, schemas, filas) ficam nos LLDs.

Limitações assumidas (ver [PD-01](duvidas-em-aberto.md#2-premissas-assumidas-neste-diretório) e [PD-08](duvidas-em-aberto.md#2-premissas-assumidas-neste-diretório)):

- As histórias são **derivadas** da especificação do produto, dos requisitos e das issues, **não** de uma oficina com especialistas do domínio. Devem ser validadas pelo responsável do projeto, que faz o papel de especialista.
- São histórias **"to be"** (como o sistema deve funcionar); não existe um "as is" porque o produto ainda não existe.
- Os atores que são sistemas aparecem porque a divisão de responsabilidades entre o Tutor e a Study API é o ponto central do domínio. A **tool MCP** que liga os dois (contexto de Integração, ver [contextos-delimitados.md](contextos-delimitados.md)) é citada na coluna "Referências" e não como ator, para manter o nível de abstração das histórias.
- **"Tutor" nas histórias é o agente inteiro** (agent-api: LLM mais os nós `recall` e `remember` do grafo). No [Event Storming](event-storming.md#2-atores), `recall` e `remember` aparecem como Sistema (CM-03 e CM-11), porque não são decisões do LLM.
- **Retornos mantidos de propósito (adaptação ao método).** A FIAP recomenda evitar retornos (loopbacks) no mesmo fluxo. Aqui os passos "devolve" e "entrega" (história 1, passo 4; história 2, passos 4 e 11; história 3, passos 5 e 13; história 4, passo 6; história 5, passo 4; história 6, passo 6) foram mantidos apenas onde a Study API entrega ao Tutor um objeto de trabalho novo (perfil, questão pública, simulado público, resultado, erro de conflito, progresso), porque o que cruza essa fronteira é o ponto central da regra de ouro. Não há retorno de simples confirmação.

## 2. Atores

| Ator | Natureza | Papel nas histórias | Nome técnico |
|---|---|---|---|
| **Aluno** | Pessoa | Quer passar no CLF-C02: estuda, responde, faz simulados, acompanha o progresso. | `User` |
| **Tutor** | Sistema (agente de IA, LLM) | Conversa em pt-BR, apresenta a questão exatamente como veio, explica depois da correção, usa a memória longa para sugerir o que estudar. **Nunca** escolhe questão, corrige nem calcula nota. | agent-api (LangGraph + LLM) |
| **Study API** | Sistema (regras de negócio) | Fonte única da verdade: cadastra o aluno, escolhe as questões, corrige de forma determinística, agenda revisões, compõe e corrige simulados, calcula nota e progresso, grava o histórico de estudo. | study-api |
| **Memória longa** | Sistema (Mem0 + pgvector) | Guarda fatos duráveis do aluno entre conversas ("confundo S3 com EBS"). Melhor esforço (RNF-08). | `LongMemory` (port) |
| **Painel de progresso** | Sistema (interface) | Exibe o progresso ao lado do chat (RF-20). | frontend |

Os contextos desses atores (Estudo, Conversa, Integração, Apresentação) foram definidos na issue #4 ([contextos-delimitados.md](contextos-delimitados.md)); aqui só ajudam a ler as histórias.

## 3. Resumo das histórias

| # | História | Tipo | Requisitos |
|---|---|---|---|
| 1 | [O aluno se cadastra e define a data da prova](#história-1-o-aluno-se-cadastra-e-define-a-data-da-prova) | Principal (issue #3) | RF-01, RF-18 |
| 2 | [O aluno responde uma questão e é corrigido](#história-2-o-aluno-responde-uma-questão-e-é-corrigido) | Principal (issue #3) | RF-04 a RF-08, RN-07, RN-09 |
| 3 | [O aluno faz um simulado e vê o resultado por domínio](#história-3-o-aluno-faz-um-simulado-e-vê-o-resultado-por-domínio) | Principal (issue #3) | RF-09, RF-10, RN-03 a RN-05, RC-03 |
| 4 | [O aluno erra uma questão e a revisão é agendada](#história-4-o-aluno-erra-uma-questão-e-a-revisão-é-agendada) | Variação da 2 | RF-07, RF-08, RN-02 |
| 5 | [O aluno tenta submeter de novo um simulado finalizado](#história-5-o-aluno-tenta-submeter-de-novo-um-simulado-finalizado) | Variação da 3 | RF-10, RN-06, RNF-06 |
| 6 | [O aluno acompanha o progresso e a prontidão](#história-6-o-aluno-acompanha-o-progresso-e-a-prontidão) | Complementar | RF-11, RF-12, RF-20 |

Todas as histórias foram escritas para o **caminho feliz** de cada variação; falhas de infraestrutura (Study API fora do ar, Redis, Mem0, LLM) são cenários de qualidade (QA-01 a QA-08 em [../requisitos.md](../requisitos.md#4-cenários-de-qualidade)) e não histórias de domínio.

## História 1: o aluno se cadastra e define a data da prova

**Objetivo do aluno:** ser reconhecido pelo tutor e informar quando é a sua prova, para que o estudo seja organizado até essa data.

**Atores:** Aluno, Tutor, Study API, Memória longa. **Objetos de trabalho:** mensagem, dados do aluno, perfil do aluno, **fato do aluno**.

```mermaid
flowchart LR
    A["Aluno"]
    T["Tutor (agente, LLM)"]
    S["Study API"]
    M["Memória longa"]
    P(["Perfil do aluno"])

    A -- "1. informa nome, nível e data da prova (mensagem)" --> T
    T -- "2. pede o cadastro (dados do aluno)" --> S
    S -- "3. valida e registra" --> P
    S -- "4. devolve (perfil com user_id)" --> T
    T -- "5. confirma o cadastro e a data da prova (mensagem)" --> A
    T -- "6. memoriza (fato: data da prova)" --> M
```

| Nº | Ator | Atividade | Objeto de trabalho | Para quem / sobre o quê | Referências |
|---|---|---|---|---|---|
| 1 | Aluno | informa | mensagem com nome, **nível** (`iniciante` ou `intermediario`) e **data da prova** | Tutor | RF-01, RF-15 |
| 2 | Tutor | pede o cadastro | dados do aluno | Study API | tool `create_user` → `POST /users` (RF-01, RF-14) |
| 3 | Study API | valida e registra | perfil do aluno (`User`) | (grava) | RF-01, RF-13: nível fora dos dois valores dá 422 |
| 4 | Study API | devolve | perfil do aluno com `user_id` | Tutor | `POST /users` responde 201 (issue #19); o código, não o LLM, lê o `user_id` do resultado da tool e o devolve na resposta do `/chat` (D-01) |
| 5 | Tutor | confirma | mensagem de confirmação (em pt-BR) | Aluno | RF-16, RNF-25 |
| 6 | Tutor | memoriza | fato do aluno ("minha prova é dia 20") | Memória longa | RF-18 (nó `remember`, melhor esforço: RNF-08) |

Papel do agente vs. Study API: o Tutor só **repassa** os dados; quem valida o nível e a data e quem guarda o perfil é a Study API. A data da prova também vai para a Memória longa como fato conversacional, o que cria duas cópias da informação (ver [D-15](duvidas-em-aberto.md#1-perguntas-em-aberto)).

Pontos de atenção levantados por esta história, **decididos em 2026-11-23** por quem responde pelo projeto: o `POST /chat` aceita `user_id` ausente (modo cadastro) e o código devolve o id ([D-01](duvidas-em-aberto.md#1-perguntas-em-aberto)); nome e nível podem ser alterados e a data da prova passada é recusada ([D-02](duvidas-em-aberto.md#1-perguntas-em-aberto)). **Decidido em 2026-11-25** por quem responde pelo projeto: a data da prova também pode ser alterada depois do cadastro (prova remarcada, data errada), com a mesma validação ([D-47](duvidas-em-aberto.md#1-perguntas-em-aberto)); a cópia na Memória longa pode ficar antiga, e o Estudo prevalece (D-15). Um id perdido não se recupera no MVP: o painel e o chat mostram o código com "anote seu código" ([D-55](duvidas-em-aberto.md#1-perguntas-em-aberto), decisão de produto por delegação em 2026-11-25).

## História 2: o aluno responde uma questão e é corrigido

**Objetivo do aluno:** praticar com uma questão de um tema (por exemplo, segurança) e entender o erro ou o acerto.

**Atores:** Aluno, Tutor, Study API. **Objetos de trabalho:** pedido de questão, **questão pública** (sem gabarito), **resposta** do aluno, **tentativa**, **estado de revisão**, **resultado da resposta** (com gabarito e explicação).

```mermaid
flowchart LR
    A["Aluno"]
    T["Tutor (agente, LLM)"]
    S["Study API"]
    TE(["Tentativa"])
    ER(["Estado de revisão"])

    A -- "1. pede uma questão de segurança (mensagem)" --> T
    T -- "2. solicita questões (domínio do exame, quantidade)" --> S
    S -- "3. escolhe a questão (prioriza revisões vencidas e domínio mais fraco)" --> QSEL(["Questão escolhida"])
    S -- "4. entrega (questão pública, sem gabarito)" --> T
    T -- "5. apresenta a questão exatamente como veio (mensagem)" --> A
    A -- "6. responde (alternativas marcadas)" --> T
    T -- "7. submete a resposta (questão, alternativas)" --> S
    S -- "8. corrige (regra determinística)" --> COR(["Resposta corrigida"])
    S -- "9. grava" --> TE
    S -- "10. atualiza e agenda a próxima revisão" --> ER
    S -- "11. devolve (resultado: acerto, gabarito, explicação, motivo das erradas, fonte)" --> T
    T -- "12. explica em linguagem simples e cita a fonte (mensagem)" --> A
```

| Nº | Ator | Atividade | Objeto de trabalho | Para quem / sobre o quê | Referências |
|---|---|---|---|---|---|
| 1 | Aluno | pede | mensagem com o pedido ("me dá uma questão de segurança") | Tutor | RF-15 |
| 2 | Tutor | solicita questões | pedido de questões (`n`, domínio e tópico opcionais) | Study API | tool `next_questions` → `POST /users/{id}/questions/next` (RF-04) |
| 3 | Study API | escolhe | questão (`Question`) | questão escolhida | `pick_next_questions` (RF-05, RN-07): revisões vencidas, depois domínio de menor acerto, nunca a recém-respondida |
| 4 | Study API | entrega | **questão pública** (sem `correct_keys`, `explanation`, `why_wrong`) | Tutor | RF-04, RN-09, RNF-01 |
| 5 | Tutor | apresenta | questão, sem reescrever enunciado nem alternativas | Aluno | RF-16, RNF-02 |
| 6 | Aluno | responde | alternativas marcadas (`selected`) | Tutor | RF-15 |
| 7 | Tutor | submete | resposta (`question_id`, `selected`) | Study API | tool `submit_answer` → `POST /users/{id}/answers` (RF-06) |
| 8 | Study API | corrige | resposta | resposta corrigida | `grade` (RF-06, RN-04, RC-04): o LLM não participa |
| 9 | Study API | grava | tentativa (`Attempt`) | histórico de estudo do aluno | RF-07 |
| 10 | Study API | atualiza e agenda | estado de revisão (`ReviewState`): caixa e `due_at` | (grava) | `update_leitner`, `next_due` (RF-08, RN-02); evento `RevisaoAgendada` |
| 11 | Study API | devolve | **resultado da resposta** (`correct`, `correct_keys`, `explanation`, `why_wrong`, `source_ref`) | Tutor | RF-07, RN-09 |
| 12 | Tutor | explica | mensagem com explicação e fonte | Aluno | RF-16: linguagem simples, relaciona com o serviço, cita `source_ref` |

Papel do agente vs. Study API:

- Passos 3, 4, 8, 9, 10 e 11 são **da Study API**; o Tutor nunca escolhe a questão, não vê o gabarito antes do passo 11 e não decide se o aluno acertou.
- Passos 5 e 12 são **do Tutor**: apresentar sem reescrever e explicar com base no que a API devolveu.
- Ponto de controle da regra de ouro: entre os passos 4 e 11 o gabarito **não existe no lado do Tutor** (garantia estrutural do RNF-01, não apenas uma instrução do prompt).
- Risco conhecido no passo 7: o Tutor traduz a resposta em texto livre do aluno ("a segunda", "letra C") para as chaves enviadas; essa tradução não é verificada pela API (RNF-02, [seção 9.3 de requisitos](../requisitos.md#93-encaminhamentos-para-outras-issues), issues #36 e #37).

## História 3: o aluno faz um simulado e vê o resultado por domínio

**Objetivo do aluno:** medir a prontidão com um conjunto de questões proporcional ao exame real e saber onde está mais fraco.

**Atores:** Aluno, Tutor, Study API. **Objetos de trabalho:** pedido de simulado, **simulado público** (questões sem gabarito), respostas do simulado, tentativas, estados de revisão, **resultado do simulado** (resultado por domínio com faixa, percentual de acerto, **nota estimada** e aviso).

```mermaid
flowchart LR
    A["Aluno"]
    T["Tutor (agente, LLM)"]
    S["Study API"]
    SIM(["Simulado"])
    TE(["Tentativas"])
    ER(["Estados de revisão"])

    A -- "1. pede um simulado (mensagem)" --> T
    T -- "2. solicita o simulado (aluno)" --> S
    S -- "3. distribui as questões pelos pesos dos domínios" --> CMP(["Composição por domínio"])
    S -- "4. cria" --> SIM
    S -- "5. entrega (simulado público, sem gabarito)" --> T
    T -- "6. apresenta as questões (mensagens)" --> A
    A -- "7. responde as questões (respostas)" --> T
    T -- "8. submete as respostas (simulado, respostas)" --> S
    S -- "9. corrige tudo (regra determinística)" --> RES(["Respostas corrigidas"])
    S -- "10. grava e atualiza" --> TE
    S -- "10. grava e atualiza" --> ER
    S -- "11. calcula o percentual e a faixa por domínio e a nota estimada" --> NOTA(["Resultado do simulado"])
    S -- "12. finaliza" --> SIM
    S -- "13. devolve (resultado do simulado com aviso de estimativa)" --> T
    T -- "14. apresenta o resultado por domínio e reforça que a nota é estimativa (mensagem)" --> A
```

| Nº | Ator | Atividade | Objeto de trabalho | Para quem / sobre o quê | Referências |
|---|---|---|---|---|---|
| 1 | Aluno | pede | mensagem ("quero fazer um simulado") | Tutor | RF-15 |
| 2 | Tutor | solicita | pedido de simulado | Study API | tool `start_mock_exam` → `POST /users/{id}/mock-exams` (RF-09) |
| 3 | Study API | distribui | quantidade de questões por domínio do exame | composição por domínio | `mock_exam_composition`: maior resto, soma exata (RF-09, RN-05) |
| 4 | Study API | cria | simulado (`MockExam`), ainda sem `finished_at`; no completo, com as 15 não pontuadas já sorteadas e gravadas (INV-68) | (grava) | RF-09, RN-10; evento `SimuladoIniciado` |
| 5 | Study API | entrega | **simulado público** (questões sem `correct_keys`, `explanation`, `why_wrong` e sem o marcador de questão não pontuada) | Tutor | RF-09, RNF-01, INV-69 |
| 6 | Tutor | apresenta | questões do simulado, como vieram | Aluno | RF-16 |
| 7 | Aluno | responde | alternativas marcadas para cada questão; pode voltar a uma questão, e o Tutor avisa "faltam N, quer voltar ou entregar assim?" | Tutor | RF-15; D-03 (as respostas parciais ficam no rascunho, no Redis, gravado pela `agent-api`: D-48) |
| 8 | Tutor | submete | respostas do simulado (`{question_id: selected}`) | Study API | tool `submit_mock_exam` → `POST /users/{user_id}/mock-exams/{id}/submit` (RF-10; 404 se o simulado não é do aluno: D-10) |
| 9 | Study API | corrige | respostas, uma a uma | respostas corrigidas | `grade` (RF-06, RN-04) |
| 10 | Study API | grava e atualiza (em paralelo) | tentativas com `mock_exam_id` e estados de revisão | histórico de estudo do aluno | RF-10, RN-02; atômico, tudo ou nada (RNF-06). Mesmo número = atividades em paralelo |
| 11 | Study API | calcula | percentual de acerto, percentual e faixa por domínio e, no simulado completo, nota estimada (100 a 1000), só sobre as 50 questões pontuadas (RN-10); em branco conta como errada | resultado do simulado | `score_exam` (RF-10, RN-03); [D-09](duvidas-em-aberto.md#1-perguntas-em-aberto), [D-03](duvidas-em-aberto.md#1-perguntas-em-aberto) |
| 12 | Study API | finaliza | simulado (`finished_at` preenchido) | (grava) | RF-10; evento `SimuladoFinalizado` |
| 13 | Study API | devolve | **resultado do simulado**, sempre com aviso de que a nota é estimativa, com o feedback por questão e as 15 não pontuadas reveladas (D-13) | Tutor | RF-10, RC-03 |
| 14 | Tutor | apresenta | mensagem com o resultado por domínio, a nota estimada e o aviso | Aluno | RF-16, RC-03; pode usar a memória longa para sugerir o que estudar |

Papel do agente vs. Study API: o Tutor não compõe o simulado, não corrige e **não calcula nenhuma nota**; só apresenta o que a API devolveu. A distribuição proporcional (3), a correção (9) e a nota (11) são determinísticas e testáveis sem LLM.

Pontos de atenção: **decididos em 2026-11-23**: o simulado completo tem prazo de 90 minutos contado pelo servidor e é enviado sozinho ao fim ([D-07](duvidas-em-aberto.md#1-perguntas-em-aberto)); o resultado traz percentual e faixa por domínio, sem nota de 100 a 1000 por domínio ([D-09](duvidas-em-aberto.md#1-perguntas-em-aberto)); questões em branco contam como erradas ([D-03](duvidas-em-aberto.md#1-perguntas-em-aberto)). Decididos depois: como escolher as questões dentro de cada domínio ([D-11](duvidas-em-aberto.md#1-perguntas-em-aberto), 2026-11-23); e, por delegação em 2026-11-25, como o envio automático e o rascunho funcionam e o que é "abandonado" ([D-48](duvidas-em-aberto.md#1-perguntas-em-aberto) a [D-50](duvidas-em-aberto.md#1-perguntas-em-aberto)) e que o completo só existe com pelo menos 65 questões no banco ([Q-04](../requisitos.md#92-perguntas-em-aberto)).

## História 4: o aluno erra uma questão e a revisão é agendada

Variação da [história 2](#história-2-o-aluno-responde-uma-questão-e-é-corrigido) a partir do passo 6: a resposta está **errada**. Mostra a política "errou, volta para a caixa 1".

**Atores:** Aluno, Tutor, Study API, Memória longa. **Objetos de trabalho:** resposta, tentativa, estado de revisão, resultado da resposta, fato do aluno.

```mermaid
flowchart LR
    A["Aluno"]
    T["Tutor (agente, LLM)"]
    S["Study API"]
    M["Memória longa"]
    TE(["Tentativa (incorreta)"])
    ER(["Estado de revisão (caixa 1)"])

    A -- "1. responde com alternativa errada" --> T
    T -- "2. submete a resposta" --> S
    S -- "3. corrige: resposta incorreta" --> COR(["Resposta incorreta"])
    S -- "4. grava" --> TE
    S -- "5. volta a questão para a caixa 1 e agenda a revisão" --> ER
    S -- "6. devolve (resultado: gabarito, explicação, motivo de cada alternativa errada)" --> T
    T -- "7. explica o erro e cita a fonte (mensagem)" --> A
    T -- "8. memoriza o ponto de confusão (fato)" --> M
```

| Nº | Ator | Atividade | Objeto de trabalho | Para quem / sobre o quê | Referências |
|---|---|---|---|---|---|
| 1 | Aluno | responde | alternativas marcadas, não coincidem com o gabarito | Tutor | RF-15 |
| 2 | Tutor | submete | resposta | Study API | tool `submit_answer` (RF-06) |
| 3 | Study API | corrige | resposta | resposta incorreta | `grade`: `correct = false` (RF-06) |
| 4 | Study API | grava | tentativa com `correct = false` | histórico de estudo do aluno | RF-07 |
| 5 | Study API | volta e agenda | estado de revisão: **caixa 1** e `due_at = agora + intervalo da caixa 1` | (grava) | `update_leitner`, `next_due` (RF-08, RN-02); `RevisaoAgendada` |
| 6 | Study API | devolve | resultado da resposta | Tutor | RF-07 |
| 7 | Tutor | explica | por que a alternativa marcada está errada, usando `why_wrong` | Aluno | RF-16 |
| 8 | Tutor | memoriza | fato do aluno ("confunde S3 com EBS") | Memória longa | RF-18; nunca grava gabarito nem conteúdo da questão como fato |

Quando a revisão vence (`due_at <= agora`), a questão passa a ser a **primeira** a ser escolhida no passo 3 da história 2 (RN-07). Esse "vencer" não é uma atividade de ator: é um estado derivado do tempo (ver [PD-04](duvidas-em-aberto.md#2-premissas-assumidas-neste-diretório)). Se a resposta fosse **certa**, o passo 5 subiria o estado uma caixa (até o teto), com o intervalo maior da nova caixa; essa alternativa não é contada aqui como outro fluxo para não repetir a história (as transições estão em [agregados-e-invariantes.md](agregados-e-invariantes.md)).

## História 5: o aluno tenta submeter de novo um simulado finalizado

Variação da [história 3](#história-3-o-aluno-faz-um-simulado-e-vê-o-resultado-por-domínio): o simulado já foi finalizado e as respostas são enviadas outra vez (por exemplo, o aluno repete o pedido por não ter visto a nota). Mostra a invariante "simulado finalizado não aceita nova submissão".

**Atores:** Aluno, Tutor, Study API. **Objetos de trabalho:** respostas do simulado, simulado finalizado, erro de conflito.

```mermaid
flowchart LR
    A["Aluno"]
    T["Tutor (agente, LLM)"]
    S["Study API"]
    SIM(["Simulado (finalizado)"])

    A -- "1. pede para enviar de novo as respostas (mensagem)" --> T
    T -- "2. submete as respostas (simulado, respostas)" --> S
    S -- "3. reconhece que o simulado já foi finalizado" --> SIM
    S -- "4. recusa e devolve (erro de conflito, legível)" --> T
    T -- "5. informa que o simulado já foi finalizado (mensagem)" --> A
```

| Nº | Ator | Atividade | Objeto de trabalho | Para quem / sobre o quê | Referências |
|---|---|---|---|---|---|
| 1 | Aluno | pede | mensagem pedindo o reenvio | Tutor | RF-15 |
| 2 | Tutor | submete | respostas do simulado | Study API | tool `submit_mock_exam` → `POST /users/{user_id}/mock-exams/{id}/submit` |
| 3 | Study API | reconhece | simulado com `finished_at` preenchido | simulado finalizado | RF-10, RN-06 |
| 4 | Study API | recusa e devolve | erro de conflito (**409**), sem gravar nada | Tutor | RF-10, RF-13, RNF-06, QA-11: nenhum `Attempt` novo |
| 5 | Tutor | informa | mensagem em pt-BR explicando o conflito, sem inventar nota | Aluno | RF-14, RF-16: erro vira texto legível |

Papel do agente vs. Study API: o Tutor **não decide** que o simulado está finalizado; só traduz o erro devolvido. A D-13 (decidida em 2026-11-23) quer que o aluno veja o histórico de suas notas: o resumo fica no histórico de simulados (RF-30) e o resultado pode ser relido por `GET /users/{user_id}/mock-exams/{id}` (PD-22 e PD-23, confirmadas por delegação em 2026-11-25); o passo 5 pode oferecer mostrar o resultado de novo.

## História 6: o aluno acompanha o progresso e a prontidão

**Objetivo do aluno:** saber como está indo (por domínio), quanto falta para a prova e o que estudar.

**Atores:** Aluno, Tutor, Study API, Memória longa, Painel de progresso. **Objetos de trabalho:** pedido, fatos do aluno, **progresso** (percentual de acerto por domínio e tópico, **pontos fracos**, revisões vencidas, dias até a prova), **prontidão**.

```mermaid
flowchart LR
    A["Aluno"]
    T["Tutor (agente, LLM)"]
    S["Study API"]
    M["Memória longa"]
    PN["Painel de progresso"]
    PR(["Progresso"])

    A -- "1. pergunta como está indo (mensagem)" --> T
    T -- "2. recupera (fatos do aluno)" --> M
    T -- "3. consulta o progresso (aluno)" --> S
    S -- "4. apura acerto por domínio e tópico, pontos fracos e revisões vencidas" --> PR
    S -- "5. classifica a prontidão" --> PR
    S -- "6. devolve (progresso com prontidão)" --> T
    T -- "7. resume e sugere o que estudar (mensagem)" --> A
    PN -- "8. consulta o progresso (aluno)" --> S
    PN -- "9. exibe (barras por domínio, contagem regressiva, fila de revisão)" --> A
```

| Nº | Ator | Atividade | Objeto de trabalho | Para quem / sobre o quê | Referências |
|---|---|---|---|---|---|
| 1 | Aluno | pergunta | mensagem | Tutor | RF-15 |
| 2 | Tutor | recupera | fatos do aluno (erros recorrentes, data da prova) | Memória longa | RF-18 (nó `recall`) |
| 3 | Tutor | consulta | pedido de progresso | Study API | tool `get_progress` → `GET /users/{id}/progress` (RF-11) |
| 4 | Study API | apura | progresso: percentual de acerto por domínio e tópico, pontos fracos, revisões vencidas, dias até a prova | progresso | RF-11; domínios sem tentativas aparecem com 0 respondidas |
| 5 | Study API | classifica | prontidão (`inicial`, `em_progresso` ou `quase_pronto`) | progresso | `readiness` (RF-12) |
| 6 | Study API | devolve | progresso com prontidão | Tutor | RF-11, RF-12 |
| 7 | Tutor | resume e sugere | mensagem com leitura do progresso e sugestão de estudo | Aluno | RF-16 (usa a memória longa para sugerir o que estudar) |
| 8 | Painel de progresso | consulta | progresso do aluno | Study API (via agent-api) | `GET /progress/{user_id}` da agent-api (RF-20); ocorre depois do passo 7, a cada resposta do agente |
| 9 | Painel de progresso | exibe | barras por domínio, contagem regressiva, questões respondidas, fila de revisão e prontidão | Aluno | RF-20, RNF-07 |

Papel do agente vs. Study API: o Tutor **não calcula percentuais nem classifica a prontidão**; apenas comenta o que a API devolveu. Os passos 8 e 9 mostram o consumidor do evento `ProgressoAtualizado` (ver [event-storming.md](event-storming.md)); o painel e o Tutor leem a mesma fonte (Study API), o que evita números divergentes.

## 4. O papel do Tutor (LLM) vs. o da Study API

Síntese do que as seis histórias mostram. A coluna "Quem decide" é o que a regra de ouro (RC-04) exige.

| Responsabilidade | Quem decide / executa | Requisitos |
|---|---|---|
| Cadastrar e validar o aluno | Study API | RF-01, RF-13 |
| Escolher a questão (revisões vencidas, domínio mais fraco, sem repetir) | Study API (`pick_next_questions`) | RF-05, RN-07 |
| Entregar a questão sem gabarito | Study API (schema sem os campos proibidos) | RF-04, RN-09, RNF-01 |
| Apresentar a questão exatamente como veio | Tutor | RF-16 |
| Corrigir (inclusive múltipla escolha) | Study API (`grade`) | RF-06, RN-04, RC-04 |
| Agendar a revisão (Leitner) | Study API (`update_leitner`, `next_due`) | RF-08, RN-02 |
| Compor o simulado pelos pesos | Study API (`mock_exam_composition`) | RF-09, RN-05 |
| Calcular o resultado por domínio (percentual e faixa) e a nota estimada | Study API (`score_exam`) | RF-10, RN-03, RC-03 |
| Apurar progresso e prontidão | Study API (`readiness`, `GET progress`) | RF-11, RF-12 |
| Gravar o histórico de estudo (tentativas, simulados) | Study API | RF-07, RNF-06 |
| Conversar em pt-BR, explicar depois da correção, relacionar com o serviço e citar a fonte | Tutor | RF-16, RNF-25 |
| Lembrar fatos do aluno e sugerir o que estudar | Tutor + Memória longa | RF-17, RF-18 |
| Revelar ou insinuar o gabarito antes da resposta | **Ninguém**: o dado não chega ao Tutor | RN-09, RNF-01 |
| Inventar questão, alternativa, gabarito ou nota | **Ninguém**: sem tool, não há questão; o Tutor diz que não sabe | RNF-02, RC-04 |
| Afirmar valores de preço ou limites numéricos | **Ninguém** (o Tutor nunca; as questões do banco também evitam) | RN-08 |

## 5. Rastreabilidade

| História | Eventos de domínio ([event-storming.md](event-storming.md)) | Agregados ([agregados-e-invariantes.md](agregados-e-invariantes.md)) |
|---|---|---|
| 1 | `AlunoCadastrado`, `FatoMemorizado` | Aluno, Memória longa do aluno |
| 2 | `QuestaoApresentada`, `QuestaoRespondida`, `RespostaCorrigida`, `RevisaoAgendada`, `ProgressoAtualizado` | Questão, Tentativa, Estado de revisão |
| 3 | `SimuladoIniciado`, `QuestaoRespondida`, `RespostaCorrigida`, `RevisaoAgendada`, `SimuladoFinalizado`, `ProgressoAtualizado` | Simulado, Tentativa, Estado de revisão |
| 4 | `QuestaoRespondida`, `RespostaCorrigida`, `RevisaoAgendada`, `FatoMemorizado` | Tentativa, Estado de revisão, Memória longa do aluno |
| 5 | (nenhum: a recusa não gera evento) | Simulado |
| 6 | `FatosRecuperados`, `ProgressoAtualizado` (consumo) | (modelo de leitura: Progresso) |
