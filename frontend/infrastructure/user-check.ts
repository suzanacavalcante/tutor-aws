// Confere no servidor se um código de aluno existe, pela rota de proxy `/api/progress` (RNF-07).

import { isRecord } from "@/lib/validation";

export type UserCheck = { kind: "found" } | { kind: "not_found" } | { kind: "failed"; message: string };

const TIMEOUT_MS = 25_000;
const MAX_DETAIL_CHARS = 500;
const UNAVAILABLE = "Não foi possível conferir o código agora. Tente de novo em instantes.";

export async function checkUser(
  userId: string,
  fetchImpl: typeof fetch = (...args) => fetch(...args),
): Promise<UserCheck> {
  let response: Response;
  try {
    response = await fetchImpl(`/api/progress?user_id=${encodeURIComponent(userId)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { kind: "failed", message: UNAVAILABLE };
  }
  if (response.ok) return { kind: "found" };
  if (response.status === 404) return { kind: "not_found" };
  let detail = "";
  try {
    const body: unknown = await response.json();
    if (isRecord(body) && typeof body.detail === "string") detail = body.detail.trim().slice(0, MAX_DETAIL_CHARS);
  } catch {
    // corpo ilegível: vale a mensagem padrão
  }
  return { kind: "failed", message: detail || UNAVAILABLE };
}
