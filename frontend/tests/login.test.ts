import { describe, expect, it, vi } from "vitest";

import { enterWithCode, registerStudent } from "@/application/login";
import type { ChatClientResult } from "@/infrastructure/chat-client";
import type { UserCheck } from "@/infrastructure/user-check";

import { THREAD_ID } from "./helpers";

describe("enterWithCode", () => {
  const found = async (): Promise<UserCheck> => ({ kind: "found" });

  it("código existente: grava e entra (D-55)", async () => {
    const saveUserId = vi.fn();
    const check = vi.fn(found);
    expect(await enterWithCode("  ana-1 ", { check, saveUserId })).toEqual({ kind: "entered", userId: "ana-1" });
    expect(check).toHaveBeenCalledWith("ana-1");
    expect(saveUserId).toHaveBeenCalledWith("ana-1");
  });

  it.each(["", "   ", "a/b", "..", "a\\b"])("código %j inválido não chama a rede nem grava", async (code) => {
    const check = vi.fn(found);
    const saveUserId = vi.fn();
    expect(await enterWithCode(code, { check, saveUserId })).toMatchObject({ kind: "invalid" });
    expect(check).not.toHaveBeenCalled();
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("código inexistente não grava", async () => {
    const saveUserId = vi.fn();
    expect(await enterWithCode("x", { check: async () => ({ kind: "not_found" }), saveUserId })).toEqual({ kind: "not_found" });
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("falha na conferência não grava e mostra o motivo", async () => {
    const saveUserId = vi.fn();
    const r = await enterWithCode("x", { check: async () => ({ kind: "failed", message: "fora do ar" }), saveUserId });
    expect(r).toEqual({ kind: "failed", message: "fora do ar" });
    expect(saveUserId).not.toHaveBeenCalled();
  });
});

describe("registerStudent", () => {
  const form = { name: "Ana", level: "iniciante", examDate: "2027-02-28", goal: "S3" };
  const ok = (user_id?: string): ChatClientResult => ({
    ok: true,
    data: { thread_id: THREAD_ID, reply: "Pronto", tools_used: ["create_user"], ...(user_id && { user_id }) },
  });

  it("envia a mensagem estruturada em modo cadastro e grava o user_id devolvido (D-01)", async () => {
    const send = vi.fn(async () => ok("ana-7"));
    const saveUserId = vi.fn();
    expect(await registerStudent(form, { send, saveUserId })).toEqual({ kind: "registered", userId: "ana-7" });
    const request = (send.mock.calls[0] as unknown as [{ message: string; user_id?: string; thread_id?: string }])[0];
    expect(request.user_id).toBeUndefined();
    expect(request.thread_id).toBeUndefined();
    expect(request.message).toContain("nome: Ana");
    expect(saveUserId).toHaveBeenCalledWith("ana-7");
  });

  it("formulário inválido não chama a rede", async () => {
    const send = vi.fn(async () => ok("x"));
    const r = await registerStudent({ ...form, name: "" }, { send, saveUserId: vi.fn() });
    expect(r).toMatchObject({ kind: "invalid", errors: { name: expect.any(String) } });
    expect(send).not.toHaveBeenCalled();
  });

  it("resposta sem user_id: incompleto, nada gravado", async () => {
    const saveUserId = vi.fn();
    expect(await registerStudent(form, { send: async () => ok(), saveUserId })).toEqual({ kind: "incomplete", reply: "Pronto" });
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("user_id devolvido inválido não é gravado", async () => {
    const saveUserId = vi.fn();
    expect(await registerStudent(form, { send: async () => ok("a/b"), saveUserId })).toMatchObject({ kind: "incomplete" });
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("falha do cliente vira erro, nada gravado", async () => {
    const saveUserId = vi.fn();
    const r = await registerStudent(form, { send: async () => ({ ok: false, message: "fora do ar" }), saveUserId });
    expect(r).toEqual({ kind: "failed", message: "fora do ar" });
    expect(saveUserId).not.toHaveBeenCalled();
  });
});
