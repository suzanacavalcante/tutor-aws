# Init do Postgres (issue #43, F6-01)

Cria, na **mesma instância**, três bancos com um usuário próprio cada um (D-21, AM-19 do [threat model](../../docs/seguranca/threat-model.md)):

| Banco | Usuário | Para quê | Extensão | Senha (variável de ambiente) |
|---|---|---|---|---|
| `study` | `study_app` | `study-api` (questões, tentativas, simulados) | nenhuma | `STUDY_DB_PASSWORD` |
| `memory` | `memory_app` | `agent-api` (memória longa: Mem0 + pgvector) | `vector` | `MEMORY_DB_PASSWORD` |
| `langfuse` | `langfuse_app` | Langfuse v2 (observabilidade, D-32) | nenhuma | `LANGFUSE_DB_PASSWORD` |

Cada usuário entra **só no seu banco**: o `CONNECT` foi revogado de `PUBLIC` em cada banco (e também em `template1`, em `postgres` e no `POSTGRES_DB`, qualquer que seja o nome dele). Um serviço comprometido, como a `agent-api`, que só recebe a credencial do `memory`, não consegue ler a tabela de questões do `study`.

## Atenção: só roda na primeira criação do volume

A imagem oficial do Postgres executa os arquivos de `/docker-entrypoint-initdb.d/` **uma única vez, quando o diretório de dados está vazio**. Em um volume que já existe, o init é ignorado (o log diz `Skipping initialization`). Consequências:

- **Mudar uma senha no `.env` não muda a senha no banco.** Para trocar, reexecute o script (é idempotente e reaplica as senhas), veja abaixo, ou recrie o volume.
- **Adicionar o script a um volume antigo não cria os bancos.** Reexecute o script à mão ou recrie o volume.
- **Recriar do zero apaga todos os dados** (`docker compose down -v` ou `docker volume rm`). Faça backup antes se houver algo a guardar.

### Reexecutar o script em uma instância que já existe

O script é **idempotente**: não falha se tudo já existe, não duplica nada, não apaga dados, e a cada execução reaplica os atributos e as senhas dos usuários e fecha de novo o `CONNECT` de `PUBLIC`.

```bash
docker exec -i \
  -e STUDY_DB_PASSWORD -e MEMORY_DB_PASSWORD -e LANGFUSE_DB_PASSWORD \
  <contêiner-do-postgres> bash /docker-entrypoint-initdb.d/01-create-databases.sh
```

(as três variáveis precisam estar no seu shell; `POSTGRES_USER` e `POSTGRES_DB` já existem no contêiner).

## Como usar

Requisitos: a imagem **`pgvector/pgvector:pg16`** (RC-01). Com `postgres:16` o init **falha** de forma visível em `CREATE EXTENSION vector` e o contêiner sai com código 1.

```bash
docker run -d --name tutor-postgres \
  -e POSTGRES_PASSWORD=... \
  -e STUDY_DB_PASSWORD=... -e MEMORY_DB_PASSWORD=... -e LANGFUSE_DB_PASSWORD=... \
  -v tutor-pgdata:/var/lib/postgresql/data \
  -v "$PWD/infra/postgres-init:/docker-entrypoint-initdb.d:ro" \
  pgvector/pgvector:pg16
```

