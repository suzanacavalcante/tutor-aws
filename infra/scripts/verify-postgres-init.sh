#!/usr/bin/env bash
# Verificação ponta a ponta do init, com Docker de verdade (RNF-20, F6-01 / #43).
# Sobe um Postgres NOVO (volume anônimo descartado no fim), confere bancos, usuários, isolamento,
# a extensão, a idempotência e a falha com variável ausente. Sai com código diferente de zero no
# primeiro desvio. Uso:   bash infra/scripts/verify-postgres-init.sh
# Variáveis opcionais: PG_IMAGE (padrão pgvector/pgvector:pg16).
set -Eeuo pipefail

IMAGE="${PG_IMAGE:-pgvector/pgvector:pg16}"
INIT_SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../postgres-init" && pwd)/01-create-databases.sh"
RUN_ID="$$"
NAME="tutor-pg-init-verify-${RUN_ID}"
NAME_BAD="tutor-pg-init-verify-bad-${RUN_ID}"
# senhas descartáveis, só para este teste; contêm aspas e $ de propósito para provar o escape
SUPER_PW='super-$ecret-1'
STUDY_PW="study pw ' \" \$x 1"
NEW_PW='nova-senha-9'
MEMORY_PW='memory-pw-2'
LANGFUSE_PW='langfuse-pw-3'

pass=0
check() { # check "descrição" comando...
  local description="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "OK    ${description}"; pass=$((pass + 1)); else echo "FALHA ${description}"; exit 1; fi
}
check_fails() { # check_fails "descrição" comando...
  local description="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "FALHA ${description} (deveria falhar)"; exit 1; else echo "OK    ${description}"; pass=$((pass + 1)); fi
}
cleanup() { docker rm -f "${NAME}" "${NAME_BAD}" >/dev/null 2>&1 || true; }
trap cleanup EXIT

# psql como um usuário da aplicação, pelo IP de rede do contêiner (é assim que os serviços entram).
# Atenção: o pg_hba.conf da imagem aceita `trust` em localhost e no socket; só a rede exige senha.
# Por isso NÃO se usa 127.0.0.1 aqui: um teste de senha por loopback passaria sem provar nada.
db_host() {
  local ip
  ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "${NAME}")"
  # sem IP o psql cairia no socket local (trust) e todo teste de senha passaria à toa
  [[ -n "${ip}" ]] || { echo "sem IP de rede no contêiner ${NAME}" >&2; return 1; }
  printf '%s' "${ip}"
}
as_user() { # as_user usuário senha banco sql
  local host; host="$(db_host)" || return 1
  docker exec -e PGPASSWORD="$2" "${NAME}" psql -h "${host}" -U "$1" -d "$3" -tAqc "$4"
}
as_super() { docker exec "${NAME}" psql -U postgres -d "${2:-postgres}" -tAqc "$1"; }
login_ok() { # login_ok usuário senha banco
  as_user "$1" "$2" "$3" 'SELECT 1'
}
rerun_init() { # rerun_init senha_study
  docker exec -e POSTGRES_USER=postgres -e STUDY_DB_PASSWORD="$1" -e MEMORY_DB_PASSWORD="${MEMORY_PW}" \
    -e LANGFUSE_DB_PASSWORD="${LANGFUSE_PW}" "${NAME}" bash /docker-entrypoint-initdb.d/01-create-databases.sh
}
denied_message() { # a mensagem do CONNECT negado
  local host; host="$(db_host)" || return 1
  local message
  message="$(docker exec -e PGPASSWORD="${MEMORY_PW}" "${NAME}" psql -h "${host}" -U memory_app -d study -c 'SELECT 1' 2>&1 || true)"
  echo "   mensagem do servidor: ${message}" >&2
  grep -q 'permission denied for database "study"' <<<"${message}"
}
no_secret_in_logs() {
  local logs; logs="$(docker logs "${NAME_BAD}" 2>&1; docker logs "${NAME}" 2>&1)"
  for secret in "${SUPER_PW}" "${STUDY_PW}" "${MEMORY_PW}" "${LANGFUSE_PW}" "${NEW_PW}"; do
    if grep -qF -- "${secret}" <<<"${logs}"; then return 1; fi
  done
}
bad_log_has() { docker logs "${NAME_BAD}" 2>&1 | grep -q -- "$1"; }
wait_ready() {
  for _ in $(seq 1 60); do
    # o entrypoint sobe um servidor temporário só para os scripts; espera o definitivo (porta TCP)
    if docker exec "${NAME}" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1 \
       && docker logs "${NAME}" 2>&1 | grep -q 'PostgreSQL init process complete'; then return 0; fi
    sleep 1
  done
  echo "tempo esgotado esperando o Postgres"; docker logs "${NAME}" | tail -30; return 1
}
run_container() {
  docker run -d --name "$1" \
    -e POSTGRES_PASSWORD="${SUPER_PW}" \
    ${2:+-e STUDY_DB_PASSWORD="${STUDY_PW}"} ${3:+-e MEMORY_DB_PASSWORD="${MEMORY_PW}"} ${4:+-e LANGFUSE_DB_PASSWORD="${LANGFUSE_PW}"} \
    -v "${INIT_SCRIPT}:/docker-entrypoint-initdb.d/01-create-databases.sh:ro" "${IMAGE}" >/dev/null
}

