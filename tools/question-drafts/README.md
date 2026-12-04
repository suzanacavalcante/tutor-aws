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

- **Só roda dentro do repositório:** `question_drafts/exam_spec.py` lê `study-api/app/domain/exam_spec.py` por caminho de arquivo (acoplamento de leitura: a `study-api` continua sendo a fonte única de domínios e tópicos, RN-01, RNF-21). Por isso o `pip install -e` precisa ser feito a partir do clone; um pacote instalado fora dele falha com `FileNotFoundError`. A ferramenta apenas **lê** o seed (`check-sources`) e **nunca escreve** em `study-api/seed/`.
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

- Grava em `question-drafts/` na raiz do repositório, qualquer que seja o diretório atual (ignorado pelo Git, fora de `seed/`), sempre com `"draft": true` (**INV-74**).
- Qualquer saída inválida do LLM é descartada; nada da saída é executado (**AM-33**).

### 2. Rodar o LLM revisor (somente suspeitas, nunca aprova)

```bash
python -m question_drafts review \
  --drafts-file ../../question-drafts/drafts_20261204T150000Z_cloud_benefits.json
```

- Usa Bedrock por padrão (recuo: `--provider ollama`); o modelo padrão está em `QD_BEDROCK_REVIEWER_MODEL_ID` (veja a tabela de configuração).
- Os caminhos dos exemplos assumem o diretório `tools/question-drafts` (passo da instalação); `question-drafts/` fica na raiz do repositório, daí o `../../`.
- **Nunca altera o arquivo de rascunhos** nem aprova/reprova questões.
- Gera `<arquivo>_review_report.md` para anexar ao PR do lote.

### 3. Verificar fontes do seed (`RF-36`, `D-63`)

Rodar **a cada lote** e **antes de cada demonstração**:

```bash
python -m question_drafts check-sources
```

- Lista todas as URLs de `source_ref` em `study-api/seed/questions.json` que retornam `404`, redirecionam (`3xx`), falham na rede ou têm host inválido (`invalid_host`: fora de `https://*.aws.amazon.com`; não gera requisição). Código de saída `1` se houver problemas. Questões com `is_active=false` só entram com `--include-inactive`.
- Erros esperados dos comandos (arquivo ausente, URL recusada, saída recusada, falha do Bedrock etc.) saem em uma linha `erro: ...` no stderr com código de saída `2`.

### 4. Calcular métrica de aproveitamento para o PR (ADR-0015)

```bash
python -m question_drafts promote-stats --generated 10 --approved 7
```

## Configuração (`QD_*`)

Variáveis de ambiente lidas por `question_drafts/config.py` (`DraftToolSettings`, prefixo `QD_`). Os padrões abaixo refletem o código atual; em caso de divergência, vale o `config.py`.

| Variável | Padrão | Efeito |
|---|---|---|
| `QD_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Endereço do Ollama local (gerador e recuo do revisor). |
| `QD_OLLAMA_GENERATOR_MODEL` | `qwen2.5:14b` | Modelo do gerador no Ollama. |
| `QD_OLLAMA_REVIEWER_MODEL` | `llama3.1:8b` | Modelo do revisor no recuo `--provider ollama`; deve ser de família diferente do gerador (D-64, opção A). |
| `QD_BEDROCK_REGION` | `us-east-1` | Região do Bedrock Runtime. |
| `QD_BEDROCK_REVIEWER_MODEL_ID` | `anthropic.claude-sonnet-5-5` | Modelo do revisor no Bedrock (Claude Sonnet 5.5). **O ID não foi confirmado na documentação oficial da AWS.** Se a conta exigir inference profile regional, sobrescreva com o ID com prefixo `us.` ou `global.`. Confira o padrão atual em `config.py`. |
| `QD_MAX_BATCH_SIZE` | `20` | Teto de rascunhos por geração; aceita de 1 a 20 (D-62). |
| `QD_HTTP_TIMEOUT_SECONDS` | `15.0` | Timeout ao baixar a página da fonte (0 a 120 s). |
| `QD_LLM_TIMEOUT_SECONDS` | `120.0` | Timeout das chamadas ao LLM (0 a 600 s). |
| `QD_MAX_SOURCE_CHARS` | `24000` | Máximo de caracteres da fonte enviados ao modelo (1000 a 100000). |
| `QD_OUTPUT_DIR` | `<raiz>/question-drafts` | Diretório dos rascunhos (também `--output-dir` no `generate`; veja as regras de saída em Segurança). |
| `QD_SEED_PATH` | `<raiz>/study-api/seed/questions.json` | Seed lido pelo `check-sources`. |

## Segurança e custo

- **Fonte restrita:** só aceita URLs `https` de `aws.amazon.com` e subdomínios. Redirecionamentos são seguidos à mão (no máximo 3) e cada destino é validado antes da requisição, então só valem destinos dentro da AWS. A resposta tem teto de 2 MiB e só é aceita como texto (`text/html`, `text/plain` ou `application/xhtml+xml`).
- **Conteúdo da página é dado, não instrução (AM-33):** o texto da fonte entra no prompt dentro da tag `<UNTRUSTED_AWS_DOCUMENTATION_DATA>`, a saída do LLM é validada contra o esquema e nada dela é executado.
- **Limite de 20 rascunhos** por geração e também por arquivo na revisão (`D-62`). O `review` recusa um arquivo com mais de 20 rascunhos.
- **Custo no Bedrock:** cada rascunho revisado faz uma chamada ao modelo e reenvia a fonte (até `QD_MAX_SOURCE_CHARS`, ~24 mil caracteres por padrão). Um lote de 20 rascunhos são 20 chamadas com a fonte inteira em cada uma.
- **Credenciais** pela cadeia padrão do AWS SDK (perfil/ambiente); nunca no repositório (RNF-03).
- **Rascunhos** ficam em `question-drafts/`, fora do Git (`.gitignore`).
- **Regras de saída** (`generate --output-dir` e `review --output`): qualquer caminho com `seed` entre os diretórios pais é recusado, sem exceção; caminho fora de `question-drafts/` só com `--allow-outside`. O `review --output` nunca pode ser o próprio arquivo de rascunhos de entrada, e sobrescrever um relatório já existente exige `--force`.
- **Relatório do revisor:** o texto vindo do modelo tem o Markdown escapado e, quando a chamada ao modelo falha, o relatório mostra só o tipo da exceção (sem mensagem).
- **O revisor nunca aprova:** só aponta suspeitas; a aprovação é revisão humana (ADR-0015).

### Limitações conhecidas

- A validação de URL confere o **nome do host**, não o IP resolvido: ataques de DNS rebinding não são cobertos. O risco é aceito porque a ferramenta roda só na máquina de quem mantém o banco, com URLs informadas por essa pessoa.
- Não há CI para `tools/` (os testes abaixo rodam apenas localmente). Pendência.

## Testes (sem rede)

```bash
pytest -q
ruff check .
ruff format --check .
bandit -c pyproject.toml -r question_drafts -q
```
