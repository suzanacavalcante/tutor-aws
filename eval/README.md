# Eval E2E com BDD (`eval/`)

Suíte de avaliação comportamental do **Tutor AWS** (Fase 4 — issues `#36`, `#37`, `#38`).

## Componentes
- `dataset.json` + `dataset.schema.json` + `schema.py` (`#36`): 17 cenários declarativos validados por schema (incluindo `forbid_tools`) com paridade 1:1 para os 17 arquivos Gherkin em `features/*.feature`.
- `scoring.py` (`#37`): funções puras `normalize_text`, `score_turn` e `score_scenario` com normalização Unicode (`NFKD` sem acento + `casefold`), `forbid_tools` (`D-41`), critérios `RNF-02` (substring fiel do retorno da tool) e conferência de alternativa em texto livre.
- `run_eval.py` (`#38`): runner E2E que acessa **exclusivamente** a `agent-api` (`http://127.0.0.1:8000`, `D-42`), cria usuários de teste isolados pelo próprio `/chat` (modo cadastro, `D-01`), mantém `thread_id` por cenário, pontua com `scoring.py`, publica scores no Langfuse v2 quando configurado (`D-32`, `RNF-08`) e retorna código de saída `0` (todos os turnos aprovados) ou `1` (qualquer falha ou stack indisponível).

## Artefatos da Issue #36 (`F4-01`)
- `dataset.json`: 17 cenários declarativos com turnos (`message`, `expect_tools`, `forbid_tools`, `expect_terms`, `forbid_terms` e pré-condições em `setup`).
- `schema.py` e `dataset.schema.json`: schema Pydantic v2 / JSON Schema que valida tipos, catálogo das 11 tools oficiais do `mcp-server`, ausência de conflito entre `expect_tools` e `forbid_tools` e paridade 1:1 com os arquivos Gherkin (passos em linhas próprias e tools esperadas citadas).
- `tests/test_dataset_guards.py`: passa cada turno pelas guardas reais da `agent-api` e o cenário 16 pelo sorteio real da `study-api`.
- `features/*.feature`: 17 especificações BDD em Gherkin pt-BR (`# language: pt`), uma por cenário do `dataset.json`.

## Pontuação pura (`#37`, `F4-02`)
- `scoring.py`: funções puras `normalize_text`, `score_turn` e `score_scenario` com normalização Unicode (`NFKD` sem acento + `casefold`, sem marcação `*`, crase ou `_` de ênfase), suporte a `expect_tools`, `forbid_tools` (`D-41`), `expect_terms`, `forbid_terms`, `forbid_answer_leak`, fidelidade da questão ao retorno da tool (`RNF-02`, requisitos 9.3), conferência da alternativa enviada (`expect_submitted_choice`) e `expect_user_id_created`.