echo "== 1. volume novo: o init roda e cria tudo (${IMAGE})"
run_container "${NAME}" 1 1 1
wait_ready
check "banco study existe, dono study_app" test "$(as_super "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='study'")" = study_app
check "banco memory existe, dono memory_app" test "$(as_super "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='memory'")" = memory_app
check "banco langfuse existe, dono langfuse_app" test "$(as_super "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='langfuse'")" = langfuse_app
check "os três usuários não são superusuário nem criam bancos ou papéis" test "$(as_super "SELECT count(*) FROM pg_roles WHERE rolname IN ('study_app','memory_app','langfuse_app') AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)")" = 0

echo "== 2. cada usuário entra no seu banco, com a senha (inclusive a com aspas e \$)"
check "study_app entra em study" test "$(as_user study_app "${STUDY_PW}" study 'SELECT current_user')" = study_app
check "memory_app entra em memory" test "$(as_user memory_app "${MEMORY_PW}" memory 'SELECT current_user')" = memory_app
check "langfuse_app entra em langfuse" test "$(as_user langfuse_app "${LANGFUSE_PW}" langfuse 'SELECT current_user')" = langfuse_app
check_fails "senha errada é recusada pela rede" as_user study_app 'errada' study 'SELECT 1'
check_fails "senha vazia é recusada pela rede" as_user study_app '' study 'SELECT 1'
check "o dono cria tabelas no próprio banco" as_user study_app "${STUDY_PW}" study 'CREATE TABLE _t(i int); INSERT INTO _t VALUES (1); DROP TABLE _t'

echo "== 3. isolamento: nenhum usuário entra no banco do outro (todos os 6 pares)"
declare -A PW=([study_app]="${STUDY_PW}" [memory_app]="${MEMORY_PW}" [langfuse_app]="${LANGFUSE_PW}")
declare -A OWN=([study_app]=study [memory_app]=memory [langfuse_app]=langfuse)
for user in study_app memory_app langfuse_app; do
  for db in study memory langfuse postgres template1; do
    [[ "${db}" == "${OWN[$user]}" ]] && continue
    check_fails "${user} NÃO entra em ${db}" as_user "${user}" "${PW[$user]}" "${db}" 'SELECT 1'
  done
done
check "o motivo é a permissão (mensagem de CONNECT negado)" denied_message
check "PUBLIC não tem CONNECT em nenhum dos três bancos" test "$(as_super "SELECT count(*) FROM pg_database d, aclexplode(d.datacl) a WHERE d.datname IN ('study','memory','langfuse') AND a.grantee = 0")" = 0