No Compose (#44), é o mesmo: o volume `/docker-entrypoint-initdb.d` e as quatro variáveis. Exemplo de valores em [`../.env.example`](../.env.example) (troque todos; nada de senha no repositório).

**Não ponha outros `.sh` nem `.sql` nesta pasta**: a imagem executa todos, em ordem alfabética. O teste de verificação mora em `infra/scripts/`, de propósito.

O arquivo `01-create-databases.sh` precisa ficar **executável** (`git update-index --chmod=+x`, já feito) e com fim de linha **LF** (`.gitattributes`). Com CRLF o `bash\r` quebra dentro do contêiner.

## O que o script faz, passo a passo

1. **Valida tudo antes de mudar qualquer coisa.** As três senhas têm de existir, não podem ser vazias nem só espaços e têm de ser **diferentes entre si**. Senão: mensagem com o nome da variável, código de saída 1, nada criado, e o contêiner não sobe com o init quebrado. A mensagem nunca mostra a senha.
2. **Para cada par (usuário, banco)**, via `psql` com `ON_ERROR_STOP`:
   - `CREATE ROLE ... LOGIN` só se não existir; depois `ALTER ROLE ... NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD ...` **sempre** (corrige desvios e rotaciona a senha), com `SET log_min_error_statement = panic` antes, para que, se o comando falhar, o servidor **não registre a instrução com a senha em claro** no log;
   - **remove toda pertinência de papel** dos três usuários (`REVOKE ... GRANTED BY`, inclusive de papéis predefinidos como `pg_read_all_data`): sem isso, `GRANT study_app TO memory_app` faria o `memory_app` herdar o `CONNECT` de dono e entrar no `study`;
   - `CREATE DATABASE ... OWNER` só se não existir; `ALTER DATABASE ... OWNER TO` sempre;
   - `REVOKE ALL ON DATABASE ... FROM PUBLIC` e `GRANT CONNECT, TEMPORARY, CREATE` só ao dono.
   - A senha vai ao `psql` por **variável de ambiente** (`\getenv`), nunca pela linha de comando (não aparece em `ps`), e o `%L` do `format` faz o escape: senha com aspas, `$` ou espaços funciona.
3. **`CREATE EXTENSION IF NOT EXISTS vector` só no banco `memory`**, conectado como superusuário (a extensão não é *trusted*; o `memory_app` não consegue criá-la, só a usa).
4. **Fecha o `CONNECT` de `PUBLIC` em `template1`, em `postgres` e no `POSTGRES_DB`** (sempre os três, sem repetir, e sem tocar nos três bancos da aplicação, caso o `POSTGRES_DB` seja um deles, como `POSTGRES_DB=study`): os usuários da aplicação não têm motivo para entrar neles. O nome passa por `format('%I')`, então um `POSTGRES_DB` com aspas não quebra o SQL.

## Modelo de permissões

- O superusuário (`POSTGRES_USER`, senha `POSTGRES_PASSWORD`) **não** é entregue a nenhum serviço.
- `study_app`, `memory_app` e `langfuse_app`: sem superusuário, sem criar banco, sem criar papel, sem replicação; donos do próprio banco (criam e alteram tabelas nele, o que as migrações e o Mem0/Langfuse precisam).
- Nenhum acesso entre bancos: tentar entrar no do outro dá `FATAL: permission denied for database "study"` / `User does not have CONNECT privilege`.
- **Limite conhecido:** a imagem oficial aceita `trust` (sem senha) no socket local e em `127.0.0.1`/`::1` **dentro do contêiner**; qualquer pessoa com acesso ao contêiner (`docker exec`) já é administradora. Pela rede (os outros contêineres), a senha é exigida (`scram-sha-256`). O isolamento entre bancos vale nos dois caminhos, porque é por privilégio de `CONNECT`.
- `study_app` e `langfuse_app` não têm a extensão `vector`; no `memory` ela é do esquema `public`.

## Verificação

`infra/scripts/verify-postgres-init.sh` sobe um Postgres novo (`pgvector/pgvector:pg16`), roda o init e confere **104 pontos**: bancos, donos, atributos, login com senha (inclusive com aspas e `$`), os 12 pares de acesso negado, `vector` só no `memory` (com índice `hnsw` funcionando), idempotência (3 execuções, rotação de senha, correção de desvio: privilégio a mais, `CONNECT` aberto, **dono trocado** e **pertinência de papel**, inclusive a concedida por outro papel com `GRANTED BY`), falha de entrada inválida (variável ausente, vazia, só espaços, **senhas repetidas**), cenários com `POSTGRES_USER=admin POSTGRES_DB=tutor` e com `POSTGRES_DB=study`, e a ausência de senha nos logs, inclusive **quando o `ALTER ROLE` falha** (prova por mutante). Precisa de Docker e termina com código diferente de zero no primeiro desvio. Descarta os contêineres (e os volumes anônimos) no fim, **inclusive quando uma verificação falha** no meio de um cenário.

```bash
bash infra/scripts/verify-postgres-init.sh          # PG_IMAGE=outra:imagem para trocar a imagem
```

No Windows com Docker no WSL: `wsl -d Ubuntu-22.04 -- bash /mnt/e/AIEngineerAWS/infra/scripts/verify-postgres-init.sh`.

## Decisões

[ADR-0020](../../docs/adr/0020-init-do-postgres-por-script-shell-idempotente.md); origem: D-21 (decidida em 2026-11-25), D-32 e AM-19.
