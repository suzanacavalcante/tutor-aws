import { callAgentApi, TIMEOUTS } from "@/infrastructure/agent-api";
import { parseChatResponse } from "@/lib/responses";
import { parseChatRequest } from "@/lib/validation";

import { fail, relay, requestIdFrom } from "../_shared/http";
import { limitChat } from "../_shared/limits";

// 32 mil caracteres em UTF-8 (até 4 bytes cada) cabem com folga
const MAX_BODY_BYTES = 256 * 1024;

export async function POST(request: Request): Promise<Response> {
  const requestId = requestIdFrom(request);

  const limited = limitChat(request, requestId);
  if (limited) return limited;

  // exigir JSON força o preflight em chamadas de outro site, que não passa (sem CORS)
  const contentType = request.headers.get("content-type")?.split(";")[0]?.trim().toLowerCase();
  if (contentType !== "application/json") {
    return fail(415, "O corpo deve ser application/json.", requestId);
  }

  const raw = await readLimited(request, MAX_BODY_BYTES);
  if (raw === null) return fail(413, "Requisição grande demais.", requestId);

  let body: unknown;
  try {
    body = JSON.parse(raw);
  } catch {
    return fail(422, "JSON inválido.", requestId);
  }

  const parsed = parseChatRequest(body);
  if (!parsed.ok) return fail(422, parsed.detail, requestId);

  const result = await callAgentApi("/chat", { timeout: TIMEOUTS.chat, requestId, json: parsed.value });
  return relay(result, parseChatResponse, { route: "/api/chat", requestId });
}

/** `null` se passar do teto; para de ler em vez de acumular o corpo inteiro. */
async function readLimited(request: Request, limit: number): Promise<string | null> {
  if (request.body === null) return "";
  const decoder = new TextDecoder();
  let size = 0;
  let text = "";
  for await (const chunk of request.body) {
    size += chunk.byteLength;
    if (size > limit) return null;
    text += decoder.decode(chunk, { stream: true });
  }
  return text + decoder.decode();
}
