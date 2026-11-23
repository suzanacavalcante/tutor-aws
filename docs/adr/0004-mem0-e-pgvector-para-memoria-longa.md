# ADR-0004: Mem0 e pgvector para a memória longa

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** proposta da issue #7; Mem0 e pgvector constam da stack decidida (RC-01); aceito pelo responsável em 2026-11-23
- **Aceite:** decidido pelo responsável em 2026-11-23: alternativa C (Mem0 OSS com pgvector) confirmada como está escrita.

## Contexto

A **memória longa** guarda **fatos do aluno** ("confundo S3 com EBS", "minha prova é dia 20") e os recupera em conversas novas, com escopo por `user_id` (RF-18). Nunca grava gabarito nem conteúdo de questão como fato (RF-18, FN-02). A degradação é graciosa: se falhar, o chat segue sem memória longa (RNF-08, T-02). O RC-01 fixa Mem0 OSS com pgvector e fastembed (`BAAI/bge-small-en-v1.5`, 384 dimensões). No grafo, `recall` lê e `remember` grava (RF-15, [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md)). A porta `LongMemory` (`recall`, `remember`) isola o adaptador (issue #30, RNF-22).

## Decisão

Adotamos o **Mem0 OSS com pgvector** (vetores no PostgreSQL) como adaptador da porta `LongMemory`, com embedder local (fastembed) e o LLM do projeto para extrair fatos, e escopo por `user_id`. A memória longa é **melhor esforço e opcional**: qualquer falha é logada e o chat segue (RNF-08). **A fonte única da verdade sobre o aluno é a Study API**; o fato "minha prova é dia 20" pode divergir de `exam_date` e o Tutor deve preferir `get_user_profile` (D-15, HR-08).

## Alternativas consideradas

### Alternativa A: RAG próprio sobre pgvector

- **Prós:** controle total da extração, do esquema e do que é gravado; nenhuma biblioteca de memória de terceiros; vocabulário alinhado ao glossário.
- **Contras:** é preciso escrever e manter extração de fatos, deduplicação, atualização de fato contraditório e recuperação; mais código e mais testes para um recurso que o RNF-08 já trata como opcional; foge do objetivo de usar uma ferramenta de memória do mercado.

### Alternativa B: resumo rolante no prompt

- **Prós:** sem banco vetorial, sem embedder, sem modelo a baixar (T-06); o mais simples.
- **Contras:** o resumo cresce ou perde detalhe; consome tokens em todo turno (RNF-24, T-03); não recupera por relevância; mistura o fato do aluno com o prompt, o que aumenta a superfície de injeção indireta.

### Alternativa C: Mem0 OSS com pgvector (adotada)

- **Prós:** a biblioteca cobre extração, atualização e recuperação; o pgvector reaproveita o PostgreSQL (uma instância, RC-01); suportado pelo Mem0 como armazenamento vetorial (documentação do Mem0, consulta de 2026-11-22).
- **Contras:** ver consequências negativas.

### Alternativa D: sem memória longa

- **Prós:** elimina a dependência; nada de dado pessoal a mais (Q-11).
- **Contras:** o Tutor não lembra erros recorrentes nem a data da prova entre conversas, que é parte do valor pedagógico (RF-16, RF-18).

## Consequências

### Positivas

- Personalização entre conversas sem reescrever extração e recuperação.
- Um banco só a operar, pois o pgvector vive no PostgreSQL (extensão `vector`, issue #43); o pgvector aceita vetores de até 16.000 dimensões e índices HNSW e IVFFlat de até 2.000 dimensões, então as 384 do embedder escolhido cabem (README do pgvector, consulta de 2026-11-22; a dimensão do modelo vem do RC-01 e **não foi conferida** na fonte do fastembed).
- Falha isolada: sem Mem0 o estudo e a correção seguem (RNF-08).

### Negativas

- **Extração de fatos usa o LLM:** custo e latência a mais por turno quando o `remember` bloqueia a resposta (RNF-14, decisão de F3-05 e F3-06), e depende do provedor em revisão (D-25, D-34). Nem a qualidade da extração nem a latência real foram medidas.
- **Embedder voltado ao inglês** com conversa em pt-BR: o recall de fatos em português pode ser pior (T-07, Q-05, **não resolvida**; pode virar débito técnico).
- **Isolamento do banco:** o Mem0 usa "o mesmo Postgres" (issue #30); se compartilha banco e credenciais com o Estudo, o processo do Tutor poderia ler a tabela de questões (D-21, PD-14, HR-05).
- **Dados pessoais** (fatos e mensagens) sem política de retenção ou exclusão (Q-07, Q-11); se o Bedrock (alvo do ADR-0011, aceito; adaptador em aberto, D-34) for adotado, os fatos podem ser processados fora do Brasil (D-31).
- **Risco de duas verdades** (D-15) e de **injeção indireta**: um fato com texto do aluno reaparece no recall; só há mitigação por prompt (E3 do system design).
- **O filtro "nunca gravar gabarito como fato" é melhor esforço** (regra de prompt e filtro, sem garantia estrutural, FN-02).
- **Modelo do fastembed a baixar** na primeira execução ou na build: imagem maior ou atraso inicial (T-06); o download real e a extração real ficam sem teste automatizado (issue #30, RNF-28).
- A versão do Mem0 e a dos clientes **não estão fixadas** nos requisitos; a documentação consultada não informa o padrão de `embedding_model_dims` no cliente Python (não verificado; conferir na #30).

### Riscos

- **Recall ruim em pt-BR:** validar manualmente (conversa nova lembra "confundo S3 com EBS"); se insuficiente, extrair fatos em inglês ou trocar o embedder (Q-05, exige decisão do responsável).
- **Vazamento de gabarito por fato:** coberto só por prompt e filtro; revisar no eval.

## Links

- **Requisitos:** [RF-18, RNF-08, RNF-22, RNF-24, RC-01, T-02, T-06, T-07, Q-05, Q-07, Q-11](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** `agent-api` (`ports.py`, `adapters/mem0_memory.py`); `postgres` com a extensão `vector` (issue #43); [system-design.md](../arquitetura/system-design.md#7-dados-e-estado)
- **ADRs relacionados:** [ADR-0003](0003-redis-para-memoria-curta.md), [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md), [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md), [ADR-0008](0008-estilo-interno-clean-hexagonal.md); dúvidas [D-15, D-21](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
