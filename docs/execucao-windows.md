# Execução local no Windows (stack e eval)

Sobe `study-api`, `mcp-server`, `agent-api`, Redis e Ollama **sem Docker Compose** (processos locais) e roda a suíte de [eval](../eval/README.md). Para a stack inteira em contêineres, veja [execucao-compose.md](execucao-compose.md). Use PowerShell e um terminal por serviço, sempre a partir da raiz do repositório.

## 1. Pré-requisitos

- Python 3.12 ou superior.
- [Ollama](https://ollama.com) em execução, com o modelo: `ollama pull qwen3:8b`.
- Redis 7. O exemplo usa o Docker dentro do WSL (distribuição `Ubuntu-22.04`).

## 2. Instalação (uma vez)

```powershell
foreach ($s in "study-api", "mcp-server", "agent-api") {
    python -m venv "$s\.venv"
    & "$s\.venv\Scripts\python.exe" -m pip install -e "$s[dev]"
}
python -m venv eval\.venv
eval\.venv\Scripts\python.exe -m pip install -e "eval[dev]"
```

## 3. URLs locais: `127.0.0.1`, nunca `localhost`

No Windows, `localhost` tenta primeiro o endereço IPv6 (`::1`), onde os serviços não escutam. A espera passa do timeout de 1,5 s do `mcp-server` e o `POST /users` falha. Os padrões já usam `127.0.0.1`; se você tiver `STUDY_API_URL`, `REDIS_URL`, `MCP_SERVER_URL` ou `OLLAMA_BASE_URL` definidas (no ambiente ou em `.env`), confira o valor.

## 4. Subir os serviços

```powershell
# terminal 1: Redis (fica em primeiro plano)
wsl -d Ubuntu-22.04 -- docker run --rm -p 6379:6379 redis:7

# terminal 2: study-api
cd study-api
$env:DATABASE_URL = "sqlite:///./study.db"
.venv\Scripts\python.exe -m uvicorn --factory app.main:create_app --port 8001

# terminal 3: mcp-server
cd mcp-server
.venv\Scripts\python.exe -m uvicorn --factory app.main:create_asgi_app --port 8002

# terminal 4: agent-api
cd agent-api
$env:LONG_MEMORY_ENABLED = "false"        # a memória longa exige PostgreSQL com pgvector
$env:CHAT_EVAL_FIELDS_ENABLED = "true"    # só para o eval
$env:OLLAMA_KEEP_ALIVE = "-1"             # mantém o modelo carregado
.venv\Scripts\python.exe -m uvicorn --factory app.main:create_asgi_app --port 8000
```

O modelo padrão é `qwen3:8b` (`LLM_MODEL` e `MEMORY_LLM_MODEL` mudam).

## 5. Conferir

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health   # database = ok
Invoke-RestMethod http://127.0.0.1:8002/health   # study_api = ok
Invoke-RestMethod http://127.0.0.1:8000/health   # tools_loaded = True, redis = available
```

## 6. Aquecer o modelo (antes do eval ou da demonstração)

A primeira chamada carrega o modelo na memória e pode passar do prazo de 30 s do turno; os primeiros cenários reprovam sem que o Tutor tenha errado. Carregue antes e espere a resposta:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:11434/api/generate -ContentType "application/json" `
    -Body '{"model": "qwen3:8b", "keep_alive": -1, "stream": false}'
ollama ps    # o qwen3:8b deve aparecer na lista
```

## 7. Rodar o eval

```powershell
eval\.venv\Scripts\python.exe eval\run_eval.py --model qwen3:8b --json-report eval\report_qwen3.json
```

Leitura do resultado e cenários que saem como `SKIP`: [eval/README.md](../eval/README.md).

## 8. Encerrar

`Ctrl+C` em cada terminal. Para liberar a memória de vídeo: `ollama stop qwen3:8b`.
