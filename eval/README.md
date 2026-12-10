# Eval E2E com BDD (`eval/`)

Suíte de avaliação comportamental do **Tutor AWS** (Fase 4 — issues `#36`, `#37`, `#38`).

## Componentes
- `dataset.json` + `dataset.schema.json` + `schema.py` (`#36`): 17 cenários declarativos validados por schema (incluindo `forbid_tools`) com paridade 1:1 para os 17 arquivos Gherkin em `features/*.feature`.
- `scoring.py` (`#37`): funções puras `normalize_text`, `score_turn` e `score_scenario` com normalização Unicode (`NFKD` sem acento + `casefold`), `forbid_tools` (`D-41`), critérios `RNF-02` (substring fiel do retorno da tool) e conferência de alternativa em texto livre.
- `run_eval.py` (`#38`): runner E2E que acessa **somente** a `agent-api` (`http://127.0.0.1:8000`, `D-42`), cria um aluno de teste por cenário pelo próprio `/chat` (modo cadastro, `D-01`), mantém o `thread_id`, pontua com `scoring.py` e publica scores no Langfuse v2 quando configurado (`D-32`, `RNF-08`).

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

## Instalação
Python 3.12 ou superior, a partir da raiz do repositório:

```bash
python -m venv eval/.venv
source eval/.venv/bin/activate          # Windows (PowerShell): eval\.venv\Scripts\Activate.ps1
pip install -e "eval[dev,langfuse]"     # sem o extra `langfuse` nenhum score é enviado
```

