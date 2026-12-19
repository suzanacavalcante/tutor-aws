import { describe, expect, it, vi } from "vitest";

import { checkUser } from "@/infrastructure/user-check";

import { jsonResponse } from "./helpers";

describe("checkUser", () => {
  it("200: existe, com o código codificado na URL", async () => {
    const f = vi.fn(async () => jsonResponse(200, {}));
    expect(await checkUser("a b&c", f)).toEqual({ kind: "found" });
    expect((f.mock.calls[0] as unknown as [string])[0]).toBe("/api/progress?user_id=a%20b%26c");
  });

  it("404: não existe", async () => {
    expect(await checkUser("x", async () => jsonResponse(404, { detail: "n" }))).toEqual({ kind: "not_found" });
  });

  it("outros erros usam o detail ou a mensagem padrão", async () => {
    expect(await checkUser("x", async () => jsonResponse(503, { detail: "fora" }))).toEqual({ kind: "failed", message: "fora" });
    const r = await checkUser("x", async () => new Response("<html>", { status: 502 }));
    expect(r.kind === "failed" && r.message).toMatch(/Tente de novo/);
  });

  it("falha de rede vira erro sem expor a exceção", async () => {
    const r = await checkUser("x", async () => {
      throw new TypeError("http://secreto");
    });
    expect(JSON.stringify(r)).not.toContain("secreto");
    expect(r.kind).toBe("failed");
  });

  it("aplica o prazo de 25 s e vira erro ao estourar", async () => {
    const spy = vi.spyOn(AbortSignal, "timeout");
    let signal: unknown;
    const r = await checkUser("x", (_url, init) => {
      signal = init?.signal;
      return Promise.reject(new DOMException("aborted", "TimeoutError"));
    });
    expect(spy).toHaveBeenCalledWith(25_000);
    expect(signal).toBeInstanceOf(AbortSignal);
    expect(r.kind).toBe("failed");
    spy.mockRestore();
  });
});
