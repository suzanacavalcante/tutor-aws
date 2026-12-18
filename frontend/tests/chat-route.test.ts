import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as route from "@/app/api/chat/route";

import { jsonResponse, mockFetch, THREAD_ID } from "./helpers";

const { POST } = route;
const REPLY = { thread_id: THREAD_ID, reply: "Olá", tools_used: ["next_questions"] };

function chatRequest(body: unknown, headers: Record<string, string> = {}): Request {
  return new Request("http://localhost:3000/api/chat", {
    method: "POST",
    headers: { "content-type": "application/json", ...headers },
    body: typeof body === "string" ? body : JSON.stringify(body),
  });
}

beforeEach(() => {
  vi.stubEnv("AGENT_API_URL", "http://agent-api.interna:8000");
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("POST /api/chat", () => {
  it("repassa só os campos do contrato à agent-api e devolve a resposta", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(200, { ...REPLY, user_id: "aluno-1" }));

    const response = await POST(
      chatRequest({ message: "  oi  ", user_id: " aluno-1 ", thread_id: THREAD_ID.toUpperCase(), admin: true }),
    );

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ...REPLY, user_id: "aluno-1" });
    expect(response.headers.get("cache-control")).toBe("no-store");
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("http://agent-api.interna:8000/chat");
    expect(init.method).toBe("POST");
    expect(init.redirect).toBe("manual");
    expect(JSON.parse(String(init.body))).toEqual({ message: "oi", user_id: "aluno-1", thread_id: THREAD_ID });
  });

  it("aceita cadastro sem user_id e repassa o devolvido (D-01)", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(200, { ...REPLY, user_id: "novo" }));

    const response = await POST(chatRequest({ message: "quero me cadastrar", user_id: null }));

    expect((await response.json()).user_id).toBe("novo");
    expect(JSON.parse(String(fetchMock.mock.calls[0]![1].body))).toEqual({ message: "quero me cadastrar" });
  });

  it("não devolve ao navegador os campos do eval", async () => {
    mockFetch(async () => jsonResponse(200, { ...REPLY, tool_calls: [{}], fallback: false, trace_id: "x" }));

    const response = await POST(chatRequest({ message: "oi" }));

    expect(await response.json()).toEqual(REPLY);
  });

  it.each([
    ["JSON inválido", "{"],
    ["não é objeto", "[1]"],
    ["sem mensagem", {}],
    ["mensagem vazia", { message: "   " }],
    ["mensagem não textual", { message: 1 }],
    ["mensagem longa demais", { message: "a".repeat(32_001) }],
    ["surrogate solto", '{"message":"\\ud800"}'],
    ["user_id com barra", { message: "oi", user_id: "a/b" }],
    ["user_id ponto-ponto", { message: "oi", user_id: ".." }],
    ["user_id com controle", { message: "oi", user_id: "a\u0007b" }],
    ["user_id longo", { message: "oi", user_id: "a".repeat(129) }],
    ["user_id numérico", { message: "oi", user_id: 7 }],
    ["thread_id inválido", { message: "oi", thread_id: "123" }],
  ])("recusa com 422 sem chamar a agent-api: %s", async (_nome, body) => {
    const fetchMock = mockFetch(async () => jsonResponse(200, REPLY));

    const response = await POST(chatRequest(body));

    expect(response.status).toBe(422);
    expect(typeof (await response.json()).detail).toBe("string");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("recusa com 415 o corpo que não é application/json (barra POST entre sites)", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(200, REPLY));

    const response = await POST(chatRequest({ message: "oi" }, { "content-type": "text/plain" }));

    expect(response.status).toBe(415);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("recusa com 413 o corpo grande demais", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(200, REPLY));

    const response = await POST(chatRequest({ message: "oi", lixo: "a".repeat(300_000) }));

    expect(response.status).toBe(413);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([404, 422, 502, 503])("repassa o status %i e o detail da agent-api", async (status) => {
    mockFetch(async () => jsonResponse(status, { detail: "Mensagem do tutor.", interno: "x" }));

    const response = await POST(chatRequest({ message: "oi" }));

    expect(response.status).toBe(status);
    expect(await response.json()).toEqual({ detail: "Mensagem do tutor." });
  });

  it.each([
    ["500 com stack", jsonResponse(500, "Traceback (most recent call last) http://agent-api.interna:8000")],
    ["redirecionamento", jsonResponse(307, "", { location: "http://outro/" })],
    ["200 que não é JSON", jsonResponse(200, "<html>")],
    ["200 fora do contrato", jsonResponse(200, { reply: "sem thread" })],
  ])("vira 502 genérico, sem vazar o corpo: %s", async (_nome, upstream) => {
    mockFetch(async () => upstream);

    const response = await POST(chatRequest({ message: "oi" }));
    const text = await response.text();

    expect(response.status).toBe(502);
    expect(text).not.toContain("Traceback");
    expect(text).not.toContain("agent-api.interna");
  });

  it("troca o detail que não é texto pela mensagem genérica", async () => {
    mockFetch(async () => jsonResponse(503, { detail: [{ loc: ["x"] }] }));

    const response = await POST(chatRequest({ message: "oi" }));

    expect(response.status).toBe(503);
    expect(typeof (await response.json()).detail).toBe("string");
  });

  it("agent-api fora do ar vira 503 sem URL interna", async () => {
    mockFetch(async () => {
      throw new TypeError("fetch failed: connect ECONNREFUSED agent-api.interna:8000");
    });

    const response = await POST(chatRequest({ message: "oi" }));

    expect(response.status).toBe(503);
    expect(await response.text()).not.toContain("agent-api.interna");
  });

  it("estouro do prazo vira 504 e não repete a chamada", async () => {
    vi.stubEnv("AGENT_API_CHAT_TIMEOUT_MS", "20");
    const fetchMock = mockFetch(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          init.signal!.addEventListener("abort", () => reject(init.signal!.reason));
        }),
    );

    const response = await POST(chatRequest({ message: "oi" }));

    expect(response.status).toBe(504);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it.each(["ftp://x", "não é url", "http://user:senha@agent-api:8000"])(
    "AGENT_API_URL inválida vira 503 sem chamar nada: %s",
    async (value) => {
      vi.stubEnv("AGENT_API_URL", value);
      const fetchMock = mockFetch(async () => jsonResponse(200, REPLY));

      const response = await POST(chatRequest({ message: "oi" }));

      expect(response.status).toBe(503);
      expect(await response.text()).not.toContain("senha");
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );

  it("usa o endereço local quando AGENT_API_URL não está definida", async () => {
    vi.stubEnv("AGENT_API_URL", "");
    const fetchMock = mockFetch(async () => jsonResponse(200, REPLY));

    await POST(chatRequest({ message: "oi" }));

    expect(fetchMock.mock.calls[0]![0]).toBe("http://127.0.0.1:8000/chat");
  });

  it("propaga o X-Request-ID válido e troca o inválido (PS-10)", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(200, REPLY));

    const kept = await POST(chatRequest({ message: "oi" }, { "x-request-id": "abc-123" }));
    const replaced = await POST(chatRequest({ message: "oi" }, { "x-request-id": "<script>" }));

    expect(kept.headers.get("x-request-id")).toBe("abc-123");
    expect(new Headers(fetchMock.mock.calls[0]![1].headers).get("x-request-id")).toBe("abc-123");
    expect(replaced.headers.get("x-request-id")).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("só expõe POST", () => {
    expect(Object.keys(route).filter((name) => /^[A-Z]+$/.test(name))).toEqual(["POST"]);
  });

  it.each([200, 503])("não devolve cabeçalhos de CORS, nem os da agent-api: %i", async (status) => {
    mockFetch(async () => jsonResponse(status, REPLY, { "access-control-allow-origin": "*" }));

    const response = await POST(chatRequest({ message: "oi" }, { origin: "http://outro.test" }));

    expect([...response.headers.keys()].filter((name) => name.startsWith("access-control-"))).toEqual([]);
  });

  it("aceita detail de 500 caracteres e troca o de 501 pela mensagem genérica", async () => {
    mockFetch(async () => jsonResponse(422, { detail: "a".repeat(500) }));
    const atLimit = await POST(chatRequest({ message: "oi" }));
    mockFetch(async () => jsonResponse(422, { detail: "a".repeat(501) }));
    const overLimit = await POST(chatRequest({ message: "oi" }));

    expect((await atLimit.json()).detail).toBe("a".repeat(500));
    expect(overLimit.status).toBe(422);
    expect((await overLimit.json()).detail).not.toContain("aaa");
  });

  it.each([
    [
      "erro da agent-api",
      async () => jsonResponse(500, "corpo-secreto http://agent-api.interna:8000"),
      { error: "upstream_error", upstream_status: 500 },
    ],
    [
      "agent-api fora do ar",
      async (): Promise<Response> => {
        throw new TypeError("ECONNREFUSED agent-api.interna");
      },
      { error: "unavailable" },
    ],
  ])("loga só metadados, sem URL, user_id nem mensagem: %s", async (_nome, upstream, expected) => {
    mockFetch(upstream);

    await POST(chatRequest({ message: "mensagem-secreta", user_id: "aluno-secreto" }, { "x-request-id": "req-1" }));

    const calls = vi.mocked(console.error).mock.calls;
    expect(calls).toHaveLength(1);
    expect(calls[0]).toHaveLength(1);
    expect(JSON.parse(String(calls[0]![0]))).toEqual({
      level: "error",
      service: "frontend",
      route: "/api/chat",
      request_id: "req-1",
      ...expected,
    });
  });
});
