import "server-only";

import { clientKey, createRateLimiter, readRateLimitConfig, type RateLimiter } from "@/lib/rate-limit";

import { reply } from "./http";

// limite por cliente, em memória e por processo (ADR-0019): protege a agent-api e dificulta
// adivinhar códigos de aluno pelo 200/404 de /api/progress
interface Limiters {
  trustProxy: boolean;
  chat: RateLimiter;
  progress: RateLimiter;
  /**
   * Conta só as respostas 404 do progresso. **Só com proxy confiável**: sem ele todos os clientes
   * dividem um contador e um único cliente travaria o login de todos. Os códigos são UUID v4, então
   * varrer já é inviável; o limite geral segue como freio.
   */
  notFound: RateLimiter;
}

let cached: Limiters | null = null;

function limiters(): Limiters {
  if (cached) return cached;
  const config = readRateLimitConfig(process.env);
  const minute = 60_000;
  const now = () => Date.now();
  cached = {
    trustProxy: config.trustProxy,
    chat: createRateLimiter({ limit: config.chatPerMinute, windowMs: minute, now }),
    progress: createRateLimiter({ limit: config.progressPerMinute, windowMs: minute, now }),
    notFound: createRateLimiter({ limit: config.trustProxy ? config.notFoundPerMinute : 0, windowMs: minute, now }),
  };
  return cached;
}

/** Só para testes: recarrega a configuração e zera os contadores. */
export function resetRateLimits(): void {
  cached = null;
}

export function clientOf(request: Request): string {
  return clientKey(request.headers.get("x-forwarded-for"), limiters().trustProxy);
}

function tooMany(retryAfterSeconds: number, requestId: string): Response {
  const response = reply(
    429,
    { detail: `Muitas requisições. Aguarde ${retryAfterSeconds} s e tente de novo.` },
    requestId,
  );
  response.headers.set("retry-after", String(retryAfterSeconds));
  return response;
}

/** `Response` 429 se o cliente estourou o limite do chat; `null` se pode seguir. */
export function limitChat(request: Request, requestId: string): Response | null {
  const decision = limiters().chat.take(clientOf(request));
  return decision.allowed ? null : tooMany(decision.retryAfterSeconds, requestId);
}

/** Idem para o progresso: limite geral mais o de tentativas com código inexistente. */
export function limitProgress(request: Request, requestId: string): Response | null {
  const { progress, notFound } = limiters();
  const key = clientOf(request);
  const blocked = notFound.peek(key);
  if (!blocked.allowed) return tooMany(blocked.retryAfterSeconds, requestId);
  const decision = progress.take(key);
  return decision.allowed ? null : tooMany(decision.retryAfterSeconds, requestId);
}

/** Chamada depois da resposta do progresso: cada 404 gasta o orçamento de tentativas. */
export function recordNotFound(request: Request): void {
  limiters().notFound.take(clientOf(request));
}
