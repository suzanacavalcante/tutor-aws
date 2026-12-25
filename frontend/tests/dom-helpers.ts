import { vi } from "vitest";

import { PLAN, PROGRESS, THREAD_ID } from "./helpers";

export const replace = vi.fn();

export const progressBody = (over: Record<string, unknown> = {}) => ({ ...PROGRESS, user_id: "ana-1", study_plan: PLAN, ...over });

export type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>;

export function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

/** `fetch` simulado por rota; guarda as chamadas para as asserções. */
export function installFetch(routes: { chat?: Handler; progress?: Handler }) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    if (url.startsWith("/api/chat")) return (routes.chat ?? (() => json(200, { thread_id: THREAD_ID, reply: "Olá!", tools_used: [] })))(url, init);
    if (url.startsWith("/api/progress")) return (routes.progress ?? (() => json(200, progressBody())))(url, init);
    throw new Error(`fetch inesperado: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return {
    calls,
    chatCalls: () => calls.filter((c) => c.url.startsWith("/api/chat")),
    progressCalls: () => calls.filter((c) => c.url.startsWith("/api/progress")),
  };
}