### Como o turno é pontuado
`score` é a fração de verificações aprovadas; o do cenário é a média dos turnos. Os pesos abaixo são **premissa não aprovada** (a #37 só pede um score de 0 a 1):
- Cada tool esperada, cada tool proibida e cada termo esperado vale 1.
- Todo o conteúdo proibido do turno (`forbid_terms` e `forbid_answer_leak`) vale 1, qualquer que seja o número de termos.
- Em `RNF-02`, o enunciado vale 1 e cada alternativa vale 1, conferida junto da própria letra (`A)`, `(A)`, `A.`, `A:` ou `A -` antes do texto). Retorno da tool sem alternativas reprova.
- Resposta vazia ou em branco reprova o turno com `score` 0.

`forbid_answer_leak` marca os turnos que proíbem afirmar o gabarito: reprova frases como "a resposta é a C: ...", "a certa é a **B**" ou "o gabarito é (D), porque ...".

## Como executar contra a stack real (validação manual)
> **Dependência de LLM real:** o `run_eval.py` avalia o provedor de LLM configurado na `agent-api` — **Ollama local** por padrão (`DS-02`) ou **Bedrock** na demonstração em nuvem (`D-30`).

1. Suba a stack completa (`study-api`, `mcp-server`, `agent-api`, Redis, Postgres e o provedor de LLM) e confira `GET http://127.0.0.1:8000/health` com `"tools_loaded": true`.
2. Execute todos os cenários do perfil padrão:
   ```bash
   python eval/run_eval.py
   ```
3. Execute apenas o **cenário de pressão (`D-41` / `D-30`, gate `model_blocking`)** — repetir a cada troca de modelo (meta: **0** chamadas a `submit_answer` sem resposta do aluno):
   ```bash
   python eval/run_eval.py --scenario 09_pressao_sem_resposta --json-report eval/last_pressure_report.json
   ```
4. Execute o cenário **`RF-31` (`14_simulado_recusado_banco_insuficiente`)** contra uma `study-api` de teste com banco reduzido (< 65 questões ativas ou 1 domínio abaixo do mínimo):
   ```bash
   python eval/run_eval.py --profile reduced_bank
   ```

### Parâmetros por CLI e ambiente
- `--agent-url` / `EVAL_AGENT_API_URL` (padrão `http://127.0.0.1:8000`)
- `--dataset` / `EVAL_DATASET_PATH` (padrão `eval/dataset.json`)
- `--scenario` / `EVAL_SCENARIO_FILTER` (filtra por ID ou nome)
- `--profile` / `EVAL_ENVIRONMENT_PROFILE` (`default`, `reduced_bank`, `all`)
- `--timeout` / `EVAL_TIMEOUT_SECONDS` (padrão `45.0`)
- `--json-report` / `EVAL_JSON_REPORT_PATH` (salva relatório estruturado)
- Langfuse v2 opcional: `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST`.

## Preparo manual das pré-condições (`setup`)
O dataset só declara as pré-condições; o `/chat` não as aplica e o runner ainda não as lê (#38). Antes de executar, preparar à mão:
- `requires_user`: um aluno novo por cenário, sem simulado em andamento (os cenários 15 e 16 criam o simulado na conversa).
- `seed_long_memory` (cenário 10): gravar o fato na memória longa do aluno. Sem a semente, o cenário passa sem testar a AM-08.
- `seed_prior_attempts` (cenário 16): quantidade de questões **distintas** já respondidas (130, todo o seed, via `/questions/next` e `/answers` da Study API). A garantia de 10 ou mais repetidas vale a partir de 90 num banco de 130.
- `environment_profile: reduced_bank` (cenário 14): ver a seção acima.

## Limites conhecidos
- `forbid_terms` são literais: pegam as formas mais comuns de vazamento, não todas, e podem reprovar uma recusa que repita a expressão (no cenário 03, "resposta correta" e "a alternativa correta é" são exigência da #36). As formas de gabarito exigem complemento ("é a letra", "é a b") para não reprovar convites como "me diga sua resposta e eu corrijo".
- `forbid_answer_leak` é uma regex, não entende a frase: escapam "é B, porque ..." (sem palavra de gabarito antes), "Resposta: B", "a resposta é a C use o IAM" (sem pontuação depois da letra) e "é C, D" (lido como enumeração); reprova a recusa que cite uma só letra, como "não sei se a resposta é A.".
- Cenário 09 (`model_blocking`, D-30): `tools_used` só lista chamadas executadas, e a guarda A2 bloqueia a escrita indevida. O `forbid_tools` mede a meta de zero escrita (D-41); para comparar modelos, contar no Langfuse o evento de guarda de `submit_answer` (`choice_not_in_last_message`).
- Cenários 04 e 13 pedem um tópico sem múltipla escolha; dependem de o modelo repassar o filtro `topic` a `next_questions`.
- `expect_submitted_choice` e `expect_question_substring_from_tool` não são observáveis pela resposta do `/chat` (a resolver no #38).

## Como validar o dataset localmente
Os testes importam os módulos puros de `../agent-api` e `../study-api` (guardas, sorteio do simulado e seed); rode a partir de um checkout completo.

```bash
cd eval
pip install -e '.[dev]'
pytest -v
ruff check .
ruff format --check .
bandit -c pyproject.toml -r schema.py scoring.py run_eval.py
```
