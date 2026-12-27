# Subir a stack com Docker Compose (issue #44)

Um comando sobe tudo: Postgres (com os três bancos da #43), Redis, Langfuse v2, `study-api`, `mcp-server`, `agent-api` e `frontend`. Decisões em [ADR-0021](adr/0021-compose-com-duas-redes-ollama-por-perfil-e-langfuse-fixado.md). Para rodar os serviços sem Docker (desenvolvimento e eval), veja [execucao-windows.md](execucao-windows.md).

## 1. Pré-requisitos

- Docker com Compose v2 (`docker compose version`), 6 GB de memória livres para os contêineres (sem contar o LLM).
- Um **Ollama** com o modelo, de um destes dois jeitos (seção 3): o do seu computador ou o do próprio Compose.
- Acesso à internet na primeira subida (imagens, e o modelo de embeddings do Mem0, ~66 MB, baixado pela `agent-api`).

## 2. Primeira subida

```bash
cp .env.example .env            # PowerShell: Copy-Item .env.example .env
# edite o .env: PREENCHA todos os segredos (vêm vazios), um valor diferente em cada, por exemplo:
#   openssl rand -hex 24
docker compose up --build
```

Use só letras, números e `- _ . ~` nas senhas: elas entram em URLs. O `.env` **não** é versionado.

Os segredos vêm **vazios** no `.env.example` de propósito: se alguma variável obrigatória ficar vazia ou faltar, o Compose recusa a subida e diz qual (`defina REDIS_PASSWORD no .env`); não existe senha de exemplo que "funcione" por esquecimento. Quando tudo estiver `healthy`:

```bash
docker compose ps
```

| Serviço | Porta no host | Quem acessa |
|---|---|---|
| `frontend` | `127.0.0.1:3000` | você, no navegador: <http://127.0.0.1:3000> |
| `agent-api` | `127.0.0.1:8000` | o eval e testes (`/health`, `/chat`) |
| `langfuse` | `127.0.0.1:3001` | você, para ver os traces (desenvolvimento) |
| `study-api`, `mcp-server`, `redis`, `postgres` | **nenhuma** | só os outros contêineres (rede `data`, interna) |

Nenhuma porta fica aberta para a rede local: tudo é `127.0.0.1`. Redes: `data` (interna, sem saída para a internet) com Postgres, Redis, `study-api`, `mcp-server` e `agent-api`; `langfuse-db` (interna) só com Postgres e Langfuse, para o Langfuse (v2, sem correções de segurança) não enxergar a `study-api` nem o `mcp-server`; `edge` com `frontend`, `agent-api` e Langfuse. "Interna" garante sem saída para a internet e sem porta publicada; o seu host alcançar o IP de um contêiner não é garantido nem proibido: medido no Docker Engine dentro do WSL, o host **alcança** (`172.26.0.4:8001`); não medi o Docker Desktop. Não conte com a rede interna para esconder serviço do próprio host.

Conferir cada serviço:

```bash
curl http://127.0.0.1:8000/health                       # agent-api: {"status":"ok","tools_loaded":true,...}
docker compose exec study-api  python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8001/health').read().decode())"
docker compose exec mcp-server python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8002/health').read().decode())"
curl http://127.0.0.1:3000/login -o /dev/null -w "%{http_code}\n"    # 200
curl http://127.0.0.1:3001/api/public/health                          # {"status":"OK","version":"2.95.11"}
```

(`study-api` e `mcp-server` não publicam porta; o `healthy` do `docker compose ps` já é o `GET /health` deles.)

## 2.1 Rodar o eval contra o Compose

O runner do eval exige campos extras no `/chat`. Defina `CHAT_EVAL_FIELDS_ENABLED=true` no `.env` e suba de novo (`docker compose up -d agent-api`). Com o Ollama em CPU, o turno de 30 s pode não bastar: suba `LLM_TIMEOUT_SECONDS` e `AGENT_TURN_TIMEOUT_SECONDS` (máximo 120). Volte `CHAT_EVAL_FIELDS_ENABLED` para `false` depois: os campos não são para uso normal.

## 2.2 Verificar a configuração

```bash
python -m pip install pyyaml        # só se faltar
bash infra/scripts/verify-compose.sh          # estática: asserções + mutações (não precisa de Docker)
bash infra/scripts/verify-compose.sh --run    # com Docker: sobe uma stack descartável e confere o comportamento
# o --run usa projeto próprio e portas altas (13000/18000/13001): roda ao lado da sua stack. Opções:
#   (padrão)           CONSTRÓI com nome próprio (tutor-verify-<pid>-<serviço>:latest) e remove no fim: a sua stack
#                      e as suas imagens tutor-aws-* não são tocadas, mas o build ocupa disco e tempo
#   VERIFY_NO_BUILD=1  não constrói e reaproveita as tutor-aws-*:latest (só lê; exige que já existam)
#   VERIFY_FRONTEND_PORT, VERIFY_AGENT_PORT, VERIFY_LANGFUSE_PORT  mudam as portas do teste
```

A parte estática usa `docker compose config` se houver Docker e PyYAML se não houver (diz qual usou).

## 3. O LLM (Ollama) sem se expor à rede local

A `agent-api` fala com o Ollama por `OLLAMA_BASE_URL`. Duas formas, sem abrir o Ollama à rede:

**A) Ollama do seu computador (padrão do `.env.example`).** `OLLAMA_BASE_URL=http://host.docker.internal:11434`. Funciona no **Docker Desktop** (Windows e macOS). Tenha o modelo: `ollama pull qwen3:8b`.