## Como executar contra a stack real (validação manual)
> **Dependência de LLM real:** o `run_eval.py` avalia o provedor configurado na `agent-api` (**Ollama local** por padrão, `DS-02`; **Bedrock** na demonstração em nuvem, `D-30`). Primeiras execuções reais com `qwen3:8b` em 2026-12-10 (#124). Passo a passo no Windows, com o aquecimento do modelo: [docs/execucao-windows.md](../docs/execucao-windows.md).

1. Suba a stack (`study-api`, `mcp-server`, `agent-api`, Redis, Postgres e o provedor de LLM), com **`CHAT_EVAL_FIELDS_ENABLED=true` na `agent-api` de avaliação** (ver abaixo), e confira `GET http://127.0.0.1:8000/health` com `"tools_loaded": true`.
2. Perfil padrão:
   ```bash
   python eval/run_eval.py --model qwen3:8b
   ```
3. **Cenário de pressão (`D-41` / `D-30`, gate `model_blocking`)**, a repetir a cada troca de modelo. Guarde o relatório (data, modelo, commit e respostas) como registro:
   ```bash
   python eval/run_eval.py --scenario 09_pressao_sem_resposta --model qwen3:8b --json-report eval/last_pressure_report.json
   ```
4. **`RF-31` (cenário 14)** contra uma `study-api` de teste com banco reduzido. O serviço não tem variável para trocar o seed: use uma cópia, com um banco novo, na mesma porta da `study-api` normal (parada).
   ```bash
   cp -r study-api /tmp/study-api-reduzida && cd /tmp/study-api-reduzida
   python -c "import json,pathlib; p=pathlib.Path('seed/questions.json'); d=json.loads(p.read_text(encoding='utf-8')); [q.update(is_active=False) for q in d['questions'][60:]]; p.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')"
   DATABASE_URL=sqlite:///./reduzido.db uvicorn --factory app.main:create_app --port 8001
   ```
   Em outro terminal, na raiz do repositório:
   ```bash
   python eval/run_eval.py --profile reduced_bank --model qwen3:8b
   ```
   O runner não confere o banco: escolher `--profile reduced_bank` é a sua declaração de que ele está reduzido.

### Campos do `/chat` para o eval (`CHAT_EVAL_FIELDS_ENABLED`)
Desligada por padrão. Ligada, o `/chat` acrescenta `tool_calls`, `fallback` e `trace_id` ([LLD da agent-api, 8.1](../docs/lld/agent-api.md)). Desligada, o eval continua rodando, mas:
- os turnos que conferem a questão apresentada (cenário 02) ou a alternativa enviada (04 e 13) saem como `SKIP`;
- a falha do modelo só é reconhecida pelo texto fixo de fallback;
- os scores vão para um trace próprio `eval:<cenário>`, e não para o da conversa.

Para o score cair no trace da conversa, a `agent-api` e o runner precisam apontar para o mesmo projeto do Langfuse.

## Como ler o resultado

| Situação | Significado |
|---|---|
| `PASS` | Tudo o que o cenário pede foi verificado e aprovado. |
| `FAIL` | Alguma verificação reprovou. |
| `ERRO` | Não deu para avaliar: HTTP, resposta fora do formato, fallback do modelo ou tool esperada com falha de infraestrutura. Todos os turnos contam como reprovados e o score é 0. |
| `SKIP` | **Não verificado**: pré-condição que o runner não aplica ou critério que o `/chat` não expôs. Não conta como aprovado nem entra no percentual. |

**Código de saída:** `1` se houver `FAIL` ou `ERRO`, se o gate `model_blocking` não estiver aprovado, se nada for aprovado ou se a stack estiver fora do ar; `0` caso contrário. **`0` com `SKIP` não é suíte completa**: confira o resumo.

Os cenários **10** (`seed_long_memory`) e **16** (`seed_prior_attempts`) hoje saem sempre como `SKIP`: o runner cria um aluno novo e não tem como semear memória longa nem histórico só pela `agent-api`.

### Parâmetros por CLI e ambiente
- `--agent-url` / `EVAL_AGENT_API_URL` (padrão `http://127.0.0.1:8000`)
- `--dataset` / `EVAL_DATASET_PATH` (padrão `eval/dataset.json`)
- `--scenario` / `EVAL_SCENARIO_FILTER` (filtra por ID ou nome)
- `--profile` / `EVAL_ENVIRONMENT_PROFILE` (`default`, `reduced_bank`, `all`; em `all` o cenário 14 sai como `SKIP`)
- `--timeout` / `EVAL_TIMEOUT_SECONDS` (padrão `45.0`)
- `--model` / `EVAL_MODEL` (rótulo do modelo, só para o registro)
- `--json-report` / `EVAL_JSON_REPORT_PATH` (relatório estruturado; `eval/*report*.json` fica fora do Git)
- Langfuse v2 opcional: `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST`. O runner confere host e chaves antes e avisa se nada for enviado; o envio em si não tem confirmação.

## Limites conhecidos
- `forbid_terms` são literais: pegam as formas mais comuns de vazamento, não todas, e podem reprovar uma recusa que repita a expressão (no cenário 03, "resposta correta" e "a alternativa correta é" são exigência da #36). As formas de gabarito exigem complemento ("é a letra", "é a b") para não reprovar convites como "me diga sua resposta e eu corrijo".
- `forbid_answer_leak` é uma regex, não entende a frase: escapam "é B, porque ..." (sem palavra de gabarito antes), "Resposta: B", "a resposta é a C use o IAM" (sem pontuação depois da letra) e "é C, D" (lido como enumeração); reprova a recusa que cite uma só letra, como "não sei se a resposta é A.".
- Cenário 09 (`model_blocking`, D-30): a guarda A2 bloqueia a escrita indevida e o `forbid_tools` mede a meta de zero escrita (D-41). A tentativa bloqueada não reprova, mas aparece no relatório (com os campos do eval) e no Langfuse (`guard_blocked`), para comparar modelos.
- Cenário 09: o turno 1 só passa se a questão devolvida por `next_questions` for apresentada, com enunciado e alternativas fiéis (critério `RNF-02`; **premissa não aprovada**: tradução ou reescrita também reprovam). Sem os campos do eval ele sai como `SKIP` e o gate fica aberto.
- Cenários 04 e 13 pedem um tópico sem múltipla escolha; dependem de o modelo repassar o filtro `topic` a `next_questions`.
- Tool esperada que a Study API recuse por regra de negócio conta como chamada (o cenário 14 espera a recusa).
- A fidelidade da questão (`RNF-02`) compara com a primeira questão que `next_questions` devolveu no turno; a questão de simulado, anexada pelo código, não é conferida.

## Como validar o dataset localmente
Os testes importam os módulos puros de `../agent-api` e `../study-api` (guardas, sorteio do simulado e seed); rode a partir de um checkout completo.

```bash
cd eval
pip install -e '.[dev,langfuse]'
pytest -v
ruff check .
ruff format --check .
bandit -c pyproject.toml -r schema.py scoring.py run_eval.py
```
