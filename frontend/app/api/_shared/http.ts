import "server-only";

import type { AgentApiResult } from "@/lib/agent-api-result";
import { isRecord } from "@/lib/validation";

const REQUEST_ID = /^[A-Za-z0-9._-]{1,128}$/; // mesma regra da agent-api (PS-10)
/** Status da agent-api que fazem sentido para o navegador; o resto vira 502. */
const FORWARDED_STATUS = new Set([404, 409, 422, 429, 502, 503, 504]);
const MAX_DETAIL_CHARS = 500;

const UNAVAILABLE = "O tutor está indisponível no momento. Tente novamente em instantes.";
const TIMEOUT = "O tutor demorou demais para responder. Tente novamente em instantes.";
const BAD_GATEWAY = "Não foi possível obter a resposta do tutor. Tente novamente em instantes.";

export function requestIdFrom(request: Request): string {
  const raw = request.headers.get("x-request-id") ?? "";
  return REQUEST_ID.test(raw) ? raw : crypto.randomUUID();
}

export function reply(status: number, body: unknown, requestId: string): Response {
  return Response.json(body, {
    status,
    headers: { "cache-control": "no-store", "x-request-id": requestId },
  });
}

export function fail(status: number, detail: string, requestId: string): Response {
  return reply(status, { detail }, requestId);
}

/** Traduz o resultado da agent-api; nunca devolve URL, stack ou corpo de erro não previsto. */
export function relay<T>(
  result: AgentApiResult,
  parse: (body: unknown) => T | null,
  context: { route: string; requestId: string },
): Response {
  const { requestId } = context;
  if (result.kind !== "response") {
    log(context, result.kind);
    return result.kind === "timeout" ? fail(504, TIMEOUT, requestId) : fail(503, UNAVAILABLE, requestId);
  }

  const { status, body } = result;
  if (status === 200) {
    const value = parse(body);
    if (value !== null) return reply(200, value, requestId);
    log(context, "invalid_response", status);
    return fail(502, BAD_GATEWAY, requestId);
  }

  if (status >= 500 || !FORWARDED_STATUS.has(status)) log(context, "upstream_error", status);
  if (!FORWARDED_STATUS.has(status)) return fail(502, BAD_GATEWAY, requestId);

  const detail = isRecord(body) ? body.detail : undefined;
  const safe = typeof detail === "string" && detail.length <= MAX_DETAIL_CHARS;
  return fail(status, safe ? detail : BAD_GATEWAY, requestId);
}

// sem URL, corpo nem `user_id` no log (RNF-03, RNF-04)
function log(context: { route: string; requestId: string }, error: string, upstreamStatus?: number): void {
  console.error(
    JSON.stringify({
      level: "error",
      service: "frontend",
      route: context.route,
      request_id: context.requestId,
      error,
      upstream_status: upstreamStatus,
    }),
  );
}
