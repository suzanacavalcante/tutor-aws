import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as chat from "@/app/api/chat/route";
import { resetRateLimits } from "@/app/api/_shared/limits";
import * as progress from "@/app/api/progress/route";

import { jsonResponse, mockFetch, PROGRESS, THREAD_ID } from "./helpers";

const REPLY = { thread_id: THREAD_ID, reply: "Olá", tools_used: [] };

const chatRequest = (headers: Record<string, string> = {}) =>
  new Request("http://localhost:3000/api/chat", {
    method: "POST",
    headers: { "content-type": "application/json", ...headers },
    body: JSON.stringify({ message: "oi" }),
  });

const progressRequest = (id = "aluno-1", headers: Record<string, string> = {}) =>
  new Request(`http://localhost:3000/api/progress?user_id=${id}`, { headers });

beforeEach(() => {
  vi.stubEnv("AGENT_API_URL", "http://agent-api.interna:8000");
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  resetRateLimits();
});

function limits(env: Record<string, string>) {
  for (const [key, value] of Object.entries(env)) vi.stubEnv(key, value);
  resetRateLimits();
}

describe("limite de tentativas em /api/chat", () => {
  it("barra depois do limite com 429, Retry-After e sem chamar a agent-api", async () => {
    limits({ RATE_LIMIT_CHAT_PER_MINUTE: "2" });
    const fetchMock = mockFetch(async () => jsonResponse(200, REPLY));
    expect((await chat.POST(chatRequest())).status).toBe(200);
    expect((await chat.POST(chatRequest())).status).toBe(200);
    const blocked = await chat.POST(chatRequest());
    expect(blocked.status).toBe(429);
    expect(Number(blocked.headers.get("retry-after"))).toBeGreaterThanOrEqual(1);
    expect(blocked.headers.get("cache-control")).toBe("no-store");
    expect(blocked.headers.get("x-request-id")).toBeTruthy();
    expect((await blocked.json()).detail).toMatch(/Muitas requisições/);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("limite 0 desliga", async () => {
    limits({ RATE_LIMIT_CHAT_PER_MINUTE: "0" });
    mockFetch(async () => jsonResponse(200, REPLY));
    for (let i = 0; i < 40; i++) expect((await chat.POST(chatRequest())).status).toBe(200);
  });

  it("sem proxy confiável, X-Forwarded-For forjado não fura o limite", async () => {
    limits({ RATE_LIMIT_CHAT_PER_MINUTE: "1" });
    mockFetch(async () => jsonResponse(200, REPLY));
    expect((await chat.POST(chatRequest({ "x-forwarded-for": "1.1.1.1" }))).status).toBe(200);
    expect((await chat.POST(chatRequest({ "x-forwarded-for": "2.2.2.2" }))).status).toBe(429);
  });

  it("com proxy confiável cada endereço tem o seu contador", async () => {
    limits({ RATE_LIMIT_CHAT_PER_MINUTE: "1", RATE_LIMIT_TRUST_PROXY: "true" });
    mockFetch(async () => jsonResponse(200, REPLY));
    expect((await chat.POST(chatRequest({ "x-forwarded-for": "1.1.1.1" }))).status).toBe(200);
    expect((await chat.POST(chatRequest({ "x-forwarded-for": "2.2.2.2" }))).status).toBe(200);
    expect((await chat.POST(chatRequest({ "x-forwarded-for": "1.1.1.1" }))).status).toBe(429);
  });

  it("requisição inválida também gasta o limite", async () => {
    limits({ RATE_LIMIT_CHAT_PER_MINUTE: "1" });
    mockFetch(async () => jsonResponse(200, REPLY));
    const bad = new Request("http://localhost:3000/api/chat", { method: "POST", headers: { "content-type": "text/plain" }, body: "x" });
    expect((await chat.POST(bad)).status).toBe(415);
    expect((await chat.POST(chatRequest())).status).toBe(429);
  });

  it("o 429 do proxy não vaza URL interna", async () => {
    limits({ RATE_LIMIT_CHAT_PER_MINUTE: "1" });
    mockFetch(async () => jsonResponse(200, REPLY));
    await chat.POST(chatRequest());
    const text = await (await chat.POST(chatRequest())).text();
    expect(text).not.toContain("agent-api.interna");
  });
});

describe("limite de tentativas em /api/progress", () => {
  it("limite geral", async () => {
    limits({ RATE_LIMIT_PROGRESS_PER_MINUTE: "2" });
    mockFetch(async () => jsonResponse(200, PROGRESS));
    expect((await progress.GET(progressRequest())).status).toBe(200);
    expect((await progress.GET(progressRequest())).status).toBe(200);
    const blocked = await progress.GET(progressRequest());
    expect(blocked.status).toBe(429);
    expect(blocked.headers.get("retry-after")).toBeTruthy();
  });

  it("sem proxy confiável o limite de 404 fica desligado: um cliente não trava o login dos outros", async () => {
    limits({ RATE_LIMIT_NOT_FOUND_PER_MINUTE: "3" });
    const fetchMock = mockFetch(async (url) =>
      url.includes("valido") ? jsonResponse(200, PROGRESS) : jsonResponse(404, { detail: "Aluno não encontrado." }),
    );
    for (let i = 0; i < 15; i++) expect((await progress.GET(progressRequest(`chute-${i}`))).status).toBe(404);
    expect((await progress.GET(progressRequest("valido"))).status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(16);
  });

  it("com proxy confiável, depois de poucos 404 o cliente é barrado, até com código válido", async () => {
    limits({ RATE_LIMIT_NOT_FOUND_PER_MINUTE: "3", RATE_LIMIT_TRUST_PROXY: "true" });
    const ip = { "x-forwarded-for": "203.0.113.7" };
    const fetchMock = mockFetch(async (url) =>
      url.includes("valido") ? jsonResponse(200, PROGRESS) : jsonResponse(404, { detail: "Aluno não encontrado." }),
    );
    for (let i = 0; i < 3; i++) expect((await progress.GET(progressRequest(`chute-${i}`, ip))).status).toBe(404);
    const blocked = await progress.GET(progressRequest("valido", ip));
    expect(blocked.status).toBe(429);
    expect(fetchMock).toHaveBeenCalledTimes(3); // o 4º nem chegou à agent-api
    // outro cliente (outro endereço do proxy) segue livre
    expect((await progress.GET(progressRequest("valido", { "x-forwarded-for": "198.51.100.9" }))).status).toBe(200);
  });

  it("com proxy confiável, forjar o primeiro item de X-Forwarded-For não escapa do limite", async () => {
    limits({ RATE_LIMIT_NOT_FOUND_PER_MINUTE: "3", RATE_LIMIT_TRUST_PROXY: "true" });
    mockFetch(async () => jsonResponse(404, { detail: "Aluno não encontrado." }));
    const statuses: number[] = [];
    for (let i = 0; i < 6; i++) {
      statuses.push((await progress.GET(progressRequest(`chute-${i}`, { "x-forwarded-for": `9.9.9.${i}, 203.0.113.7` }))).status);
    }
    expect(statuses).toEqual([404, 404, 404, 429, 429, 429]);
  });

  it("quem acerta o código não gasta o orçamento de tentativas", async () => {
    limits({ RATE_LIMIT_NOT_FOUND_PER_MINUTE: "2", RATE_LIMIT_TRUST_PROXY: "true" });
    mockFetch(async () => jsonResponse(200, PROGRESS));
    for (let i = 0; i < 20; i++) expect((await progress.GET(progressRequest())).status).toBe(200);
  });

  it("só o 404 conta: erros 503 da agent-api não gastam o orçamento", async () => {
    limits({ RATE_LIMIT_NOT_FOUND_PER_MINUTE: "1", RATE_LIMIT_TRUST_PROXY: "true" });
    mockFetch(async () => jsonResponse(503, { detail: "fora" }));
    for (let i = 0; i < 5; i++) expect((await progress.GET(progressRequest())).status).toBe(503);
  });

  it("entrada inválida também passa pelo limite geral", async () => {
    limits({ RATE_LIMIT_PROGRESS_PER_MINUTE: "1" });
    mockFetch(async () => jsonResponse(200, PROGRESS));
    expect((await progress.GET(new Request("http://localhost:3000/api/progress"))).status).toBe(422);
    expect((await progress.GET(progressRequest())).status).toBe(429);
  });
});


describe("padrões do limite (sem variáveis de ambiente)", () => {
  function defaults() {
    for (const name of ["RATE_LIMIT_CHAT_PER_MINUTE", "RATE_LIMIT_PROGRESS_PER_MINUTE", "RATE_LIMIT_NOT_FOUND_PER_MINUTE", "RATE_LIMIT_TRUST_PROXY"]) {
      vi.stubEnv(name, undefined);
    }
    resetRateLimits();
  }

  it("chat: 30 por minuto", async () => {
    defaults();
    mockFetch(async () => jsonResponse(200, REPLY));
    for (let i = 0; i < 30; i++) expect((await chat.POST(chatRequest())).status).toBe(200);
    expect((await chat.POST(chatRequest())).status).toBe(429);
  });

  it("por padrão o proxy NÃO é confiável: X-Forwarded-For forjado não separa clientes", async () => {
    defaults();
    mockFetch(async () => jsonResponse(200, REPLY));
    for (let i = 0; i < 30; i++) expect((await chat.POST(chatRequest({ "x-forwarded-for": `9.9.9.${i}` }))).status).toBe(200);
    expect((await chat.POST(chatRequest({ "x-forwarded-for": "9.9.9.200" }))).status).toBe(429);
  });

  it("progresso: 120 por minuto", async () => {
    defaults();
    mockFetch(async () => jsonResponse(200, PROGRESS));
    for (let i = 0; i < 120; i++) expect((await progress.GET(progressRequest())).status).toBe(200);
    expect((await progress.GET(progressRequest())).status).toBe(429);
  });

  it("404: 10 por minuto com proxy confiável", async () => {
    defaults();
    vi.stubEnv("RATE_LIMIT_TRUST_PROXY", "true");
    resetRateLimits();
    mockFetch(async () => jsonResponse(404, { detail: "x" }));
    const ip = { "x-forwarded-for": "203.0.113.7" };
    for (let i = 0; i < 10; i++) expect((await progress.GET(progressRequest(`c${i}`, ip))).status).toBe(404);
    expect((await progress.GET(progressRequest("c10", ip))).status).toBe(429);
  });
});
