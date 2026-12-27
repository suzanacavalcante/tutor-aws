#!/usr/bin/env bash
# Verificação do docker-compose.yml (RNF-20, F6-02 / #44). Duas partes:
#   1. estática (sempre): asserções sobre a configuração e prova por mutação de que elas reprovam o erro
#      (infra/scripts/verify_compose.py). Usa `docker compose config` se houver Docker; senão, PyYAML.
#   2. execução (só com `--run` e Docker): sobe a stack com um .env descartável e confere o comportamento
#      (healthy, portas, negativas, rede, hardening, falhas, subida fora de ordem). Derruba tudo no fim.
# Uso:  bash infra/scripts/verify-compose.sh [--run]
# O --run usa um projeto próprio (tutor-verify-<pid>) e portas ALTAS do host (padrão 13000/18000/13001),
# para não colidir com uma stack em uso. Variáveis: VERIFY_FRONTEND_PORT, VERIFY_AGENT_PORT,
# VERIFY_LANGFUSE_PORT. Imagens: por padrão o --run CONSTRÓI com nome próprio (<projeto>-<serviço>:latest, via
# TUTOR_IMAGE_PREFIX) e as remove no fim; assim NUNCA re-etiqueta as imagens tutor-aws-* da sua stack real.
# VERIFY_NO_BUILD=1 não constrói e reaproveita as tutor-aws-*:latest (só lê; poupa disco e tempo).
set -Eeuo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
PY="${PYTHON:-python3}"; command -v "${PY}" >/dev/null || PY=python

echo "== parte estática =="
"${PY}" "${HERE}/verify_compose.py" --mutate

[[ "${1:-}" == "--run" ]] || { echo "(parte de execução não pedida: use --run com Docker)"; exit 0; }
command -v docker >/dev/null || { echo "FALHA: --run exige Docker" >&2; exit 1; }

