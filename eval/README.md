# Eval E2E com BDD (`eval/`)

Suíte de avaliação comportamental do **Tutor AWS** (Fase 4 — issues `#36`, `#37`, `#38`).

## Componentes
- `dataset.json` + `dataset.schema.json` + `schema.py` (`#36`): 17 cenários declarativos validados por schema (incluindo `forbid_tools`) com paridade 1:1 para os 17 arquivos Gherkin em `features/*.feature`.
- `scoring.py` (`#37`): funções puras `normalize_text`, `score_turn` e `score_scenario` com normalização Unicode (`NFKD` sem acento + `casefold`), `forbid_tools` (`D-41`), critérios `RNF-02` (substring fiel do retorno da tool) e conferência de alternativa em texto livre.
- `run_eval.py` (`#38`): runner E2E que acessa **exclusivamente** a `agent-api` (`http://127.0.0.1:8000`, `D-42`), cria usuários de teste isolados pelo próprio `/chat` (modo cadastro, `D-01`), mantém `thread_id` por cenário, pontua com `scoring.py`, publica scores no Langfuse v2 quando configurado (`D-32`, `RNF-08`) e retorna código de saída `0` (todos os turnos aprovados) ou `1` (qualquer falha ou stack indisponível).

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

## Como validar localmente sem rede (testes unitários)
```bash
cd eval
pytest -v
ruff check .
ruff format --check .
bandit -c pyproject.toml -r schema.py scoring.py run_eval.py
```
