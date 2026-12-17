// Adaptador de saída para a agent-api. Só os route handlers o importam (roda no servidor):
// `AGENT_API_URL` não tem o prefixo `NEXT_PUBLIC_` e por isso não entra no bundle (RNF-07).

const DEFAULT_URL = "http://127.0.0.1:8000";

export const TIMEOUTS = {
  // acima do teto de 30 s do turno da agent-api (D-28), para o erro dela chegar antes
  chat: { env: "AGENT_API_CHAT_TIMEOUT_MS", ms: 45_000 },
  // acima dos 15 s que a agent-api espera do mcp-server
  progress: { env: "AGENT_API_PROGRESS_TIMEOUT_MS", ms: 20_000 },
} as const;

export type AgentApiResult =
  | { kind: "response"; status: number; body: unknown }
  | { kind: "timeout" }
  | { kind: "unavailable" }
  | { kind: "misconfigured" };

function baseUrl(): string | null {
  const raw = process.env.AGENT_API_URL?.trim() || DEFAULT_URL;
  try {
    const url = new URL(raw);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    if (url.username || url.password) return null;
    return raw.replace(/\/+$/, "");
  } catch {
    return null;
  }
}

function timeoutMs({ env, ms }: { env: string; ms: number }): number {
  const value = Number(process.env[env]);
  return Number.isInteger(value) && value > 0 && value <= 600_000 ? value : ms;
}

/** Sem retry: repetir `POST /chat` poderia duplicar uma escrita (system design, seção 6). */
export async function callAgentApi(
  path: string,
  options: { timeout: { env: string; ms: number }; requestId: string; json?: unknown },
): Promise<AgentApiResult> {
  const base = baseUrl();
  if (base === null) return { kind: "misconfigured" };

  const headers: Record<string, string> = { "x-request-id": options.requestId };
  if (options.json !== undefined) headers["content-type"] = "application/json";
  const signal = AbortSignal.timeout(timeoutMs(options.timeout));

  try {
    const response = await fetch(`${base}${path}`, {
      method: options.json === undefined ? "GET" : "POST",
      headers,
      body: options.json === undefined ? undefined : JSON.stringify(options.json),
      cache: "no-store",
      redirect: "manual",
      signal,
    });
    // o prazo também vale para o corpo
    const text = await response.text();
    return { kind: "response", status: response.status, body: parseJson(text) };
  } catch {
    return signal.aborted ? { kind: "timeout" } : { kind: "unavailable" };
  }
}

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}
