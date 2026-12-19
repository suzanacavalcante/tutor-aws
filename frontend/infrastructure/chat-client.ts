// Adaptador de saída do navegador: fala só com `/api/chat` (RNF-07). Nunca reenvia sozinho um
// POST /chat: um turno repetido gravaria a resposta duas vezes na agent-api.

import { parseChatResponse } from "@/lib/responses";
import type { ChatRequest, ChatResponse } from "@/lib/types";
import { isRecord } from "@/lib/validation";

export type ChatClientResult = { ok: true; data: ChatResponse } | { ok: false; message: string };

// um pouco acima do prazo do proxy (45 s), que responde 504 antes
export const CLIENT_TIMEOUT_MS = 60_000;
const MAX_DETAIL_CHARS = 500;

const BY_STATUS: Record<number, string> = {
  404: "Aluno não encontrado. Confira o código ou limpe o campo para se cadastrar.",
  409: "Conflito no pedido. Tente de novo em instantes.",
  413: "Mensagem grande demais.",
  429: "Muitas mensagens seguidas. Aguarde um pouco e tente de novo.",
  502: "O tutor respondeu de forma inesperada. Tente de novo.",
  503: "O tutor está fora do ar no momento. Tente de novo em instantes.",
  504: "O tutor demorou demais para responder. Tente de novo.",
};

const NETWORK_ERROR = "Não foi possível falar com o servidor. Verifique a conexão e tente de novo.";

export async function sendChat(
  request: ChatRequest,
  fetchImpl: typeof fetch = (...args) => fetch(...args),
): Promise<ChatClientResult> {
  let response: Response;
  try {
    response = await fetchImpl("/api/chat", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(request),
      cache: "no-store",
      signal: AbortSignal.timeout(CLIENT_TIMEOUT_MS),
    });
  } catch {
    return { ok: false, message: NETWORK_ERROR };
  }

  const body = await readJson(response);

  if (response.ok) {
    const data = parseChatResponse(body);
    return data ? { ok: true, data } : { ok: false, message: BY_STATUS[502]! };
  }

  const detail = isRecord(body) && typeof body.detail === "string" ? body.detail.trim() : "";
  const message = detail !== "" ? detail.slice(0, MAX_DETAIL_CHARS) : (BY_STATUS[response.status] ?? BY_STATUS[502]!);
  return { ok: false, message };
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}
