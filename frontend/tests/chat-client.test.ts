import { describe, expect, it, vi } from "vitest";

import { CLIENT_TIMEOUT_MS, sendChat } from "@/infrastructure/chat-client";

import { jsonResponse, THREAD_ID } from "./helpers";

const ok = { thread_id: THREAD_ID, reply: "oi", tools_used: [], user_id: "ana-1" };

describe("sendChat", () => {
  it("envia JSON para /api/chat e devolve a resposta validada", async () => {
    const fetchMock = vi.fn(async () => jsonResponse(200, ok));
    const result = await sendChat({ message: "oi" }, fetchMock);
    expect(result).toEqual({ ok: true, data: ok });
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/chat");
    expect(init.method).toBe("POST");
    expect(new Headers(init.headers).get("content-type")).toBe("application/json");
    expect(JSON.parse(init.body as string)).toEqual({ message: "oi" });
    expect(init.cache).toBe("no-store");
  });

  it.each([
    [503, "A agent-api está fora do ar."],
    [504, "Demorou demais."],
    [422, "Mensagem longa demais."],
  ])("usa o detail do erro %i", async (status, detail) => {
    const result = await sendChat({ message: "oi" }, async () => jsonResponse(status, { detail }));
    expect(result).toEqual({ ok: false, message: detail });
  });

  it("erro sem detail legível vira mensagem por status", async () => {
    const result = await sendChat({ message: "oi" }, async () => new Response("<html>", { status: 502 }));
    expect(result.ok).toBe(false);
    expect(result.ok === false && result.message).toMatch(/tutor/i);
  });

  it("falha de rede vira mensagem clara, sem repassar a exceção", async () => {
    const result = await sendChat({ message: "oi" }, async () => {
      throw new TypeError("Failed to fetch http://secreto");
    });
    expect(result).toEqual({ ok: false, message: expect.stringMatching(/conex|servidor/i) });
    expect(JSON.stringify(result)).not.toContain("secreto");
  });

  it("200 fora do contrato é erro", async () => {
    const result = await sendChat({ message: "oi" }, async () => jsonResponse(200, { reply: 1 }));
    expect(result.ok).toBe(false);
  });

  it("não reenvia sozinho (sem retry em POST /chat)", async () => {
    const fetchMock = vi.fn(async () => jsonResponse(503, { detail: "x" }));
    await sendChat({ message: "oi" }, fetchMock);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("detail gigante é cortado", async () => {
    const result = await sendChat({ message: "oi" }, async () => jsonResponse(503, { detail: "x".repeat(5000) }));
    expect(result.ok === false && result.message.length).toBeLessThanOrEqual(500);
  });

  it("aplica o prazo do cliente (60 s) e vira erro de conexão ao estourar", async () => {
    expect(CLIENT_TIMEOUT_MS).toBe(60_000);
    const spy = vi.spyOn(AbortSignal, "timeout");
    let signal: AbortSignal | undefined;
    const result = await sendChat({ message: "oi" }, (_url, init) => {
      signal = init?.signal as AbortSignal;
      return Promise.reject(new DOMException("aborted", "TimeoutError"));
    });
    expect(spy).toHaveBeenCalledWith(60_000);
    expect(signal).toBeInstanceOf(AbortSignal);
    expect(result.ok === false && result.message).toMatch(/servidor/);
    spy.mockRestore();
  });
});
