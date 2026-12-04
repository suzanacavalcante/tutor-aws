# `tools/question-drafts` — Ferramenta local de rascunhos e verificador de fontes

Ferramenta de quem mantém o banco de questões CLF-C02 ([ADR-0015](../../docs/adr/0015-rascunhos-de-questoes-por-llm-com-revisao-humana.md), **RF-36**, **RN-11**, **RN-12**, **D-62**, **D-63**, **D-64**).

> **Fora dos serviços:** roda apenas na máquina de quem mantém o banco. Não entra no `docker-compose`, nenhuma tool MCP a expõe e o Tutor nunca a chama.

## Instalação local

```bash
cd tools/question-drafts
python -m venv .venv
# Windows: .\.venv\Scripts\activate
pip install -e ".[dev,bedrock]"
```

- **Credenciais AWS (RNF-03):** o revisor no Bedrock usa a cadeia padrão de credenciais da sua máquina (`AWS_PROFILE` / `~/.aws/credentials`). Nunca coloque credenciais no repositório.
- **Recuo local sem Bedrock (D-64, opção A):** use `--provider ollama` no `review` com um modelo de família diferente do gerador (`QD_OLLAMA_GENERATOR_MODEL` e `QD_OLLAMA_REVIEWER_MODEL`).

## Comandos

### 1. Gerar rascunhos (máximo 20 por lote, `D-62`)

```bash
python -m question_drafts generate \
  --domain cloud_concepts \
  --topic cloud_benefits \
  --source-ref https://docs.aws.amazon.com/whitepapers/latest/aws-overview/six-advantages-of-cloud-computing.html \
  --count 5
```

- Grava em `question-drafts/` (ignorado pelo Git, fora de `seed/`), sempre com `"draft": true` (**INV-74**).
- Qualquer saída inválida do LLM é descartada; nada da saída é executado (**AM-33**).

### 2. Rodar o LLM revisor (somente suspeitas, nunca aprova)

```bash
python -m question_drafts review \
  --drafts-file question-drafts/drafts_20261204T150000Z_cloud_benefits.json
```

- Usa Bedrock por padrão (recuo: `--provider ollama`).
- **Nunca altera o arquivo de rascunhos** nem aprova/reprova questões.
- Gera `<arquivo>_review_report.md` para anexar ao PR do lote.

### 3. Verificar fontes do seed (`RF-36`, `D-63`)

Rodar **a cada lote** e **antes de cada demonstração**:

```bash
python -m question_drafts check-sources
```

- Lista todas as URLs de `source_ref` em `study-api/seed/questions.json` que retornam `404`, redirecionam (`3xx`) ou falham na rede (código de saída `1` se houver problemas).

### 4. Calcular métrica de aproveitamento para o PR (ADR-0015)

```bash
python -m question_drafts promote-stats --generated 10 --approved 7
```

## Testes (sem rede)

```bash
pytest -q
ruff check .
ruff format --check .
bandit -c pyproject.toml -r question_drafts -q
```
