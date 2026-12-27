# ADR-0021: Compose com duas redes, portas só em 127.0.0.1, Ollama por perfil e Langfuse 2.95.11 com chaves criadas no primeiro boot

- **Status:** proposto (implementado na issue #44; pendente de aprovação por quem responde pelo projeto)
- **Data:** 2026-12-26
- **Decisores:** as regras de portas (D-42), de credenciais (D-21) e do Langfuse (D-32, ADR-0007) já estão decididas; as escolhas de rede, do Ollama, da proteção dos contêineres e do primeiro boot do Langfuse são do dev-engineer, para revisão do Tech Lead

## Contexto

A #44 entrega o `docker compose up --build` com Postgres (init da #43), Redis, Langfuse v2, `study-api`, `mcp-server`, `agent-api` e `frontend`. As decisões que vêm prontas: publicar no host só `frontend` (3000) e `agent-api` (8000), mais o Langfuse, sempre em `127.0.0.1` (D-42, RNF-07); `mcp-server`, `study-api`, Redis e Postgres sem porta publicada (AM-04); cada serviço só com a credencial do seu banco (D-21, AM-19); Langfuse v2 com tag 2.x fixa e uso só local (D-32, ADR-0007, AM-29); Ollama alcançável pela `agent-api` sem se expor à rede local (D-42, AM-27), "a forma depende do ambiente". Ficaram em aberto como isolar a rede, como alcançar o Ollama e como o Langfuse ganha as chaves que a `agent-api` usa, sem passo manual.

## Decisão

1. **Duas redes.** `data` é **interna** (`internal: true`: sem saída para a internet e sem alcance do host): Postgres, Redis, `study-api` e `mcp-server`. `edge` é comum: `frontend`, `agent-api`, Langfuse e, se ligado, o Ollama. A `agent-api` e o Langfuse ficam nas duas (falam com o Postgres e publicam porta). Um contêiner só em rede interna não consegue publicar porta, e é isso que se quer para os quatro de `data`; o `frontend` fica só em `edge`, então **não enxerga** a `study-api` nem o Postgres.
2. **Portas:** `127.0.0.1:3000` (frontend), `127.0.0.1:8000` (agent-api) e `127.0.0.1:3001` (Langfuse, para desenvolvimento; `LANGFUSE_HOST_PORT` muda). Nada mais é publicado.
3. **Ollama por perfil, sem porta no host.** O serviço `ollama` (`ollama/ollama` com tag fixa) fica no perfil `ollama`, só na rede `edge` e sem `ports`: a `agent-api` o alcança por `http://ollama:11434` e a rede local não o vê. O padrão do `.env.example` é o **Ollama do próprio computador** via `host.docker.internal` (com `extra_hosts: host-gateway`), que funciona no Docker Desktop. No Linux e no Docker dentro do WSL, o Ollama do host escuta só em `127.0.0.1` e o contêiner **não o alcança** (verificado: `Connection refused`); a saída *não* é abri-lo a `0.0.0.0` (exporia o Ollama à rede local), e sim usar o perfil.
4. **Credenciais:** cada serviço recebe só a URL do seu banco (`study_app` → `study`, `memory_app` → `memory`, `langfuse_app` → `langfuse`); a senha do administrador só vai ao Postgres; `${VAR:?mensagem}` faz o `compose` recusar a subida com variável obrigatória ausente. A senha do Redis (`--requirepass`) vai pelo ambiente e não pela linha de comando.
5. **Healthchecks de verdade** (chamam o `GET /health` do próprio serviço, não só a porta): Postgres por TCP (`pg_isready -h 127.0.0.1`: durante o init o servidor temporário só escuta no socket, então `healthy` só aparece depois do init), Redis (`PING`), Langfuse (`/api/public/health`), `study-api` e `mcp-server` (urllib dentro do contêiner; o do `mcp-server` só responde 200 com a `study-api` de pé), `agent-api` (só `healthy` com `status: ok`, isto é, tools do MCP carregadas; `degraded` também responde 200) e `frontend` (`/login`). Ordem por `depends_on: service_healthy`: Postgres → `study-api` → `mcp-server` → `agent-api` (também depende de Redis e Postgres) → `frontend`. **A `agent-api` não depende do Langfuse** (opcional, RNF-08).
6. **Langfuse 2.95.11** (a mais alta da v2 no Docker Hub na consulta do ADR-0007), `TELEMETRY_ENABLED=false`, cadastro desativado (`AUTH_DISABLE_SIGNUP`) e organização, projeto, usuário e **chaves criados no primeiro boot** (`LANGFUSE_INIT_*`) com os valores do `.env`; a `agent-api` usa as mesmas chaves. Sem passo manual na interface.
7. **Contêineres da aplicação mais fechados:** `cap_drop: [ALL]`, `no-new-privileges` e `restart: unless-stopped` em `study-api`, `mcp-server`, `agent-api` e `frontend` (já rodavam sem root). Postgres, Redis e Langfuse ficam sem `cap_drop`: as imagens oficiais trocam de usuário na partida.
8. **Volumes nomeados:** `postgres-data`, `redis-data` (AOF ligado: o rascunho do simulado sobrevive a reinício, ADR-0014) e `ollama-models`.
9. **`HOST=0.0.0.0` no `mcp-server`:** o FastMCP só liga a proteção de `Host` para endereço de loopback; com `0.0.0.0` ela fica desligada e o nome `mcp-server:8002` é aceito. Seguro porque `data` é interna.

## Alternativas consideradas

- **Uma rede só (padrão do Compose):** mais simples, mas Postgres, Redis e `study-api` teriam saída para a internet e o `frontend` alcançaria a `study-api` (AM-04). Descartada.
- **Ollama sempre no Compose:** não há Ollama do host a configurar, mas a imagem é grande (mais de 3 GB), o modelo é baixado a cada volume novo e, sem GPU, fica lento onde já existe um Ollama com GPU. Por isso é perfil, não padrão.
- **`OLLAMA_HOST=0.0.0.0` no host:** alcança o Ollama do WSL/Linux, mas o expõe à rede local. Descartada pela D-42.
- **`network_mode: host`:** alcançaria o Ollama em `127.0.0.1`, mas derrubaria o isolamento de rede e os nomes de serviço; só funciona em Linux. Descartada.
- **Criar o projeto e as chaves do Langfuse pela interface:** passo manual que quebra o "um comando". Descartada.
- **Segredos por Docker secrets:** melhor para produção; o Compose local usa `.env` (fora do Git). Fica para a AWS (ADR-0011).

## Consequências

- **Positivas:** um comando sobe tudo; o isolamento da D-42 e da D-21 é verificável (`docker compose ps`, rede, conexões por usuário); falhas de configuração aparecem na subida (`:?`) e não em tempo de execução; o Langfuse nasce configurado.
- **Negativas:** (a) a `agent-api` precisa de saída para a internet na primeira execução (modelo do `fastembed`, ~66 MB, baixado em execução e **sem volume**: baixa de novo a cada contêiner novo; um volume exigiria acertar o dono da pasta); (b) o `.env` tem várias senhas, que entram em URLs e por isso devem ter só letras, números e `-_.~`; (c) o init do Postgres só roda com o volume vazio: trocar senha no `.env` depois não muda o banco (README da #43); (d) o Ollama do host não é alcançável de dentro do WSL/Linux sem abrir a rede: quem está nesse ambiente usa o perfil; (e) `pgvector/pgvector:pg16` é uma tag móvel (RC-01); fixar por digest é uma decisão de manutenção; (f) sem limites de memória nem CPU (opcionais na issue).
- **Riscos:** a imagem `langfuse/langfuse:2.95.11` não recebe correções de segurança (ADR-0007): uso local; antes de qualquer exposição, o gatilho de migração para a v4.
