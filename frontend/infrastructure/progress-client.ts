// Busca o progresso (que traz o cronograma) em `/api/progress` (RNF-07). Só leitura.

import type { ProgressClientResult } from "@/lib/client-results";
import { parseProgress } from "@/lib/responses";
import { isRecord } from "@/lib/validation";

const TIMEOUT_MS = 25_000;
const MAX_DETAIL_CHARS = 500;
const UNAVAILABLE = "Não foi possível carregar o cronograma agora.";

export async function fetchProgress(
  userId: string,
  fetchImpl: typeof fetch = (...args) => fetch(...args),
): Promise<ProgressClientResult> {
  let response: Response;
  try {
    response = await fetchImpl(`/api/progress?user_id=${encodeURIComponent(userId)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { ok: false, message: UNAVAILABLE };
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // corpo ilegível: vale a mensagem padrão
  }

  if (response.ok) {
    const progress = parseProgress(body);
    return progress ? { ok: true, progress } : { ok: false, message: UNAVAILABLE };
  }
  const detail = isRecord(body) && typeof body.detail === "string" ? body.detail.trim().slice(0, MAX_DETAIL_CHARS) : "";
  return { ok: false, message: detail || UNAVAILABLE };
}
