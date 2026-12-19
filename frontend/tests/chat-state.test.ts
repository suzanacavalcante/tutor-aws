import { describe, expect, it } from "vitest";

import { chatReducer, initialChatState, type ChatState } from "@/lib/chat-state";

import { THREAD_ID } from "./helpers";

const reply = { thread_id: THREAD_ID, reply: "Olá!", tools_used: ["get_next_question"] };

function after(state: ChatState, ...actions: Parameters<typeof chatReducer>[1][]): ChatState {
  return actions.reduce(chatReducer, state);
}

describe("chatReducer", () => {
  it("send adiciona a mensagem do aluno e marca pendente", () => {
    const state = after(initialChatState(""), { type: "send", text: "oi" });
    expect(state.pending).toBe(true);
    expect(state.messages).toMatchObject([{ role: "user", text: "oi", tools: [] }]);
    expect(state.error).toBeNull();
  });

  it("ignora um segundo envio enquanto aguarda", () => {
    const state = after(initialChatState(""), { type: "send", text: "oi" }, { type: "send", text: "de novo" });
    expect(state.messages).toHaveLength(1);
  });

  it("ignora texto vazio", () => {
    const state = after(initialChatState(""), { type: "send", text: "   " });
    expect(state.pending).toBe(false);
    expect(state.messages).toHaveLength(0);
  });

  it("reply guarda o thread_id, as tools e encerra a espera", () => {
    const state = after(initialChatState("aluno-1"), { type: "send", text: "oi" }, { type: "reply", response: reply });
    expect(state.pending).toBe(false);
    expect(state.threadId).toBe(THREAD_ID);
    expect(state.messages[1]).toMatchObject({ role: "assistant", text: "Olá!", tools: ["get_next_question"] });
    expect(state.userId).toBe("aluno-1");
    expect(state.createdUserId).toBeNull();
  });

  it("no cadastro, o user_id devolvido vai para o campo e é destacado (D-01)", () => {
    const state = after(
      initialChatState(""),
      { type: "send", text: "quero me cadastrar" },
      { type: "reply", response: { ...reply, user_id: "ana-7" } },
    );
    expect(state.userId).toBe("ana-7");
    expect(state.createdUserId).toBe("ana-7");
  });

  it("user_id devolvido que já era o do campo não conta como novo cadastro", () => {
    const state = after(
      initialChatState("ana-7"),
      { type: "send", text: "oi" },
      { type: "reply", response: { ...reply, user_id: "ana-7" } },
    );
    expect(state.createdUserId).toBeNull();
  });

  it("failure tira a mensagem não entregue e mostra o erro", () => {
    const state = after(initialChatState(""), { type: "send", text: "oi" }, { type: "failure", message: "fora do ar" });
    expect(state.pending).toBe(false);
    expect(state.messages).toHaveLength(0);
    expect(state.error).toBe("fora do ar");
  });

  it("um novo envio limpa o erro anterior", () => {
    const state = after(
      initialChatState(""),
      { type: "send", text: "oi" },
      { type: "failure", message: "x" },
      { type: "send", text: "oi" },
    );
    expect(state.error).toBeNull();
  });

  it("mudar o user_id encerra o thread (o thread pertence ao aluno)", () => {
    const base = after(initialChatState("a"), { type: "send", text: "oi" }, { type: "reply", response: reply });
    expect(base.threadId).toBe(THREAD_ID);
    expect(after(base, { type: "user_id_changed", value: "b" }).threadId).toBeNull();
    expect(after(base, { type: "user_id_changed", value: "a" }).threadId).toBe(THREAD_ID);
  });

  it("nova conversa zera mensagens, thread e erro, mas mantém o user_id", () => {
    const base = after(initialChatState("a"), { type: "send", text: "oi" }, { type: "reply", response: reply });
    const state = after(base, { type: "new_conversation" });
    expect(state).toMatchObject({ messages: [], threadId: null, error: null, pending: false, userId: "a" });
  });

  it("resposta que chega depois de 'nova conversa' é descartada", () => {
    const state = after(
      initialChatState("a"),
      { type: "send", text: "oi" },
      { type: "new_conversation" },
      { type: "reply", response: reply },
    );
    expect(state.messages).toHaveLength(0);
    expect(state.threadId).toBeNull();
  });

  it("ids das mensagens são únicos", () => {
    const state = after(
      initialChatState(""),
      { type: "send", text: "1" },
      { type: "reply", response: reply },
      { type: "send", text: "2" },
    );
    expect(new Set(state.messages.map((m) => m.id)).size).toBe(3);
  });
});

describe("name_loaded", () => {
  it("guarda o nome e a nova conversa o mantém", () => {
    const s = after(initialChatState("a"), { type: "name_loaded", value: "Ana" }, { type: "new_conversation" });
    expect(s.userName).toBe("Ana");
  });
});