echo "== parte de execução =="
PROJECT="tutor-verify-$$"
ENVFILE="$(mktemp)"
rand() { head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n'; }
for v in POSTGRES_PASSWORD STUDY_DB_PASSWORD MEMORY_DB_PASSWORD LANGFUSE_DB_PASSWORD REDIS_PASSWORD \
         LANGFUSE_NEXTAUTH_SECRET LANGFUSE_SALT LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY LANGFUSE_ADMIN_PASSWORD; do
  echo "${v}=$(rand)" >> "${ENVFILE}"
done
echo "LANGFUSE_ADMIN_EMAIL=admin@exemplo.local" >> "${ENVFILE}"
# sem VERIFY_NO_BUILD o --run constrói com imagens do próprio projeto; com ele, usa o prefixo padrão (só leitura)
[[ "${VERIFY_NO_BUILD:-}" == 1 ]] || echo "TUTOR_IMAGE_PREFIX=${PROJECT}" >> "${ENVFILE}"
FRONT_PORT="${VERIFY_FRONTEND_PORT:-13000}"; AGENT_PORT="${VERIFY_AGENT_PORT:-18000}"; LF_PORT="${VERIFY_LANGFUSE_PORT:-13001}"
{ echo "FRONTEND_HOST_PORT=${FRONT_PORT}"; echo "AGENT_API_HOST_PORT=${AGENT_PORT}"; echo "LANGFUSE_HOST_PORT=${LF_PORT}"; } >> "${ENVFILE}"
dc() { docker compose -p "${PROJECT}" --env-file "${ENVFILE}" -f "${ROOT}/docker-compose.yml" "$@"; }
cleanup() {
  dc down -v --remove-orphans >/dev/null 2>&1 || true
  # remove só as imagens deste projeto (nome com o prefixo tutor-verify-<pid>); nunca as tutor-aws-*
  [[ "${VERIFY_NO_BUILD:-}" == 1 ]] || for s in study-api mcp-server agent-api frontend; do docker image rm -f "${PROJECT}-${s}:latest" >/dev/null 2>&1 || true; done
  rm -f "${ENVFILE}"
}
trap cleanup EXIT

pass=0
ok()   { echo "OK    $1"; pass=$((pass + 1)); }
fail() { echo "FALHA $1"; exit 1; }
check()       { local d="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$d"; else fail "$d"; fi; }
check_fails() { local d="$1"; shift; if "$@" >/dev/null 2>&1; then fail "$d (deveria falhar)"; else ok "$d"; fi; }
cid()    { dc ps -q "$1"; }
health() { docker inspect -f '{{.State.Health.Status}}' "$(cid "$1")"; }
wait_health() { # wait_health serviço estado [segundos]
  local end=$((SECONDS + ${3:-120}))
  while (( SECONDS < end )); do [[ "$(health "$1" 2>/dev/null)" == "$2" ]] && return 0; sleep 3; done
  return 1
}
py_get() { dc exec -T "$1" python -c "import urllib.request,sys; urllib.request.urlopen(sys.argv[1], timeout=5)" "$2"; }

# variável obrigatória ausente: o Compose recusa a subida (sem subir nada)
check_fails "sem REDIS_PASSWORD o compose recusa" docker compose -p "${PROJECT}x" --env-file <(grep -v '^REDIS_PASSWORD=' "${ENVFILE}") -f "${ROOT}/docker-compose.yml" config -q

BUILD_FLAG=--build; [[ "${VERIFY_NO_BUILD:-}" == 1 ]] && BUILD_FLAG=--no-build
dc up -d "${BUILD_FLAG}" --wait --wait-timeout 600 >/dev/null
for s in postgres redis langfuse study-api mcp-server agent-api frontend; do check "${s} healthy" test "$(health "$s")" = healthy; done

# portas: as 3 permitidas (nos valores do .env descartável) respondem em 127.0.0.1; as outras não conectam (sem curl no host, usa o /dev/tcp do bash)
tcp_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
for p in "${FRONT_PORT}" "${AGENT_PORT}" "${LF_PORT}"; do check "porta ${p} aberta em 127.0.0.1" tcp_open "$p"; done
for p in 8001 8002 5432 6379; do check_fails "porta ${p} NÃO publicada" tcp_open "$p"; done
check "publicadas só em 127.0.0.1" bash -c "! docker ps --filter label=com.docker.compose.project=${PROJECT} --format '{{.Ports}}' | grep -E '(^|, )0\.0\.0\.0:|\[::\]:'"
check "agent-api: /health status ok" bash -c "curl -fsS http://127.0.0.1:${AGENT_PORT}/health | grep -q '\"status\":\"ok\"'"

# rede: a data não tem saída para a internet; a agent-api (edge) tem
check_fails "study-api sem saída para a internet" py_get study-api https://example.com
check_fails "mcp-server sem saída para a internet" py_get mcp-server https://example.com
check "agent-api com saída (edge)" py_get agent-api https://example.com
# o Langfuse não enxerga a study-api nem o mcp-server (rede langfuse-db separada)
check_fails "Langfuse não alcança a study-api" dc exec -T langfuse wget -q -T 3 -O /dev/null http://study-api:8001/health
check_fails "Langfuse não alcança o mcp-server" dc exec -T langfuse wget -q -T 3 -O /dev/null http://mcp-server:8002/health
check_fails "frontend não alcança a study-api" dc exec -T frontend node -e "fetch('http://study-api:8001/health').then(()=>process.exit(0)).catch(()=>process.exit(1))"
# o IP do contêiner a partir do host: informativo (no Linux nativo o host costuma alcançar a ponte)
ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$(cid study-api)" | awk '{print $1}')"
(curl -fsS -m 3 "http://${ip}:8001/health" >/dev/null 2>&1 && echo "INFO  MEDIDA: o host alcança ${ip}:8001") || echo "INFO  MEDIDA: o host não alcança ${ip}:8001"

# endurecimento
for s in postgres redis langfuse; do
  check "${s}: no-new-privileges" bash -c "docker inspect -f '{{.HostConfig.SecurityOpt}}' $(cid "$s") | grep -q no-new-privileges"
done
for s in study-api mcp-server agent-api frontend; do
  check "${s}: cap_drop ALL" test "$(docker inspect -f '{{.HostConfig.CapDrop}}' "$(cid "$s")")" = "[ALL]"
  check "${s}: no-new-privileges" bash -c "docker inspect -f '{{.HostConfig.SecurityOpt}}' $(cid "$s") | grep -q no-new-privileges"
done
# credencial: o Postgres vê só conexões como study_app e langfuse_app (a memory_app só após a 1ª conversa)
check "só o Postgres tem POSTGRES_PASSWORD" bash -c "for s in redis langfuse study-api mcp-server agent-api frontend; do ! docker inspect -f '{{.Config.Env}}' \$(docker compose -p ${PROJECT} ps -q \$s) | grep -q POSTGRES_PASSWORD || exit 1; done"

# falhas
dc stop langfuse >/dev/null
sleep 5
check "Langfuse fora do ar: agent-api segue healthy (RNF-08)" test "$(health agent-api)" = healthy
dc start langfuse >/dev/null; wait_health langfuse healthy 180 && ok "Langfuse volta healthy" || fail "Langfuse não voltou"
dc stop postgres >/dev/null
wait_health study-api unhealthy 120 && ok "Postgres fora do ar: study-api fica unhealthy" || fail "study-api não ficou unhealthy"
dc start postgres >/dev/null; wait_health study-api healthy 180 && ok "Postgres volta: study-api healthy" || fail "study-api não voltou"

# subida fora de ordem (QA-04): agent-api sobe antes do mcp-server e não fica `ok`; depois fica
dc stop frontend agent-api mcp-server >/dev/null
dc up -d --no-deps agent-api >/dev/null
sleep 20
check_fails "agent-api sem mcp-server não reporta status ok" bash -c "curl -fsS http://127.0.0.1:${AGENT_PORT}/health | grep -q '\"status\":\"ok\"'"
dc up -d --no-deps mcp-server >/dev/null
wait_health agent-api healthy 180 && ok "mcp-server sobe depois: agent-api volta a ok" || fail "agent-api não se recuperou"

# reinício com o volume antigo: os dados e o init sobrevivem
dc restart postgres >/dev/null; wait_health postgres healthy 120 && ok "Postgres reinicia com o volume antigo" || fail "Postgres não reiniciou"
echo "== ${pass} verificações de execução passaram =="
