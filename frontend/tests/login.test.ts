import { describe, expect, it, vi } from "vitest";

import { enterWithCode, registerStudent } from "@/application/login";
import type { ChatClientResult } from "@/lib/client-results";
import type { UserCheck } from "@/lib/client-results";

import { THREAD_ID } from "./helpers";

describe("enterWithCode", () => {
  const found = async (): Promise<UserCheck> => ({ kind: "found" });

  it("código existente: grava e entra (D-55)", async () => {
    const saveUserId = vi.fn();
    const check = vi.fn(found);
    expect(await enterWithCode("  ana-1 ", { check, saveUserId, clearName: vi.fn() })).toEqual({ kind: "entered", userId: "ana-1" });
    expect(check).toHaveBeenCalledWith("ana-1");
    expect(saveUserId).toHaveBeenCalledWith("ana-1");
  });

  it.each(["", "   ", "a/b", "..", "a\\b"])("código %j inválido não chama a rede nem grava", async (code) => {
    const check = vi.fn(found);
    const saveUserId = vi.fn();
    expect(await enterWithCode(code, { check, saveUserId, clearName: vi.fn() })).toMatchObject({ kind: "invalid" });
    expect(check).not.toHaveBeenCalled();
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("código inexistente não grava", async () => {
    const saveUserId = vi.fn();
    expect(await enterWithCode("x", { check: async () => ({ kind: "not_found" }), saveUserId, clearName: vi.fn() })).toEqual({ kind: "not_found" });
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("falha na conferência não grava e mostra o motivo", async () => {
    const saveUserId = vi.fn();
    const r = await enterWithCode("x", { check: async () => ({ kind: "failed", message: "fora do ar" }), saveUserId, clearName: vi.fn() });
    expect(r).toEqual({ kind: "failed", message: "fora do ar" });
    expect(saveUserId).not.toHaveBeenCalled();
  });
});

describe("nome guardado", () => {
  it("entrar por código limpa o nome do aluno anterior", async () => {
    const clearName = vi.fn();
    await enterWithCode("conhecido-1", { check: async () => ({ kind: "found" }), saveUserId: vi.fn(), clearName });
    expect(clearName).toHaveBeenCalledTimes(1);
  });

  it("código inexistente ou inválido não mexe no nome", async () => {
    const clearName = vi.fn();
    await enterWithCode("x", { check: async () => ({ kind: "not_found" }), saveUserId: vi.fn(), clearName });
    await enterWithCode("a/b", { check: async () => ({ kind: "found" }), saveUserId: vi.fn(), clearName });
    expect(clearName).not.toHaveBeenCalled();
  });

  it("o cadastro grava o nome informado (já normalizado)", async () => {
    const saveName = vi.fn();
    const data = { thread_id: THREAD_ID, reply: "ok", tools_used: [], user_id: "ana-7" };
    await registerStudent(
      { name: "  Ana  ", level: "iniciante", examDate: "", goal: "" },
      { send: async () => ({ ok: true, data }), saveUserId: vi.fn(), saveName },
    );
    expect(saveName).toHaveBeenCalledWith("Ana");
  });

  it("cadastro que não se conclui não grava nome", async () => {
    const saveName = vi.fn();
    const data = { thread_id: THREAD_ID, reply: "qual nível?", tools_used: [] };
    await registerStudent(
      { name: "Ana", level: "iniciante", examDate: "", goal: "" },
      { send: async () => ({ ok: true, data }), saveUserId: vi.fn(), saveName },
    );
    expect(saveName).not.toHaveBeenCalled();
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
    expect(await registerStudent(form, { send, saveUserId, saveName: vi.fn() })).toEqual({ kind: "registered", userId: "ana-7" });
    const request = (send.mock.calls[0] as unknown as [{ message: string; user_id?: string; thread_id?: string }])[0];
    expect(request.user_id).toBeUndefined();
    expect(request.thread_id).toBeUndefined();
    expect(request.message).toContain("nome: Ana");
    expect(saveUserId).toHaveBeenCalledWith("ana-7");
  });

  it("formulário inválido não chama a rede", async () => {
    const send = vi.fn(async () => ok("x"));
    const r = await registerStudent({ ...form, name: "" }, { send, saveUserId: vi.fn(), saveName: vi.fn() });
    expect(r).toMatchObject({ kind: "invalid", errors: { name: expect.any(String) } });
    expect(send).not.toHaveBeenCalled();
  });

  it("resposta sem user_id: incompleto, nada gravado", async () => {
    const saveUserId = vi.fn();
    expect(await registerStudent(form, { send: async () => ok(), saveUserId, saveName: vi.fn() })).toEqual({ kind: "incomplete", reply: "Pronto" });
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("user_id devolvido inválido não é gravado", async () => {
    const saveUserId = vi.fn();
    expect(await registerStudent(form, { send: async () => ok("a/b"), saveUserId, saveName: vi.fn() })).toMatchObject({ kind: "incomplete" });
    expect(saveUserId).not.toHaveBeenCalled();
  });

  it("falha do cliente vira erro, nada gravado", async () => {
    const saveUserId = vi.fn();
    const r = await registerStudent(form, { send: async () => ({ ok: false, message: "fora do ar" }), saveUserId, saveName: vi.fn() });
    expect(r).toEqual({ kind: "failed", message: "fora do ar" });
    expect(saveUserId).not.toHaveBeenCalled();
  });
});
