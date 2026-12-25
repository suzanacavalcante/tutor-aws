// Limite de requisições por cliente, em janela fixa e em memória (#42, ADR-0019). Funções puras
// com o relógio injetado. O estado é de UM processo: com várias instâncias cada uma conta por si
// (o limite efetivo é o configurado vezes o número de instâncias).

export interface RateDecision {
  allowed: boolean;
  /** Segundos até a janela do cliente zerar (para o `Retry-After`). 0 quando permitido. */
  retryAfterSeconds: number;
}

export interface RateLimiter {
  /** Conta uma requisição e diz se ela passa. */
  take(key: string): RateDecision;
  /** Só consulta: o cliente já estourou o limite nesta janela? Não conta. */
  peek(key: string): RateDecision;
}

export interface RateLimiterOptions {
  /** Requisições por janela. 0 ou negativo desliga o limite. */
  limit: number;
  windowMs: number;
  now: () => number;
  /** Teto de clientes guardados, para o mapa não crescer sem limite. */
  maxKeys?: number;
}

interface Entry {
  count: number;
  resetAt: number;
}

const ALLOWED: RateDecision = { allowed: true, retryAfterSeconds: 0 };

export function createRateLimiter({ limit, windowMs, now, maxKeys = 10_000 }: RateLimiterOptions): RateLimiter {
  const entries = new Map<string, Entry>();
  const enabled = limit > 0;

  const retryAfter = (entry: Entry, at: number) => Math.max(1, Math.ceil((entry.resetAt - at) / 1000));

  function active(key: string, at: number): Entry | undefined {
    const entry = entries.get(key);
    return entry && at < entry.resetAt ? entry : undefined;
  }

  function makeRoom(at: number): void {
    if (entries.size < maxKeys) return;
    for (const [key, entry] of entries) if (at >= entry.resetAt) entries.delete(key);
    // ainda cheio: descarta o mais antigo (ordem de inserção)
    while (entries.size >= maxKeys) {
      const oldest = entries.keys().next();
      if (oldest.done) break;
      entries.delete(oldest.value);
    }
  }

  return {
    take(key) {
      if (!enabled) return ALLOWED;
      const at = now();
      const entry = active(key, at);
      if (!entry) {
        makeRoom(at);
        entries.set(key, { count: 1, resetAt: at + windowMs });
        return ALLOWED;
      }
      entry.count += 1;
      return entry.count <= limit ? ALLOWED : { allowed: false, retryAfterSeconds: retryAfter(entry, at) };
    },
    peek(key) {
      if (!enabled) return ALLOWED;
      const at = now();
      const entry = active(key, at);
      if (!entry || entry.count < limit) return ALLOWED;
      return { allowed: false, retryAfterSeconds: retryAfter(entry, at) };
    },
  };
}

export interface RateLimitConfig {
  chatPerMinute: number;
  progressPerMinute: number;
  /** Respostas 404 de `/api/progress` por minuto: o sinal de quem tenta adivinhar códigos. */
  notFoundPerMinute: number;
  trustProxy: boolean;
}

export const DEFAULT_RATE_LIMITS: RateLimitConfig = {
  chatPerMinute: 30,
  progressPerMinute: 120,
  notFoundPerMinute: 10,
  trustProxy: false,
};

function count(value: string | undefined, fallback: number): number {
  if (value === undefined || value.trim() === "") return fallback;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed >= 0 && parsed <= 100_000 ? parsed : fallback;
}

/** Lê as variáveis de ambiente; valor ausente ou inválido volta ao padrão (nunca desliga sem querer). */
export function readRateLimitConfig(env: Record<string, string | undefined>): RateLimitConfig {
  return {
    chatPerMinute: count(env.RATE_LIMIT_CHAT_PER_MINUTE, DEFAULT_RATE_LIMITS.chatPerMinute),
    progressPerMinute: count(env.RATE_LIMIT_PROGRESS_PER_MINUTE, DEFAULT_RATE_LIMITS.progressPerMinute),
    notFoundPerMinute: count(env.RATE_LIMIT_NOT_FOUND_PER_MINUTE, DEFAULT_RATE_LIMITS.notFoundPerMinute),
    trustProxy: env.RATE_LIMIT_TRUST_PROXY?.trim().toLowerCase() === "true",
  };
}

const IP_TEXT = /^[0-9a-fA-F:.]{2,45}$/;

/**
 * Identifica o cliente. O cabeçalho `X-Forwarded-For` é forjável por quem fala direto com o
 * servidor, então só vale com `trustProxy` (atrás de um proxy que o acrescenta). Os proxies comuns
 * (nginx `$proxy_add_x_forwarded_for`, ALB) **acrescentam** o endereço que viram ao FIM da lista;
 * os itens anteriores vêm do cliente e são forjáveis. Por isso vale o item mais à direita, o que o
 * proxy confiável escreveu. Sem proxy confiável, todos dividem um único contador ("local").
 */
export function clientKey(forwardedFor: string | null, trustProxy: boolean): string {
  if (!trustProxy) return "local";
  const last = forwardedFor?.split(",").at(-1)?.trim() ?? "";
  return IP_TEXT.test(last) ? last : "unknown";
}
