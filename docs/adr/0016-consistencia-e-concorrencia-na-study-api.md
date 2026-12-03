# ADR-0016: Consistência e concorrência na study-api

- **Status:** aceito (2026-12-02), pendente de conferência por quem responde pelo projeto na aprovação do fechamento da Fase 1
- **Data:** 2026-12-02
- **Decisores:** quem responde pelo projeto. Proposta do dev-engineer, revisada pelo Tech Lead nos PRs #97, #98 e #99 (issues #20, #21 e #22); registro consolidado no fechamento da Fase 1 (issue #25), a ser conferido por quem responde pelo projeto na aprovação do fechamento.

## Contexto

A study-api é a fonte única da verdade e atende o mesmo aluno por chamadas simultâneas (o Tutor pode disparar tools em paralelo, e o envio automático do simulado concorre com o envio manual: [ADR-0014](0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md)). Contra Postgres real, três problemas apareceram nas revisões:

1. **Deadlock em `/questions/next`** (PR #97): gravações de `served_questions` em ordens diferentes travavam linhas em ordem cruzada.
2. **Dois simulados completos em andamento para o mesmo aluno** (PR #98, INV-54): a checagem em código passava nas duas criações simultâneas (com 8 simultâneas, 25 de 40 tentativas viraram 201, em vez de 5). O mesmo cruzamento de ordem aparecia no envio de dois simulados com questões em comum.
3. **Progresso incoerente** (PR #99): os vários `SELECT` de `GET /users/{id}/progress` em `READ COMMITTED` viam versões diferentes do banco (212 de 400 leituras divergentes com um escritor contínuo).

O SQLite dos testes padrão não reproduz nenhum dos três; só o Postgres os revela.

## Decisão

Adotaremos três mecanismos, todos na camada de infraestrutura e aplicação, sem mudar as regras do domínio:

1. **Gravações em ordem determinística, com `ON CONFLICT`, e retry em erro transitório.** `served_questions.serve_many` emite um único `INSERT ... ON CONFLICT (user_id, question_id) DO UPDATE` em ordem de `question_id`; `attempts.add_many`, `review_states.get_many_locked` (`SELECT ... FOR UPDATE`) e `review_states.upsert_many` seguem a mesma ordem. `translate_transient_errors` converte `DeadlockDetected` e `SerializationFailure` (SQLSTATE `40P01` e `40001`) em `TransientConflictError`, e `run_with_retry` (3 tentativas, espera de 50 ms vezes a tentativa) refaz a operação inteira em transação nova nos casos de uso de `/questions/next`, criação e envio de simulado. Esgotadas as tentativas, a resposta é um 409 padronizado, nunca 500 nem a mensagem do driver.
2. **Invariante no banco, não só no código.** O INV-54 vale por um índice único parcial, `uq_mock_exams_user_full_in_progress` em `(user_id) WHERE kind = 'full' AND status = 'in_progress'`; a violação desse índice (e só dela) vira o mesmo 409 da checagem em código. A checagem em código fica como caminho rápido e para a mensagem.
3. **Snapshot único em `GET /users/{id}/progress`.** A transação de leitura começa com `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY` (`begin_snapshot`). O abandono sob demanda (que escreve) termina antes, em transação própria. Os demais casos de uso seguem em `READ COMMITTED`.

## Alternativas consideradas

### Alternativa A: só checagem e lock em código (aplicação)

- **Prós:** sem depender de recurso do Postgres; mesmo código nos dois bancos.
- **Contras:** a corrida passa pela checagem (reproduzida: 2 de 2 criações simultâneas venceram); lock de aplicação não protege contra outra instância nem contra escrita direta.

### Alternativa B: `SERIALIZABLE` em todos os casos de uso

- **Prós:** elimina anomalias sem pensar caso a caso.
- **Contras:** mais falhas de serialização e retry em tudo, inclusive onde o problema não existe; custo sem necessidade medida.

### Alternativa C: `advisory lock` por aluno

- **Prós:** serializa tudo do mesmo aluno com pouco código.
- **Contras:** específico do Postgres, segura o aluno inteiro por operação, sem equivalente no SQLite dos testes; não substitui a garantia do índice.

### Alternativa D: progresso por uma única consulta SQL, ou pela leitura em `READ COMMITTED`

- **Prós:** nenhuma configuração de isolamento.
- **Contras:** uma consulta só para todos os agregados fica difícil de ler e testar; em `READ COMMITTED` os somatórios divergem (medido).

### Alternativa E: não fazer nada

- **Prós:** zero custo.
- **Contras:** 500 por deadlock, dois completos simultâneos (viola INV-54) e progresso incoerente com o aluno respondendo.

## Consequências

### Positivas

- N criações simultâneas de completo dão exatamente um 201 e N-1 409; deadlock deixa de chegar ao aluno como 500.
- `/progress` devolve totais que batem entre si sem travar escritores nem precisar de retry (leitura somente leitura não falha por serialização).
- Os 8 testes em Postgres (`test_serve_concorrente_postgres.py`, `test_mock_exam_concorrencia_postgres.py`, `test_progress_snapshot_postgres.py`) reproduzem cada problema e guardam a correção.

### Negativas

- Parte do comportamento só se prova em Postgres: no SQLite padrão esses 8 testes ficam pulados, e **não há CI** que os rode ([débito técnico](../debito-tecnico.md): "Sem CI").
- Não há migração: o índice único parcial só existe em banco criado do zero (`create_all`); banco antigo precisa do `CREATE UNIQUE INDEX` à mão ([débito técnico](../debito-tecnico.md): "Sem migração de banco").
- Um retry refaz a operação inteira e adiciona latência sob contenção.

### Riscos

- Um caso de uso novo que grave várias linhas em outra ordem reintroduz deadlock. Mitigação: regra de revisão (gravar em ordem de chave) e os testes em Postgres.
- O retry de 3 tentativas pode esgotar sob contenção alta e devolver 409; o cliente pode repetir a chamada.
- O p95 de `/progress` sob carga (RNF-13, QA-09) não foi medido; o snapshot não foi avaliado em carga.

## Links

- **Requisitos:** RF-10, RF-12, RF-13, RNF-13, RNF-28, INV-54.
- **RFC:** não se aplica.
- **LLD / componentes afetados:** [lld/study-api.md](../lld/study-api.md) (seções 5.6, 5.7, 5.8 e 9): `served_questions`, `attempts`, `review_states`, `mock_exams`, `db.py` (`begin_snapshot`) e `application/retry.py`.
- **ADRs relacionados:** [ADR-0008](0008-estilo-interno-clean-hexagonal.md) (a infraestrutura traduz erros do banco para erros de domínio); [ADR-0014](0014-rascunho-do-simulado-no-redis-e-envio-automatico-pela-agent-api.md) (envio automático concorre com o manual).
