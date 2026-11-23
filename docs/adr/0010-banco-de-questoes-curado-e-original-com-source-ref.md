# ADR-0010: Banco de questões curado e original, sem dumps, com `source_ref`

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** proposta da issue #7; a proibição de dumps é da especificação (RC-02); aceito pelo responsável em 2026-11-23
- **Aceite:** decidido pelo responsável em 2026-11-23: alternativa D (banco curado e original) mantida e aceita, com a meta de pelo menos 130 questões (issue #73).

## Contexto

Todo o produto depende de as questões, os gabaritos e as explicações estarem certos: a regra de ouro entrega ao banco a responsabilidade pelo conteúdo ([ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), RNF-02). O RC-02 **proíbe usar dumps de prova ou copiar questões reais**: as questões são originais, baseadas nos domínios do guia oficial, com `source_ref` para a documentação oficial da AWS. O RF-03 pede um seed inicial de cerca de 60 questões em `seed/questions.json`, distribuídas pelos pesos dos domínios, cada uma com `explanation`, `why_wrong` (motivo de cada alternativa errada) e `source_ref`; o carregamento é idempotente (upsert por `id`, RNF-06). As questões ficam em inglês e as explicações em pt-BR (RNF-25); evitam preços e limites numéricos que mudam (RN-08). A issue #18 (F1-08) cria o seed e pede revisão factual do responsável; a issue #23 (F1-13) valida o arquivo por testes.

## Decisão

Adotamos um **banco de questões curado e original**, mantido em arquivo versionado (`seed/questions.json`), **sem dumps nem questões copiadas** (RC-02), em que cada questão traz `source_ref` (seção da documentação oficial da AWS) que sustenta a explicação. A meta do banco é de **pelo menos 130 questões** (decisão do responsável de 2026-11-23, issue #73). O banco é **expansível por arquivo, sem mudar código** (RNF-22), e a revisão factual é do responsável antes de cada lote (issue #18). A autoria é do projeto; **se um LLM for usado só para rascunhar questões, o conteúdo continua passando por revisão humana contra a fonte** e nenhuma questão entra no banco sem `source_ref`. Esse uso do LLM, se ocorrer, é fora do produto e **não é decidido aqui**.

## Alternativas consideradas

### Alternativa A: usar dumps ou questões reais de terceiros

- **Prós:** grande volume e proximidade com o exame, sem custo de autoria.
- **Contras:** **proibido pelo RC-02**; implicações de direitos autorais e de condições do exame **não foram analisadas** (não é consultoria jurídica); a qualidade e a atualidade desses bancos são desconhecidas; arruína o valor de portfólio e a confiança no produto.

### Alternativa B: o LLM gera as questões em tempo de execução

- **Prós:** banco ilimitado e conversa flexível.
- **Contras:** contraria RC-04 e RNF-02 (gabarito e enunciado vindos do modelo); sem revisão nem teste determinístico; é a alternativa (a) da issue #8 e do [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md).

### Alternativa C: o LLM gera um banco offline, publicado sem revisão

- **Prós:** volume rápido e sem tempo de revisão.
- **Contras:** erros factuais entram no gabarito e chegam ao aluno como verdade; sem `source_ref` verificado; a originalidade não é verificável.

### Alternativa D: banco curado e original, com revisão humana e `source_ref` (adotada)

- **Prós:** conteúdo confiável e rastreável à documentação oficial; testes de estrutura possíveis (F1-13); revisão factual explícita; licença clara (obra do projeto).
- **Contras:** ver consequências negativas.

## Consequências

### Positivas

- Conformidade com RC-02 e rastreabilidade de cada questão à documentação oficial (RF-03, RF-07, o `source_ref` aparece na explicação).
- O banco se amplia só por arquivo (RNF-22) e se carrega com `upsert` sem duplicar nem apagar tentativas (RNF-06).
- Testes de estrutura do seed (F1-13): ids únicos, domínios dentro do `exam_spec`, `correct_keys` coerentes, `why_wrong` cobrindo exatamente as erradas, `source_ref` com URL válida, sem padrões de preço.

### Negativas

- **Custo de autoria e revisão**, feito por uma pessoa e **maior do que se previa**: a meta é de **pelo menos 130 questões** (decisão do responsável de 2026-11-23; requisito a registrar na issue #73, enquanto o RF-03 ainda diz cerca de 60), no mínimo 65 para um simulado completo (50 pontuadas e 15 não pontuadas, sempre de 65) e outras 65 para haver simulados diferentes. A **carga de revisão factual do responsável**, em lotes (issue #18), mais que dobra. A **Q-04** (`requisitos.md`, não editado): a parte sobre o tamanho do simulado com banco menor que o exame fica **superada** pelo simulado sempre completo de 65; a parte "não respondidas contam como erradas" segue vigente e coerente com o guia oficial.
- **Um gabarito ou uma explicação errados são erro do projeto:** o banco é a fonte da verdade (RNF-02) e o Tutor os repetirá com confiança. Os testes de F1-13 verificam **estrutura**, não verdade factual; `source_ref` é validado como URL, **não** se a página sustenta a questão (conferência manual).
- **A originalidade não é verificável por teste:** o projeto não pode comparar com dumps (que não usa); a semelhança acidental com questões reais é possível e não detectável.
- **Dificuldade (`difficulty`) subjetiva e não calibrada**, o que afeta a leitura da nota estimada ([ADR-0009](0009-nota-do-simulado-como-estimativa-linear.md)).
- **Envelhecimento:** a documentação da AWS muda e o `source_ref` pode quebrar (link) ou o conteúdo ficar desatualizado; sem rotina de revisão definida. Evitar preços e limites numéricos (RN-08) reduz, não elimina.
- **Valores e conceitos do exame mudam:** se o guia vigente mudar, os domínios e pesos mudam e o banco precisa ser redistribuído (Q-01, issue #11).
- As **perguntas em aberto sobre o esquema** (valores de `difficulty`, lista fechada de tópicos) seguem na D-12.

### Riscos

- **Cópia involuntária de questões reais:** mitigar com autoria própria, a partir da documentação oficial, e a revisão do responsável.
- **Erro factual não detectado:** revisão do responsável por lote; eventual correção de questão já respondida **não reescreve** tentativas antigas (PD-05, a tentativa é imutável); a política de correção de uma questão já publicada e a rotina de revisão dos `source_ref` não estão definidas (D-37).

## Links

- **Requisitos:** [RC-02, RC-04, RF-03, RF-07, RNF-02, RNF-06, RNF-22, RNF-25, RN-08, Q-01, Q-04](../requisitos.md)
- **RFC:** [RFC-0001](../rfc/0001-llm-como-componente-nao-confiavel.md) (situação no [índice de RFCs](../README.md#rfcs))
- **LLD / componentes afetados:** `study-api` (`seed/questions.json`, `infrastructure/seed.py`); issues #18 (F1-08) e #23 (F1-13); [glossário](../dominio/glossario.md#2-questões) (Banco de questões, Fonte)
- **ADRs relacionados:** [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0009](0009-nota-do-simulado-como-estimativa-linear.md); dúvidas [D-12 e D-37](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