echo "== 4. extensão vector só em memory"
check "vector instalada em memory" test "$(as_super "SELECT extname FROM pg_extension WHERE extname='vector'" memory)" = vector
check "vector NÃO está em study" test "$(as_super "SELECT count(*) FROM pg_extension WHERE extname='vector'" study)" = 0
check "vector NÃO está em langfuse" test "$(as_super "SELECT count(*) FROM pg_extension WHERE extname='vector'" langfuse)" = 0
check "vector NÃO está em template1 (não vaza para bancos futuros)" test "$(as_super "SELECT count(*) FROM pg_extension WHERE extname='vector'" template1)" = 0
check "memory_app usa o tipo vector e o índice hnsw (o Mem0 faz isso)" as_user memory_app "${MEMORY_PW}" memory \
  "CREATE TABLE _v(id int, e vector(3)); INSERT INTO _v VALUES (1,'[1,2,3]'); CREATE INDEX ON _v USING hnsw (e vector_cosine_ops); SELECT id FROM _v ORDER BY e <=> '[1,2,4]' LIMIT 1; DROP TABLE _v"
check_fails "study_app não tem o tipo vector" as_user study_app "${STUDY_PW}" study "SELECT '[1,2,3]'::vector"
check_fails "memory_app não lê o que é do study (nem com o nome do schema)" as_user memory_app "${MEMORY_PW}" study 'SELECT 1'

echo "== 5. idempotência: reexecutar o script não muda nada e não falha"
before="$(as_super "SELECT string_agg(datname||':'||pg_get_userbyid(datdba), ',' ORDER BY datname) FROM pg_database WHERE datname IN ('study','memory','langfuse')")"
as_user study_app "${STUDY_PW}" study "CREATE TABLE sobrevive(i int); INSERT INTO sobrevive VALUES (42)" >/dev/null
check "segunda execução termina com sucesso" rerun_init "${STUDY_PW}"
check "terceira execução termina com sucesso" rerun_init "${STUDY_PW}"
after="$(as_super "SELECT string_agg(datname||':'||pg_get_userbyid(datdba), ',' ORDER BY datname) FROM pg_database WHERE datname IN ('study','memory','langfuse')")"
check "bancos e donos idênticos depois" test "${before}" = "${after}"
check "os dados existentes sobrevivem" test "$(as_user study_app "${STUDY_PW}" study 'SELECT i FROM sobrevive')" = 42
check "continua uma só extensão vector" test "$(as_super "SELECT count(*) FROM pg_extension WHERE extname='vector'" memory)" = 1
check "continuam 3 bancos da aplicação (sem duplicatas)" test "$(as_super "SELECT count(*) FROM pg_database WHERE datname IN ('study','memory','langfuse')")" = 3
echo "   rotação de senha: reexecutar com outra senha troca a senha do usuário"
rerun_init "${NEW_PW}" >/dev/null
check_fails "senha antiga do study_app recusada" login_ok study_app "${STUDY_PW}" study
check "senha nova do study_app aceita" login_ok study_app "${NEW_PW}" study
echo "   drift: se alguém der poder demais ao usuário, o script corrige"
as_super "ALTER ROLE memory_app CREATEDB; GRANT CONNECT ON DATABASE study TO PUBLIC" >/dev/null
rerun_init "${NEW_PW}" >/dev/null
check "CREATEDB do memory_app foi retirado" test "$(as_super "SELECT rolcreatedb FROM pg_roles WHERE rolname='memory_app'")" = f
check_fails "CONNECT para PUBLIC em study foi fechado de novo" as_user memory_app "${MEMORY_PW}" study 'SELECT 1'

echo "== 6. falha com variável ausente (contêiner novo, sem MEMORY_DB_PASSWORD)"
run_container "${NAME_BAD}" 1 "" 1
for _ in $(seq 1 40); do [[ "$(docker inspect -f '{{.State.Running}}' "${NAME_BAD}")" == "false" ]] && break; sleep 1; done
check "o contêiner terminou (não ficou de pé com init quebrado)" test "$(docker inspect -f '{{.State.Running}}' "${NAME_BAD}")" = false
check "saiu com código diferente de zero" test "$(docker inspect -f '{{.State.ExitCode}}' "${NAME_BAD}")" != 0
check "a mensagem nomeia a variável ausente" bad_log_has 'MEMORY_DB_PASSWORD está ausente ou vazia'
check_fails "nada foi criado (a validação vem antes de qualquer mudança)" bad_log_has 'preparando o banco'
check "nenhuma senha aparece nos logs dos dois contêineres" no_secret_in_logs

echo
echo "TUDO CERTO: ${pass} verificações passaram."
