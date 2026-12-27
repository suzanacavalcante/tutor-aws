#!/usr/bin/env python3
"""Verificador das propriedades de segurança e de ordem do docker-compose.yml (RNF-20, #44).

Todas as propriedades abaixo são fatos do YAML e se provam sem subir nada. Dois modos:
  - com Docker: lê `docker compose --profile ollama config --format json` (o Compose já interpola e
    normaliza, e recusa variável obrigatória ausente);
  - sem Docker: lê o YAML com PyYAML e interpola `${VAR}`, `${VAR:-x}` e `${VAR:?m}` por conta própria
    (modo "cru": prova a configuração, não o que o Compose faria com ela).
`--mutate` aplica mutações ao modelo e exige que o verificador as reprove (prova que ele pega o erro).

Uso: python infra/scripts/verify_compose.py [--mutate] [--raw]
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
ENV_EXAMPLE = ROOT / ".env.example"

# valores de teste distintos entre si: é o que permite provar "só o Postgres vê a senha do administrador"
SECRET_VARS = {
    "POSTGRES_PASSWORD": "S-ADMIN-0001",
    "STUDY_DB_PASSWORD": "S-STUDY-0002",
    "MEMORY_DB_PASSWORD": "S-MEMORY-0003",
    "LANGFUSE_DB_PASSWORD": "S-LFDB-0004",
    "REDIS_PASSWORD": "S-REDIS-0005",
    "LANGFUSE_NEXTAUTH_SECRET": "S-NEXTAUTH-0006",
    "LANGFUSE_SALT": "S-SALT-0007",
    "LANGFUSE_PUBLIC_KEY": "S-PUB-0008",
    "LANGFUSE_SECRET_KEY": "S-SEC-0009",
    "LANGFUSE_ADMIN_PASSWORD": "S-LFADMIN-0010",
}
TEST_ENV = {**SECRET_VARS, "LANGFUSE_ADMIN_EMAIL": "admin@exemplo.local"}

SERVICES = {"postgres", "redis", "langfuse", "study-api", "mcp-server", "agent-api", "frontend", "ollama"}
APP = ("study-api", "mcp-server", "agent-api", "frontend")
# no-new-privileges também em Postgres, Redis e Langfuse (testado com --run: sobem, migram e respondem; ADR-0021)
NNP = APP + ("postgres", "redis", "langfuse")
EXPECTED_PORTS = {"frontend": ("127.0.0.1", "3000", 3000), "agent-api": ("127.0.0.1", "8000", 8000),
                  "langfuse": ("127.0.0.1", "3001", 3000)}
EXPECTED_NETWORKS = {
    "postgres": {"data", "langfuse-db"}, "redis": {"data"}, "study-api": {"data"}, "mcp-server": {"data"},
    "agent-api": {"data", "edge"}, "langfuse": {"langfuse-db", "edge"}, "frontend": {"edge"}, "ollama": {"edge"},
}
EXPECTED_DEPENDS = {
    "study-api": {"postgres"}, "mcp-server": {"study-api"}, "langfuse": {"postgres"},
    "agent-api": {"postgres", "redis", "mcp-server"}, "frontend": {"agent-api"},
}
# quais senhas cada serviço pode ver (D-21): nenhuma além da sua
ALLOWED_SECRETS = {
    "postgres": {"POSTGRES_PASSWORD", "STUDY_DB_PASSWORD", "MEMORY_DB_PASSWORD", "LANGFUSE_DB_PASSWORD"},
    "redis": {"REDIS_PASSWORD"},
    "study-api": {"STUDY_DB_PASSWORD"},
    "mcp-server": set(),
    "agent-api": {"MEMORY_DB_PASSWORD", "REDIS_PASSWORD", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"},
    "langfuse": {"LANGFUSE_DB_PASSWORD", "LANGFUSE_NEXTAUTH_SECRET", "LANGFUSE_SALT", "LANGFUSE_PUBLIC_KEY",
                 "LANGFUSE_SECRET_KEY", "LANGFUSE_ADMIN_PASSWORD"},
    "frontend": set(), "ollama": set(),
}
DB_USER = {"study-api": ("DATABASE_URL", "study_app", "study"),
           "agent-api": ("MEMORY_DATABASE_URL", "memory_app", "memory"),
           "langfuse": ("DATABASE_URL", "langfuse_app", "langfuse")}


# ---------------------------------------------------------------- carregar e normalizar o modelo
def _interpolate(text: str, env: dict[str, str]) -> str:
    text = text.replace("$$", "\0")

    def sub(m: re.Match) -> str:
        name, op, arg = m.group(1), m.group(2), m.group(3)
        value = env.get(name, "")
        if op == ":?":
            if not value:
                raise SystemExit(f"variável obrigatória ausente: {name} ({arg})")
            return value
        if op == ":-":
            return value or arg
        return value

    text = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:\?|:-)([^}]*))?\}", sub, text)
    return text.replace("\0", "$")


def _norm_ports(ports) -> list[tuple[str, str, int]]:
    out = []
    for p in ports or []:
        if isinstance(p, dict):
            out.append((p.get("host_ip", ""), str(p.get("published", "")), int(p.get("target", 0))))
        else:
            parts = str(p).split(":")
            host_ip = parts[0] if len(parts) == 3 else ""
            out.append((host_ip, parts[-2], int(parts[-1])))
    return out


def _norm_service(svc: dict) -> dict:
    s = dict(svc)
    nets = s.get("networks", [])
    s["networks"] = set(nets.keys() if isinstance(nets, dict) else nets)
    dep = s.get("depends_on", {})
    s["depends_on"] = ({k: (v or {}).get("condition", "service_started") for k, v in dep.items()}
                       if isinstance(dep, dict) else {k: "service_started" for k in dep})
    env = s.get("environment", {})
    if isinstance(env, list):
        env = dict(e.split("=", 1) for e in env)
    s["environment"] = {k: "" if v is None else str(v) for k, v in env.items()}
    s["ports"] = _norm_ports(s.get("ports"))
    s["cap_drop"] = list(s.get("cap_drop", []))
    s["security_opt"] = list(s.get("security_opt", []))
    return s


def load_model(raw: bool) -> tuple[dict, str]:
    """Devolve (modelo normalizado, modo)."""
    docker = None if raw else shutil.which("docker")
    if docker:
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False, encoding="utf-8") as f:
            f.write("".join(f"{k}={v}\n" for k, v in TEST_ENV.items()))
        try:
            r = subprocess.run([docker, "compose", "--profile", "ollama", "--env-file", f.name,
                                "-f", str(COMPOSE), "config", "--format", "json"],
                               capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        finally:
            Path(f.name).unlink(missing_ok=True)
        if r.returncode == 0:
            model, mode = json.loads(r.stdout), "docker compose config"
        else:
            sys.exit(f"docker compose config falhou:\n{r.stderr}")
    else:
        text = _interpolate(COMPOSE.read_text(encoding="utf-8"), TEST_ENV)
        model, mode = yaml.safe_load(text), "YAML cru (PyYAML; sem Docker)"
    model["services"] = {n: _norm_service(s) for n, s in model["services"].items()}
    model["networks"] = {n: (v or {}) for n, v in model.get("networks", {}).items()}
    return model, mode


# ---------------------------------------------------------------- as asserções
def _closure(deps: dict[str, set[str]], start: str) -> set[str]:
    seen, stack = set(), [start]
    while stack:
        for d in deps.get(stack.pop(), ()):
            if d not in seen:
                seen.add(d)
                stack.append(d)
    return seen


def _has_cycle(deps: dict[str, set[str]]) -> bool:
    return any(n in _closure(deps, n) for n in deps)


def check(model: dict) -> list[str]:
    """Devolve a lista de violações (vazia = tudo certo)."""
    bad: list[str] = []
    svc, nets = model["services"], model["networks"]

    def req(cond: bool, msg: str) -> None:
        if not cond:
            bad.append(msg)

    req(set(svc) == SERVICES, f"serviços diferentes do esperado: {sorted(set(svc) ^ SERVICES)}")
    # 1. portas: só frontend, agent-api e Langfuse, sempre em 127.0.0.1
    for name, s in svc.items():
        want = EXPECTED_PORTS.get(name)
        if want is None:
            req(not s["ports"], f"{name} não deveria publicar porta: {s['ports']}")
        else:
            req(s["ports"] == [want], f"{name}: portas {s['ports']} != {[want]}")
    # 2. redes
    req(nets.get("data", {}).get("internal") is True, "rede data deve ser internal")
    req(nets.get("langfuse-db", {}).get("internal") is True, "rede langfuse-db deve ser internal")
    req(not nets.get("edge", {}).get("internal"), "rede edge não é internal (precisa publicar porta)")
    for name, want in EXPECTED_NETWORKS.items():
        req(name in svc and svc[name]["networks"] == want,
            f"{name}: redes {sorted(svc.get(name, {}).get('networks', []))} != {sorted(want)}")
    # 3. depends_on: exatos, todos service_healthy, sem ciclo, agent-api sem o Langfuse
    deps = {n: set(s["depends_on"]) for n, s in svc.items()}
    for name, s in svc.items():
        req(deps[name] == EXPECTED_DEPENDS.get(name, set()),
            f"{name}: depends_on {sorted(deps[name])} != {sorted(EXPECTED_DEPENDS.get(name, set()))}")
        for dep, cond in s["depends_on"].items():
            req(cond == "service_healthy", f"{name} -> {dep}: condição {cond} (esperado service_healthy)")
    req(not _has_cycle(deps), "depends_on tem ciclo")
    req("langfuse" not in _closure(deps, "agent-api"), "agent-api não pode esperar o Langfuse (RNF-08)")
    # 4. credencial por serviço: cada um só vê as suas; o `:?` de cada segredo está no YAML cru
    for name, s in svc.items():
        blob = json.dumps({"env": s["environment"], "cmd": s.get("command"), "entrypoint": s.get("entrypoint")})
        for var, value in SECRET_VARS.items():
            if var not in ALLOWED_SECRETS[name]:
                req(value not in blob, f"{name} enxerga {var}")
    for name, (key, user, db) in DB_USER.items():
        url = svc[name]["environment"].get(key, "")
        m = re.match(r"postgres(?:ql)?(?:\+\w+)?://([^:]+):[^@]+@postgres:5432/(\w+)$", url)
        req(bool(m) and m.groups() == (user, db), f"{name}: {key} deve usar {user} no banco {db}")
    req("POSTGRES_PASSWORD" in svc["postgres"]["environment"], "postgres precisa de POSTGRES_PASSWORD")
    # 5. endurecimento dos serviços da aplicação
    for name in APP:
        req(svc[name]["cap_drop"] == ["ALL"], f"{name}: cap_drop deve ser [ALL]")
        req(svc[name].get("restart") == "unless-stopped", f"{name}: falta restart: unless-stopped")
    for name in NNP:
        req("no-new-privileges:true" in svc[name]["security_opt"], f"{name}: falta no-new-privileges")
    for name in ("postgres", "redis", "langfuse"):
        req(not svc[name]["cap_drop"], f"{name}: cap_drop ALL quebra a troca de usuário da imagem (ADR-0021)")
    # 6. healthchecks reais
    for name, s in svc.items():
        hc = s.get("healthcheck") or {}
        test = " ".join(hc.get("test", [])) if isinstance(hc.get("test"), list) else str(hc.get("test", ""))
        req(bool(test), f"{name}: sem healthcheck")
        if name in ("study-api", "mcp-server", "agent-api"):
            req("/health" in test, f"{name}: o healthcheck deve chamar GET /health")
    req("status" in " ".join(svc["agent-api"].get("healthcheck", {}).get("test", [])),
        "agent-api: o healthcheck deve exigir status ok (degraded também responde 200)")
    req("-h 127.0.0.1" in " ".join(svc["postgres"].get("healthcheck", {}).get("test", [])),
        "postgres: pg_isready deve ir por TCP (o servidor temporário do init só escuta no socket)")
    # 7. imagens fixadas e Langfuse local
    for name, s in svc.items():
        if "image" in s and "build" not in s:
            req(":" in s["image"] and not s["image"].endswith(":latest"), f"{name}: imagem sem tag fixa")
    req(svc["langfuse"]["image"] == "langfuse/langfuse:2.95.11", "langfuse deve ficar na tag 2.95.11 (ADR-0007)")
    lf = svc["langfuse"]["environment"]
    req(lf.get("TELEMETRY_ENABLED") == "false", "Langfuse: telemetria deve estar desligada")
    req(lf.get("AUTH_DISABLE_SIGNUP") == "true", "Langfuse: cadastro deve estar desativado")
    # 8. Ollama só por perfil, sem porta e só na rede edge
    req(svc["ollama"].get("profiles") == ["ollama"], "ollama deve existir só no perfil `ollama`")
    # 9. o guia promete estas variáveis na agent-api
    for var in ("CHAT_EVAL_FIELDS_ENABLED", "LLM_TIMEOUT_SECONDS", "AGENT_TURN_TIMEOUT_SECONDS"):
        req(var in svc["agent-api"]["environment"], f"agent-api não repassa {var}")
    req(svc["mcp-server"]["environment"].get("HOST") == "0.0.0.0" and nets["data"].get("internal") is True,
        "mcp-server com HOST=0.0.0.0 só é aceitável em rede interna")
    return bad


def check_env_example() -> list[str]:
    """Os segredos do .env.example ficam vazios: o `:?` do Compose obriga a preencher (nada de senha de exemplo)."""
    bad: list[str] = []
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    values = dict(re.findall(r"^([A-Z_]+)=(.*)$", text, flags=re.M))
    for var in SECRET_VARS:
        if var not in values:
            bad.append(f".env.example sem {var}")
        elif values[var].strip():
            bad.append(f".env.example: {var} deve ficar vazio (veio {values[var]!r})")
    if re.search(r"^[A-Z_]+=.*troque", text, flags=re.M | re.I):
        bad.append(".env.example ainda tem valor-marcador `troque-...` (deve ficar vazio)")
    raw = COMPOSE.read_text(encoding="utf-8")
    for var in SECRET_VARS:
        if var in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY") and f"${{{var}:?" not in raw:
            bad.append(f"docker-compose.yml: {var} deve ser obrigatória (`:?`) no Langfuse")
        elif var not in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY") and f"${{{var}:?" not in raw:
            bad.append(f"docker-compose.yml: {var} deve ser obrigatória (`${{{var}:?...}}`)")
    documented = set(re.findall(r"^#?\s*([A-Z_]+)=", text, flags=re.M))  # comentada também conta
    for svc in ("study-api", "mcp-server", "agent-api", "frontend"):
        if f"image: ${{TUTOR_IMAGE_PREFIX:-tutor-aws}}-{svc}:latest" not in raw:
            bad.append(f"docker-compose.yml: {svc} deve ter image: ${{TUTOR_IMAGE_PREFIX:-tutor-aws}}-{svc}:latest (nome fixo re-etiquetaria a stack real no --run)")
    run = (ROOT / "infra/scripts/verify-compose.sh").read_text(encoding="utf-8")
    if 'TUTOR_IMAGE_PREFIX=${PROJECT}' not in run or 'VERIFY_NO_BUILD:-}" == 1 ]] || echo "TUTOR_IMAGE_PREFIX' not in run:
        bad.append("verify-compose.sh: o --run sem VERIFY_NO_BUILD deve construir com TUTOR_IMAGE_PREFIX=<projeto>")
    if 'image rm -f "${PROJECT}-' not in run or "image rm -f tutor-aws" in run:
        bad.append("verify-compose.sh: a limpeza deve remover só as imagens do projeto do --run")
    for var, port in (("FRONTEND_HOST_PORT", "3000"), ("AGENT_API_HOST_PORT", "8000")):
        if f'"127.0.0.1:${{{var}:-{port}}}:{port}"' not in raw:
            bad.append(f"docker-compose.yml: a porta do host deve vir de ${{{var}:-{port}}}, sempre em 127.0.0.1")
    for used in set(re.findall(r"\$\{([A-Z_]+)", raw)):
        if used not in documented:
            bad.append(f".env.example não documenta {used}")
    return bad


# ---------------------------------------------------------------- mutações
def _m(fn):
    return fn


def mutations() -> list[tuple[str, callable]]:
    def s(m, n): return m["services"][n]

    def add_port(n, ip, pub, tgt):
        return lambda m: s(m, n)["ports"].append((ip, pub, tgt))

    def set_ports(n, ip, pub, tgt):
        return lambda m: s(m, n).__setitem__("ports", [(ip, pub, tgt)])

    def leak(dst, var):
        return lambda m: s(m, dst)["environment"].__setitem__("LEAK", SECRET_VARS[var])

    return [
        ("publica 5432 do Postgres", add_port("postgres", "127.0.0.1", "5432", 5432)),
        ("publica 8001 da study-api em 0.0.0.0", add_port("study-api", "0.0.0.0", "8001", 8001)),
        ("publica 8002 do mcp-server", add_port("mcp-server", "127.0.0.1", "8002", 8002)),
        ("publica 6379 do Redis", add_port("redis", "127.0.0.1", "6379", 6379)),
        ("agent-api em 0.0.0.0", set_ports("agent-api", "0.0.0.0", "8000", 8000)),
        ("frontend em 0.0.0.0", set_ports("frontend", "0.0.0.0", "3000", 3000)),
        ("Langfuse sem host_ip", set_ports("langfuse", "", "3001", 3000)),
        ("publica o Ollama", add_port("ollama", "127.0.0.1", "11434", 11434)),
        ("data sem internal", lambda m: m["networks"]["data"].pop("internal")),
        ("langfuse-db sem internal", lambda m: m["networks"]["langfuse-db"].pop("internal")),
        ("Langfuse volta para a rede data", lambda m: s(m, "langfuse")["networks"].add("data")),
        ("frontend na rede data", lambda m: s(m, "frontend")["networks"].add("data")),
        ("mcp-server na rede edge", lambda m: s(m, "mcp-server")["networks"].add("edge")),
        ("Postgres na rede edge", lambda m: s(m, "postgres")["networks"].add("edge")),
        ("tira depends_on do mcp-server", lambda m: s(m, "mcp-server")["depends_on"].clear()),
        ("tira o mcp-server do depends_on da agent-api", lambda m: s(m, "agent-api")["depends_on"].pop("mcp-server")),
        ("agent-api espera o Langfuse", lambda m: s(m, "agent-api")["depends_on"].__setitem__("langfuse", "service_healthy")),
        ("service_started no lugar de service_healthy", lambda m: s(m, "study-api")["depends_on"].__setitem__("postgres", "service_started")),
        ("ciclo postgres -> frontend", lambda m: s(m, "postgres")["depends_on"].__setitem__("frontend", "service_healthy")),
        ("senha do administrador na study-api", leak("study-api", "POSTGRES_PASSWORD")),
        ("senha do memory_app no Langfuse", leak("langfuse", "MEMORY_DB_PASSWORD")),
        ("senha do Redis no frontend", leak("frontend", "REDIS_PASSWORD")),
        ("study-api com memory_app", lambda m: s(m, "study-api")["environment"].__setitem__(
            "DATABASE_URL", "postgresql+psycopg://memory_app:x@postgres:5432/study")),
        ("agent-api no banco study", lambda m: s(m, "agent-api")["environment"].__setitem__(
            "MEMORY_DATABASE_URL", "postgresql://memory_app:x@postgres:5432/study")),
        ("agent-api sem cap_drop", lambda m: s(m, "agent-api").__setitem__("cap_drop", [])),
        ("postgres sem no-new-privileges", lambda m: s(m, "postgres").__setitem__("security_opt", [])),
        ("langfuse sem no-new-privileges", lambda m: s(m, "langfuse").__setitem__("security_opt", [])),
        ("redis sem no-new-privileges", lambda m: s(m, "redis").__setitem__("security_opt", [])),
        ("cap_drop ALL no postgres", lambda m: s(m, "postgres").__setitem__("cap_drop", ["ALL"])),
        ("study-api sem no-new-privileges", lambda m: s(m, "study-api").__setitem__("security_opt", [])),
        ("mcp-server sem restart", lambda m: s(m, "mcp-server").pop("restart")),
        ("frontend sem healthcheck", lambda m: s(m, "frontend").pop("healthcheck")),
        ("healthcheck da study-api sem /health", lambda m: s(m, "study-api")["healthcheck"].__setitem__("test", ["CMD", "true"])),
        ("healthcheck do Postgres pelo socket", lambda m: s(m, "postgres")["healthcheck"].__setitem__(
            "test", ["CMD-SHELL", "pg_isready -U postgres"])),
        ("Langfuse em latest", lambda m: s(m, "langfuse").__setitem__("image", "langfuse/langfuse:latest")),
        ("Langfuse com telemetria", lambda m: s(m, "langfuse")["environment"].__setitem__("TELEMETRY_ENABLED", "true")),
        ("Langfuse com cadastro aberto", lambda m: s(m, "langfuse")["environment"].pop("AUTH_DISABLE_SIGNUP")),
        ("Ollama fora do perfil", lambda m: s(m, "ollama").pop("profiles")),
        ("agent-api sem CHAT_EVAL_FIELDS_ENABLED", lambda m: s(m, "agent-api")["environment"].pop("CHAT_EVAL_FIELDS_ENABLED")),
    ]


def run_mutations(model: dict) -> int:
    survived = 0
    for name, mutate in mutations():
        m = copy.deepcopy(model)
        try:
            mutate(m)
        except (KeyError, AttributeError, ValueError) as exc:  # a mutação não se aplica: é erro do teste
            print(f"ERRO  {name}: mutação não aplicável ({exc!r})")
            survived += 1
            continue
        problems = check(m)
        print(f"{'MORTA' if problems else 'SOBREVIVEU':10} {name}" + (f"  <- {problems[0]}" if problems else ""))
        survived += not problems
    run_sh = ROOT / "infra/scripts/verify-compose.sh"
    text_cases = [
        (ENV_EXAMPLE, "troque no .env.example", lambda t: t + "\nX=troque-isso\n"),
        (ENV_EXAMPLE, "senha preenchida no .env.example", lambda t: re.sub(r"^REDIS_PASSWORD=.*$", "REDIS_PASSWORD=abc", t, flags=re.M)),
        (ENV_EXAMPLE, "variável usada e não documentada", lambda t: t.replace("LOG_LEVEL=INFO", "")),
        (COMPOSE, "imagem da study-api com nome fixo (re-etiquetaria a stack real)",
         lambda t: t.replace("${TUTOR_IMAGE_PREFIX:-tutor-aws}-study-api:latest", "tutor-aws-study-api:latest")),
        (COMPOSE, "imagem do frontend com nome fixo",
         lambda t: t.replace("${TUTOR_IMAGE_PREFIX:-tutor-aws}-frontend:latest", "tutor-aws-frontend:latest")),
        (run_sh, "--run sem prefixo de imagem próprio", lambda t: t.replace('TUTOR_IMAGE_PREFIX=${PROJECT}', 'TUTOR_IMAGE_PREFIX=tutor-aws')),
        (run_sh, "--run remove imagens da stack real", lambda t: t.replace('image rm -f "${PROJECT}-', 'image rm -f tutor-aws-')),
    ]
    for path, name, fn in text_cases:
        original = path.read_text(encoding="utf-8")
        try:
            path.write_text(fn(original), encoding="utf-8", newline="")
            assert path.read_text(encoding="utf-8") != original, f"mutação sem efeito: {name}"
            problems = check_env_example()
        finally:
            path.write_text(original, encoding="utf-8", newline="")
        print(f"{'MORTA' if problems else 'SOBREVIVEU':10} {name}" + (f"  <- {problems[0]}" if problems else ""))
        survived += not problems
    return survived


def main() -> int:
    raw = "--raw" in sys.argv
    model, mode = load_model(raw)
    print(f"modo: {mode}")
    problems = check(model) + check_env_example()
    for p in problems:
        print("FALHA", p)
    if problems:
        return 1
    print("OK    todas as asserções estáticas passaram")
    if "--mutate" in sys.argv:
        survived = run_mutations(model)
        print(f"mutações sobreviventes: {survived}")
        return 1 if survived else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
