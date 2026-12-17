import type { ChatRequest } from "./types";

/** Teto de `MAX_MESSAGE_CHARS` da agent-api; o limite em vigor é dela e volta como 422. */
export const MAX_MESSAGE_CHARS = 32_000;
/** Mesmas regras de `normalize_user_id` da agent-api. */
export const MAX_USER_ID_CHARS = 128;

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
// controles, formatos, surrogates e separadores fora o espaço comum (`str.isprintable`)
const NOT_PRINTABLE = /(?! )[\p{C}\p{Z}]/u;

export type Parsed<T> = { ok: true; value: T } | { ok: false; detail: string };

export function parseUserId(value: unknown): Parsed<string> {
  const cleaned = typeof value === "string" ? value.trim() : "";
  const valid =
    cleaned !== "" &&
    [...cleaned].length <= MAX_USER_ID_CHARS &&
    !NOT_PRINTABLE.test(cleaned) &&
    !/[/\\]/.test(cleaned) &&
    cleaned !== "." &&
    cleaned !== "..";
  return valid ? { ok: true, value: cleaned } : { ok: false, detail: "Identificador de aluno inválido." };
}

/** Devolve só os campos do contrato: o que vier a mais não chega à agent-api. */
export function parseChatRequest(body: unknown): Parsed<ChatRequest> {
  if (!isRecord(body)) return { ok: false, detail: "Requisição inválida." };

  const message = typeof body.message === "string" ? body.message.trim() : "";
  if (message === "") return { ok: false, detail: "A mensagem não pode estar vazia." };
  if (!message.isWellFormed()) return { ok: false, detail: "A mensagem contém caracteres inválidos." };
  if ([...message].length > MAX_MESSAGE_CHARS) return { ok: false, detail: "Mensagem longa demais." };

  const value: ChatRequest = { message };

  if (body.user_id !== undefined && body.user_id !== null) {
    const userId = parseUserId(body.user_id);
    if (!userId.ok) return userId;
    value.user_id = userId.value;
  }

  if (body.thread_id !== undefined && body.thread_id !== null) {
    const threadId = typeof body.thread_id === "string" ? body.thread_id.trim().toLowerCase() : "";
    if (!UUID_V4.test(threadId)) return { ok: false, detail: "thread_id deve ser um UUID v4." };
    value.thread_id = threadId;
  }

  return { ok: true, value };
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
