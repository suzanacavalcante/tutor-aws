#!/usr/bin/env bash
# Cria os três bancos do Tutor AWS, cada um com o seu usuário (D-21, AM-19):
#
#   banco      usuário        extensão   senha (variável de ambiente)
#   study      study_app      -          STUDY_DB_PASSWORD
#   memory     memory_app     vector     MEMORY_DB_PASSWORD
#   langfuse   langfuse_app   -          LANGFUSE_DB_PASSWORD
#
# Roda sozinho na PRIMEIRA criação do volume de dados: a imagem oficial do Postgres só executa
# /docker-entrypoint-initdb.d quando o diretório de dados está vazio. Depois disso, para reaplicar:
# `docker exec -i <contêiner> bash /docker-entrypoint-initdb.d/01-create-databases.sh` (é idempotente).
# Ver infra/postgres-init/README.md.
set -Eeuo pipefail

ROLES=(study_app memory_app langfuse_app)
DATABASES=(study memory langfuse)
PASSWORD_VARS=(STUDY_DB_PASSWORD MEMORY_DB_PASSWORD LANGFUSE_DB_PASSWORD)

fail() {
  echo "postgres-init: $*" >&2
  exit 1
}

# 1) Valida TUDO antes de mudar qualquer coisa: variável ausente falha cedo e sem efeito parcial.
for var in "${PASSWORD_VARS[@]}"; do
  value="${!var-}"
  [[ -n "${value//[[:space:]]/}" ]] || fail "a variável de ambiente ${var} está ausente ou vazia (nada foi criado)."
done
# senha repetida entre usuários anularia a separação (D-21)
[[ "${STUDY_DB_PASSWORD}" != "${MEMORY_DB_PASSWORD}" && "${STUDY_DB_PASSWORD}" != "${LANGFUSE_DB_PASSWORD}" && "${MEMORY_DB_PASSWORD}" != "${LANGFUSE_DB_PASSWORD}" ]] \
  || fail "use uma senha diferente para cada usuário (nada foi criado)."

# O entrypoint da imagem já define POSTGRES_USER (superusuário) e POSTGRES_DB (banco de manutenção).
SUPERUSER="${POSTGRES_USER:-postgres}"
MAINTENANCE_DB="${POSTGRES_DB:-${SUPERUSER}}"

psql_admin() {
  psql --no-psqlrc -v ON_ERROR_STOP=1 --username "${SUPERUSER}" "$@"
}

for i in "${!ROLES[@]}"; do
  role="${ROLES[$i]}"
  database="${DATABASES[$i]}"
  password_var="${PASSWORD_VARS[$i]}"

  echo "postgres-init: preparando o banco '${database}' e o usuário '${role}'"

  # A senha chega ao psql pelo ambiente (\getenv), não pela linha de comando nem por interpolação
  # de shell: não aparece em `ps` e o :'pw' do psql faz o escape correto de aspas.
  # Os comandos são montados com format(%I/%L) e executados por \gexec: CREATE DATABASE não roda em
  # bloco DO nem em transação, e o `WHERE NOT EXISTS` torna cada passo idempotente.
  psql_admin --dbname "${MAINTENANCE_DB}" \
    -v role="${role}" -v db="${database}" -v pwvar="${password_var}" <<'SQL'
\getenv pw :pwvar

-- usuário: só entra e só no que receber; nenhum privilégio global
SELECT format('CREATE ROLE %I LOGIN', :'role')
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'role') \gexec
-- sempre reaplica atributos e senha: rodar de novo corrige desvios e rotaciona a senha
SELECT format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L',
              :'role', :'pw') \gexec

-- banco: o dono é o usuário do próprio banco
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'role')
 WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db') \gexec
SELECT format('ALTER DATABASE %I OWNER TO %I', :'db', :'role') \gexec

-- fecha a porta: por padrão todo papel pode se conectar (CONNECT para PUBLIC); só o dono entra
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', :'db') \gexec
SELECT format('GRANT CONNECT, TEMPORARY, CREATE ON DATABASE %I TO %I', :'db', :'role') \gexec
SQL
done

# 2) vector só no banco `memory` (Mem0/pgvector, D-21). Criada pelo superusuário: a extensão não é
#    "trusted", então o dono do banco não conseguiria criá-la. O memory_app só a usa.
echo "postgres-init: habilitando a extensão vector no banco 'memory'"
psql_admin --dbname memory -c 'CREATE EXTENSION IF NOT EXISTS vector;'

# 3) Dureza extra: os bancos de manutenção (`template1` e o POSTGRES_DB, por padrão `postgres`) aceitam
#    CONNECT de qualquer papel; os usuários da aplicação não precisam deles. Só o superusuário entra.
#    Não mexe em nenhum que seja um dos três bancos.
for maintenance in template1 "${MAINTENANCE_DB}"; do
  case " ${DATABASES[*]} " in
    *" ${maintenance} "*) ;;
    *)
      psql_admin --dbname "${MAINTENANCE_DB}" \
        -c "REVOKE ALL ON DATABASE \"${maintenance}\" FROM PUBLIC;"
      ;;
  esac
done

echo "postgres-init: concluído (study/study_app, memory/memory_app + vector, langfuse/langfuse_app)"
