#!/usr/bin/env bash
# Verificação ponta a ponta do init, com Docker de verdade (RNF-20, F6-01 / #43).
# Sobe um Postgres NOVO (volume anônimo descartado no fim), confere bancos, usuários, isolamento,
# a extensão, a idempotência e a falha com variável ausente. Sai com código diferente de zero no
# primeiro desvio. Uso:   bash infra/scripts/verify-postgres-init.sh
# Variáveis opcionais: PG_IMAGE (padrão pgvector/pgvector:pg16).
set -Eeuo pipefail

IMAGE="${PG_IMAGE:-pgvector/pgvector:pg16}"
# INIT_SCRIPT_OVERRIDE: só para testar o próprio teste (mutação manual do init); o padrão é o script do repositório
INIT_SCRIPT="${INIT_SCRIPT_OVERRIDE:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../postgres-init" && pwd)/01-create-databases.sh}"
RUN_ID="$$"
NAME="tutor-pg-init-verify-${RUN_ID}"
# `NAME` é sombreado (local) dentro dos cenários: o cleanup, que roda no trap EXIT, usa o nome principal
MAIN_NAME="${NAME}"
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
EXTRA=()
cleanup() {
  docker rm -fv "${MAIN_NAME}" "${NAME_BAD}" "${EXTRA[@]}" >/dev/null 2>&1 || true
  [[ -z "${TMPDIR_MUT:-}" ]] || rm -rf "${TMPDIR_MUT}"
}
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
SUPERUSER_NAME=postgres
as_super() { docker exec "${NAME}" psql -U "${SUPERUSER_NAME}" -d "${2:-postgres}" -tAqc "$1"; }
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
log_has() { docker logs "$1" 2>&1 | grep -q -- "$2"; }
rerun_init_as() { # reexecuta com o ambiente do próprio contêiner (POSTGRES_USER e POSTGRES_DB já estão nele)
  docker exec -e STUDY_DB_PASSWORD="${STUDY_PW}" -e MEMORY_DB_PASSWORD="${MEMORY_PW}" -e LANGFUSE_DB_PASSWORD="${LANGFUSE_PW}" \
    "${NAME}" bash /docker-entrypoint-initdb.d/01-create-databases.sh
}
bad_log_has() { docker logs "${NAME_BAD}" 2>&1 | grep -q -- "$1"; }
wait_ready() {
  for _ in $(seq 1 60); do
    # o entrypoint sobe um servidor temporário só para os scripts; espera o definitivo (porta TCP)
    if docker exec "${NAME}" pg_isready -h 127.0.0.1 -U "${SUPERUSER_NAME}" >/dev/null 2>&1 \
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

declare -A PW=([study_app]="${STUDY_PW}" [memory_app]="${MEMORY_PW}" [langfuse_app]="${LANGFUSE_PW}")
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
echo "   drift: dono do banco trocado para o administrador"
as_super "ALTER DATABASE study OWNER TO postgres" >/dev/null
check "o desvio existe (dono agora é postgres)" test "$(as_super "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='study'")" = postgres
rerun_init "${NEW_PW}" >/dev/null
check "a reexecução devolve o dono study_app" test "$(as_super "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='study'")" = study_app
echo "   drift: pertinência de papel (GRANT study_app TO memory_app herda o CONNECT de dono)"
as_super "GRANT study_app TO memory_app; GRANT pg_read_all_data TO study_app" >/dev/null
check "o desvio existe (memory_app agora entra no study)" as_user memory_app "${MEMORY_PW}" study 'SELECT 1'
rerun_init "${NEW_PW}" >/dev/null
check_fails "a reexecução fecha o study de novo para o memory_app" as_user memory_app "${MEMORY_PW}" study 'SELECT 1'
check "nenhum dos três papéis é membro de outro papel (nem predefinido)" test "$(as_super "SELECT count(*) FROM pg_auth_members am JOIN pg_roles m ON m.oid=am.member WHERE m.rolname IN ('study_app','memory_app','langfuse_app')")" = 0
echo "   drift: pertinência concedida por OUTRO papel (GRANTED BY um papel auxiliar com ADMIN OPTION)"
# um `REVOKE role FROM membro` simples só desfaz grants feitos pelo superusuário; este foi feito por aux_grantor
as_super "CREATE ROLE aux_grantor NOLOGIN; GRANT study_app TO aux_grantor WITH ADMIN OPTION; GRANT study_app TO memory_app GRANTED BY aux_grantor" >/dev/null
check "o desvio existe (grant de outro papel: memory_app entra no study)" as_user memory_app "${MEMORY_PW}" study 'SELECT 1'
check "o grantor da pertinência é o aux_grantor, não o superusuário" test "$(as_super "SELECT pg_get_userbyid(am.grantor) FROM pg_auth_members am JOIN pg_roles m ON m.oid=am.member JOIN pg_roles g ON g.oid=am.roleid WHERE m.rolname='memory_app' AND g.rolname='study_app'")" = aux_grantor
rerun_init "${NEW_PW}" >/dev/null
check_fails "a reexecução fecha o study também para a pertinência de outro grantor" as_user memory_app "${MEMORY_PW}" study 'SELECT 1'
check "nenhuma pertinência dos três papéis restou (GRANTED BY)" test "$(as_super "SELECT count(*) FROM pg_auth_members am JOIN pg_roles m ON m.oid=am.member WHERE m.rolname IN ('study_app','memory_app','langfuse_app')")" = 0
check "o papel auxiliar, que não é dos três, foi preservado" test "$(as_super "SELECT count(*) FROM pg_roles WHERE rolname='aux_grantor'")" = 1
as_super "DROP ROLE aux_grantor" >/dev/null

echo "== 6. falha com variável ausente (contêiner novo, sem MEMORY_DB_PASSWORD)"
run_container "${NAME_BAD}" 1 "" 1
for _ in $(seq 1 40); do [[ "$(docker inspect -f '{{.State.Running}}' "${NAME_BAD}")" == "false" ]] && break; sleep 1; done
check "o contêiner terminou (não ficou de pé com init quebrado)" test "$(docker inspect -f '{{.State.Running}}' "${NAME_BAD}")" = false
check "saiu com código diferente de zero" test "$(docker inspect -f '{{.State.ExitCode}}' "${NAME_BAD}")" != 0
check "a mensagem nomeia a variável ausente" bad_log_has 'MEMORY_DB_PASSWORD está ausente ou vazia'
check_fails "nada foi criado (a validação vem antes de qualquer mudança)" bad_log_has 'preparando o banco'
check "nenhuma senha aparece nos logs dos dois contêineres" no_secret_in_logs

# Sobe um contêiner novo que DEVE falhar no init e confere código, mensagem e que nada foi criado.
expect_init_failure() { # expect_init_failure <sufixo> <mensagem esperada> <argumentos -e do docker run...>
  local n="${NAME}-$1" message="$2"; shift 2
  EXTRA+=("${n}")
  docker run -d --name "${n}" -e POSTGRES_PASSWORD="${SUPER_PW}" "$@" \
    -v "${INIT_SCRIPT}:/docker-entrypoint-initdb.d/01-create-databases.sh:ro" "${IMAGE}" >/dev/null
  for _ in $(seq 1 40); do [[ "$(docker inspect -f '{{.State.Running}}' "${n}")" == "false" ]] && break; sleep 1; done
  check "terminou com código diferente de zero" test "$(docker inspect -f '{{.State.Running}} {{.State.ExitCode}}' "${n}")" != "false 0"
  check "a mensagem é a esperada: ${message}" log_has "${n}" "${message}"
  check_fails "nada foi criado (nenhum banco preparado)" log_has "${n}" 'preparando o banco'
  docker rm -fv "${n}" >/dev/null
}

echo "== 7. outras entradas inválidas: cada uma aborta antes de criar qualquer coisa"
echo "   senhas repetidas entre usuários"
expect_init_failure repetidas "use uma senha diferente para cada usuário" \
  -e STUDY_DB_PASSWORD=igual -e MEMORY_DB_PASSWORD=igual -e LANGFUSE_DB_PASSWORD=outra
echo "   senha só com espaços"
expect_init_failure espacos "STUDY_DB_PASSWORD está ausente ou vazia" \
  -e STUDY_DB_PASSWORD="   " -e MEMORY_DB_PASSWORD=m -e LANGFUSE_DB_PASSWORD=l
echo "   senha vazia"
expect_init_failure vazia "LANGFUSE_DB_PASSWORD está ausente ou vazia" \
  -e STUDY_DB_PASSWORD=s -e MEMORY_DB_PASSWORD=m -e LANGFUSE_DB_PASSWORD=
echo "   as três ausentes"
expect_init_failure nenhuma "STUDY_DB_PASSWORD está ausente ou vazia"

# POSTGRES_USER e POSTGRES_DB fora do padrão: o banco de manutenção muda de nome e o `postgres`,
# que continua existindo, tem de ficar fechado do mesmo jeito.
scenario_maintenance() { # scenario_maintenance <sufixo> <POSTGRES_USER> <POSTGRES_DB>
  local NAME="${NAME}-$1" SUPERUSER_NAME="$2" maint="$3"
  EXTRA+=("${NAME}")
  docker run -d --name "${NAME}" -e POSTGRES_USER="$2" -e POSTGRES_DB="$3" -e POSTGRES_PASSWORD="${SUPER_PW}" \
    -e STUDY_DB_PASSWORD="${STUDY_PW}" -e MEMORY_DB_PASSWORD="${MEMORY_PW}" -e LANGFUSE_DB_PASSWORD="${LANGFUSE_PW}" \
    -v "${INIT_SCRIPT}:/docker-entrypoint-initdb.d/01-create-databases.sh:ro" "${IMAGE}" >/dev/null
  wait_ready
  local closed='SELECT count(*) FROM pg_database d WHERE d.datname = %s AND (d.datacl IS NULL OR EXISTS (SELECT FROM aclexplode(d.datacl) a WHERE a.grantee = 0))'
  for db in postgres template1 "${maint}"; do
    [[ "${db}" =~ ^(study|memory|langfuse)$ ]] && continue
    check "PUBLIC sem CONNECT em ${db}" test "$(as_super "$(printf "${closed}" "'${db}'")")" = 0
    for user in study_app memory_app langfuse_app; do
      check_fails "${user} NÃO entra em ${db}" as_user "${user}" "${PW[$user]}" "${db}" 'SELECT 1'
    done
  done
  check "study_app entra em study e é o dono" test "$(as_user study_app "${STUDY_PW}" study 'SELECT current_user')" = study_app
  check "o dono do banco study é study_app (mesmo quando o entrypoint o criou antes)" test "$(as_super "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='study'")" = study_app
  check_fails "memory_app NÃO entra em study" as_user memory_app "${MEMORY_PW}" study 'SELECT 1'
  check "vector só no memory" test "$(as_super "SELECT string_agg(extname,',') FROM pg_extension WHERE extname='vector'" memory)" = vector
  check "reexecutar o init termina com sucesso neste cenário" rerun_init_as
  check "e continua fechando o postgres depois da reexecução" test "$(as_super "$(printf "${closed}" "'postgres'")")" = 0
}

echo "== 8. POSTGRES_USER e POSTGRES_DB fora do padrão"
echo "   POSTGRES_USER=admin POSTGRES_DB=tutor"
scenario_maintenance tutor admin tutor
echo "   POSTGRES_DB=study (o entrypoint cria o banco antes do init)"
scenario_maintenance study postgres study

# O ALTER ROLE leva a senha na própria instrução. Se ele falhar, o servidor registraria a
# instrução inteira no log; o `SET log_min_error_statement = panic` do script evita isso.
# Prova por mutantes: troca %L por %s (a senha vira SQL quebrado e o ALTER ROLE falha).
TMPDIR_MUT="$(mktemp -d)"
make_mutant() { # make_mutant <arquivo> <mantém o SET? 1|0>
  sed 's/PASSWORD %L/PASSWORD %s/' "${INIT_SCRIPT}" > "${TMPDIR_MUT}/$1"
  [[ "$2" == 1 ]] || sed -i '/^SET log_min_error_statement = panic;$/d' "${TMPDIR_MUT}/$1"
  chmod +x "${TMPDIR_MUT}/$1"
}
run_mutant() { # run_mutant <sufixo> <arquivo>
  local n="${NAME}-$1"; EXTRA+=("${n}")
  docker run -d --name "${n}" -e POSTGRES_PASSWORD="${SUPER_PW}" -e STUDY_DB_PASSWORD="${STUDY_PW}" \
    -e MEMORY_DB_PASSWORD="${MEMORY_PW}" -e LANGFUSE_DB_PASSWORD="${LANGFUSE_PW}" \
    -v "${TMPDIR_MUT}/$2:/docker-entrypoint-initdb.d/01-create-databases.sh:ro" "${IMAGE}" >/dev/null
  for _ in $(seq 1 40); do [[ "$(docker inspect -f '{{.State.Running}}' "${n}")" == "false" ]] && break; sleep 1; done
}
leaks() { docker logs "$1" 2>&1 | grep -qF -- "${STUDY_PW}"; }

echo "== 9. a senha não vai para o log nem quando o ALTER ROLE falha (prova por mutante)"
make_mutant sem_set.sh 0
make_mutant com_set.sh 1
run_mutant sem-set sem_set.sh
run_mutant com-set com_set.sh
check "controle: o mutante SEM o SET falha no ALTER ROLE" test "$(docker inspect -f '{{.State.ExitCode}}' "${NAME}-sem-set")" != 0
check "controle: sem o SET a senha APARECE no log (o teste enxerga o vazamento)" leaks "${NAME}-sem-set"
check "o mutante COM o SET também falha no ALTER ROLE" test "$(docker inspect -f '{{.State.ExitCode}}' "${NAME}-com-set")" != 0
check_fails "com o SET a senha NÃO aparece no log" leaks "${NAME}-com-set"

echo
echo "TUDO CERTO: ${pass} verificações passaram."
