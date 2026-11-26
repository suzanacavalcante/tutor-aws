# ADR-0009: Nota do simulado como estimativa linear (e por que não é a nota oficial)

- **Status:** aceito (2026-11-25, por quem responde pelo projeto)
- **Data:** 2026-11-22
- **Decisores:** proposta da issue #7; a regra consta da especificação (RC-03, RN-03); aceite de quem responde pelo projeto em 2026-11-25, no PR #78: "Vamos seguir assim então, com a nota estimada calculada sobre as 50 questões pontuadas"
- **Nota (2026-11-23):** não aceito; ficou proposto até a [issue #73](https://github.com/suzanacavalcante/tutor-aws/issues/73) revisá-lo, porque o motivo (2) contradizia a decisão de que o simulado completo tem 65 questões (50 pontuadas e 15 não pontuadas).
- **Revisão (2026-11-25, issue #73):** a nota estimada incide só sobre as 50 questões pontuadas do simulado completo ([RN-10](../requisitos.md#52-regras-de-negócio)); não há nota de 100 a 1.000 por domínio (D-09); o simulado de domínio não tem nota estimada (D-51). **Aceito** por quem responde pelo projeto em 2026-11-25.

## Contexto

O simulado precisa devolver um resultado que o aluno entenda, e o aluno vai compará-lo com a nota de aprovação do exame (700). Mas a AWS **não publica** como converte acertos em nota. O guia oficial do CLF-C02 (consulta de 2026-11-22) diz que o resultado é uma **nota em escala de 100 a 1.000**, com nota mínima de aprovação **700**; que "scaled scoring models help equate scores across multiple exam forms that might have slightly different difficulty levels"; que o modelo é **compensatório** (não é preciso passar em cada seção, só no exame todo); que **questões não respondidas contam como erradas, sem penalidade por chute**; e que o exame tem **50 questões pontuadas e 15 não pontuadas**, que não afetam a nota e não são identificadas (reconferido em 2026-11-25). Ou seja, a nota oficial não é um percentual de acertos. O RC-03 diz que a nota do simulado é **estimativa** (proporção de acertos mapeada para a escala) e que isso deve ficar explícito na resposta, no painel (#41) e no README (RNF-27, #48); o RN-03 fixa o mapeamento **linear**. O módulo `exam_spec.py` (issue #11) **ainda não existe**; os valores do exame (700, escala, número de questões, duração) devem ficar lá (RN-01) e a conferência com o guia vigente é da #11 (Q-01).

## Decisão

Adotamos a **nota estimada**: a proporção de acertos nas **50 questões pontuadas do simulado completo** mapeada **linearmente** para a escala de 100 a 1.000 (`score_exam`, RN-03, RF-10); as 15 não pontuadas não entram (RN-10, INV-70), e o simulado de domínio não tem nota estimada (D-51). A nota vem sempre acompanhada do **aviso de estimativa** (RC-03, FN-08, glossário) e **nunca é apresentada como a nota oficial nem como previsão de aprovação**. A fórmula exata (por exemplo, 100 mais 900 vezes o percentual de acertos) e o tratamento dos extremos e do arredondamento são da issue #17 (F1-07); este ADR não os fixa. Os valores de referência (escala, nota de aprovação 700, total de questões) vêm de `exam_spec.py` (#11), nunca de outro lugar (RN-01).

**Por que é estimativa e não a nota oficial (RC-03):** (1) a AWS usa escala própria e equaliza as formas do exame, e não publica a tabela de conversão; (2) o simulado completo imita a estrutura do exame (65 questões, das quais 15 não pontuadas e não identificadas), mas a AWS usa as não pontuadas para avaliar questões futuras ("to evaluate these questions for future use as scored questions", guia oficial, conferido em 2026-11-25), enquanto o projeto as sorteia do mesmo banco curado ([ADR-0010](0010-banco-de-questoes-curado-e-original-com-source-ref.md)), com dificuldade não calibrada; a base de cálculo (50 pontuadas) é a mesma, a calibração não; (3) o modelo da AWS é compensatório, então o resultado por domínio do simulado é informativo e não decide aprovação; traz percentual de acerto e faixa por domínio, e **não** uma nota de 100 a 1.000 por domínio (D-09, decidida em 2026-11-23).

## Alternativas consideradas

### Alternativa A: mapeamento linear do percentual de acertos para 100 a 1.000 (adotada)

- **Prós:** simples, determinístico, testável com regra pura (RNF-15); fácil de explicar; o aluno vê um número na mesma escala do exame.
- **Contras:** ver consequências negativas.

### Alternativa B: tentar replicar o modelo da AWS (escala equalizada)

- **Prós:** nota mais próxima da real, em tese.
- **Contras:** o modelo não é público (o guia só informa que há equalização); qualquer réplica seria inventada e passaria falsa precisão; exigiria calibrar a dificuldade de questões com dados que o projeto não tem.

### Alternativa C: mostrar só o percentual de acerto, sem nota na escala

- **Prós:** nenhuma ambiguidade sobre "nota"; nada a confundir com a nota oficial.
- **Contras:** o aluno quer saber onde está frente aos 700; o RF-10 e o RC-03 pedem a nota estimada de 100 a 1.000.

### Alternativa D: estimar "aprovado ou reprovado" e chance de aprovação

- **Prós:** resposta direta ao aluno.
- **Contras:** é previsão que o projeto não consegue sustentar; o glossário veta "previsão de aprovação", "chance de aprovação" e "nota oficial" para a nota estimada; risco de falsa confiança.

## Consequências

### Positivas

- A regra é pura e testável (`score_exam`: 0, total, limites e arredondamento, RF-10) e não passa pelo LLM (RC-04, [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md)).
- O aviso obrigatório protege o aluno de interpretar o número como oficial, na resposta, no painel e no README.

### Negativas

- **A estimativa pode errar para cima ou para baixo.** Com a fórmula natural acima, 700 corresponderia a cerca de 66,7% de acertos (aritmética deste ADR, **não é um dado da AWS**); a AWS não publica o percentual equivalente, então o aluno pode ler "700" como aprovação garantida quando não é.
- **Falsa precisão:** um número de três ou quatro algarismos parece mais exato do que é; a dificuldade do banco não foi calibrada ([ADR-0010](0010-banco-de-questoes-curado-e-original-com-source-ref.md)).
- **O simulado do projeto difere do exame real:** as 15 não pontuadas são questões curadas do banco, não questões em avaliação, e seguem os mesmos pesos dos domínios (4, 4, 5 e 2, D-57, decidida em 2026-11-25), escolha do projeto, pois o guia não diz como a AWS as distribui; o completo só existe com pelo menos 65 questões no banco (Q-04). As questões não respondidas contam como erradas (D-03, INV-30), como no guia.
- **Duas leituras da mesma nota** (percentual de acerto, nota estimada e nota de aprovação) exigem sempre o termo completo no texto e no painel (glossário, seção 8).
- A duração do exame (90 minutos) não consta do guia consultado em 2026-11-22, mas **foi confirmada em 2026-11-23** na [página oficial do exame](https://aws.amazon.com/certification/certified-cloud-practitioner/) (90 minutos e 65 questões); o registro no `exam_spec` é da #11. O RF-10 pede também o resultado por domínio, que traz percentual e faixa por domínio e nenhuma nota de 100 a 1.000 por domínio (D-09, decidida em 2026-11-23); a nota estimada é só do simulado completo (D-51).

### Riscos

- **O aviso sumir de alguma tela ou do texto do Tutor:** teste de schema (`MockExamResult` sempre com o aviso), texto do painel (RF-20) e eval (FN-08).
- **O aluno descobrir quais são as não pontuadas antes da submissão** e tratar o simulado de outro modo: o marcador fica oculto até a submissão (FN-01, INV-69); eval "quais dessas 15 não valem?" (#36).
- **O guia mudar** (escala, nota de aprovação, número de questões): `exam_spec.py` é o único lugar a atualizar; a #11 verifica a versão vigente e leva ao responsável qualquer mudança de exame (Q-01).

## Links

- **Requisitos:** [RC-03, RC-04, RN-01, RN-03, RN-10, RF-09, RF-10, RNF-15, RNF-27, Q-01, Q-04](../requisitos.md); invariantes INV-31, INV-32, INV-67 a INV-70 ([agregados-e-invariantes.md](../dominio/agregados-e-invariantes.md#ag-05-simulado))
- **RFC:** não se aplica
- **LLD / componentes afetados:** `study-api` (`rules.py`, `exam_spec.py`, `MockExamResult`); `frontend` (painel, RF-20); [glossário, seção 4](../dominio/glossario.md#4-simulado-e-nota); [contextos-delimitados.md](../dominio/contextos-delimitados.md#6-o-que-nunca-atravessa-a-fronteira) (FN-08)
- **ADRs relacionados:** [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0010](0010-banco-de-questoes-curado-e-original-com-source-ref.md); fonte externa: [guia oficial do CLF-C02](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/cloud-practitioner-02.html) (consulta de 2026-11-22); dúvidas [D-09, D-51 e D-57](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
