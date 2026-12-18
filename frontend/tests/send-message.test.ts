import { describe, expect, it, vi } from "vitest";

import { sendMessage, type SendMessageDeps } from "@/application/send-message";
import type { ChatAction } from "@/lib/chat-state";

import { THREAD_ID } from "./helpers";

const data = { thread_id: THREAD_ID, reply: "oi", tools_used: [] as string[] };

function setup(over: Partial<SendMessageDeps> = {}) {
  const actions: ChatAction[] = [];
  const deps: SendMessageDeps = {
    dispatch: (a) => void actions.push(a),
    send: vi.fn(async () => ({ ok: true as const, data })),
    saveUserId: vi.fn(),
    isCurrent: () => true,
    ...over,
  };
  return { actions, deps };
}

const input = { draft: " olá ", userId: "", threadId: null };

describe("sendMessage", () => {
  it("modo cadastro: sem user_id nem thread_id no pedido", async () => {
    const { deps, actions } = setup();
    expect(await sendMessage(input, deps)).toBe("delivered");
    expect(deps.send).toHaveBeenCalledWith({ message: "olá" });
    expect(actions.map((a) => a.type)).toEqual(["send", "reply"]);
  });

  it("envia user_id e thread_id quando existem", async () => {
    const { deps } = setup();
    await sendMessage({ draft: "x", userId: " ana ", threadId: THREAD_ID }, deps);
    expect(deps.send).toHaveBeenCalledWith({ message: "x", user_id: "ana", thread_id: THREAD_ID });
  });

  it("grava o user_id devolvido no cadastro (D-01)", async () => {
    const { deps } = setup({ send: async () => ({ ok: true, data: { ...data, user_id: "ana-1" } }) });
    await sendMessage(input, deps);
    expect(deps.saveUserId).toHaveBeenCalledWith("ana-1");
  });

  it("não grava nada quando a resposta não traz user_id", async () => {
    const { deps } = setup();
    await sendMessage(input, deps);
    expect(deps.saveUserId).not.toHaveBeenCalled();
  });

  it("resposta tardia (conversa reiniciada) é ignorada e não grava", async () => {
    const { deps, actions } = setup({
      isCurrent: () => false,
      send: async () => ({ ok: true, data: { ...data, user_id: "ana-1" } }),
    });
    expect(await sendMessage(input, deps)).toBe("stale");
    expect(actions.map((a) => a.type)).toEqual(["send"]);
    expect(deps.saveUserId).not.toHaveBeenCalled();
  });

  it("erro tardio também é ignorado", async () => {
    const { deps, actions } = setup({ isCurrent: () => false, send: async () => ({ ok: false, message: "x" }) });
    expect(await sendMessage(input, deps)).toBe("stale");
    expect(actions.map((a) => a.type)).toEqual(["send"]);
  });

  it("falha do cliente vira evento de falha", async () => {
    const { deps, actions } = setup({ send: async () => ({ ok: false, message: "fora do ar" }) });
    expect(await sendMessage(input, deps)).toBe("failed");
    expect(actions.at(-1)).toEqual({ type: "failure", message: "fora do ar" });
  });

  it("pedido inválido não chama a rede e mostra o motivo", async () => {
    const { deps, actions } = setup();
    expect(await sendMessage({ draft: "x", userId: "a/b", threadId: null }, deps)).toBe("failed");
    expect(deps.send).not.toHaveBeenCalled();
    expect(actions.map((a) => a.type)).toEqual(["send", "failure"]);
  });
});