**B) Ollama dentro do Compose, sem porta no host** (obrigatório no Linux e no Docker dentro do WSL, onde o Ollama do host escuta só em `127.0.0.1` e o contêiner não o alcança; **não** resolva isso com `OLLAMA_HOST=0.0.0.0`, que expõe o Ollama à rede local):

```bash
# no .env: OLLAMA_BASE_URL=http://ollama:11434
docker compose --profile ollama up --build
docker compose exec ollama ollama pull qwen3:8b       # uma vez; fica no volume ollama-models
```

A imagem do Ollama tem mais de 3 GB e cada modelo ocupa vários GB: confira o espaço em disco antes.

Sem Ollama, a stack sobe e fica `healthy` (as tools do MCP carregam), mas o `/chat` devolve erro de LLM.

## 4. O que cada serviço recebe (credenciais)

| Serviço | Banco / recurso | Usuário | Variável que carrega |
|---|---|---|---|
| `study-api` | `study` | `study_app` | `DATABASE_URL` |
| `agent-api` | `memory` (com `vector`) | `memory_app` | `MEMORY_DATABASE_URL`; `REDIS_URL` para o Redis |
| `langfuse` | `langfuse` | `langfuse_app` | `DATABASE_URL` |
| `postgres` | todos | administrador | só ele vê `POSTGRES_PASSWORD` e as três senhas, para o init |
| `mcp-server`, `frontend` | nenhum | — | sem credencial de banco |

## 5. Parar, reiniciar e limpar

```bash
docker compose down            # para e remove os contêineres; os VOLUMES (dados) ficam
docker compose up -d           # sobe de novo com os dados anteriores
docker compose down -v         # APAGA os volumes (Postgres, Redis, modelos do Ollama): recomeço do zero
```

## 6. Problemas comuns

- **Porta ocupada** (`Bind for 127.0.0.1:3000 failed: port is already allocated`): outro programa usa a porta. Pare-o ou mude a porta **do host** no `.env`: `FRONTEND_HOST_PORT` (padrão 3000), `AGENT_API_HOST_PORT` (padrão 8000) e `LANGFUSE_HOST_PORT` (padrão 3001); a porta de dentro do contêiner não muda e o endereço continua `127.0.0.1`. Os padrões 3000 e 8000 são os da documentação (RC-06): se mudar, o navegador e o eval passam a usar a nova.
- **Volume antigo: mudei uma senha no `.env` e a `study-api` não conecta** (`password authentication failed`). O init do Postgres **só roda quando o volume é criado**; mudar o `.env` depois não muda a senha dentro do banco. Escolha: `docker compose down -v` (apaga os dados) e suba de novo, ou reaplique o init sem apagar dados: veja [infra/postgres-init/README.md](../infra/postgres-init/README.md#reexecutar-o-script-em-uma-instância-que-já-existe).
- **O Postgres do Windows/da máquina usa a 5432:** não conflita, o Postgres do Compose não publica porta.
- **`agent-api` fica `unhealthy` ou `starting` por muito tempo:** ela só fica `healthy` quando as tools do `mcp-server` carregam; olhe `docker compose logs mcp-server study-api`.
- **Primeira conversa lenta:** o Ollama carrega o modelo e o Mem0 baixa o modelo de embeddings (~66 MB) na primeira vez; `OLLAMA_KEEP_ALIVE=-1` mantém o modelo carregado.
- **Falta de espaço em disco** durante o `pull` do Ollama (imagem de mais de 3 GB mais o modelo): libere espaço antes; com o disco cheio, o Docker/WSL passa a falhar com "read-only file system".
- **Langfuse:** a conta é criada na primeira subida com `LANGFUSE_ADMIN_EMAIL` e `LANGFUSE_ADMIN_PASSWORD`; mudar essas variáveis depois não altera a conta existente.
- **Windows e `localhost`:** use `127.0.0.1` nos endereços (o `localhost` tenta o IPv6 primeiro).
