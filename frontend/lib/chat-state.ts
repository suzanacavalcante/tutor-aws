// Estado da conversa como função pura: o componente só despacha eventos (D-38, camada `domain`).

import type { ChatResponse } from "./types";

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  tools: string[];
}

export interface ChatState {
  messages: ChatMessage[];
  threadId: string | null;
  userId: string;
  /** Nome para exibir (vem do cadastro neste navegador); vazio se desconhecido. */
  userName: string;
  /** `user_id` que o cadastro acabou de criar: ativa o destaque "anote seu código" (D-55). */
  createdUserId: string | null;
  pending: boolean;
  error: string | null;
  nextId: number;
}

export type ChatAction =
  | { type: "user_id_changed"; value: string }
  | { type: "name_loaded"; value: string }
  | { type: "send"; text: string }
  | { type: "reply"; response: ChatResponse }
  | { type: "failure"; message: string }
  | { type: "new_conversation" };

export function initialChatState(userId: string): ChatState {
  return { messages: [], threadId: null, userId, userName: "", createdUserId: null, pending: false, error: null, nextId: 1 };
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "user_id_changed":
      if (action.value === state.userId) return state;
      return { ...state, userId: action.value, threadId: null, createdUserId: null };

    case "name_loaded":
      return { ...state, userName: action.value };

    case "send": {
      const text = action.text.trim();
      if (state.pending || text === "") return state;
      const message: ChatMessage = { id: state.nextId, role: "user", text, tools: [] };
      return { ...state, messages: [...state.messages, message], pending: true, error: null, nextId: state.nextId + 1 };
    }

    case "reply": {
      // sem pergunta em aberto = a conversa foi reiniciada enquanto a resposta vinha
      if (!state.pending) return state;
      const message: ChatMessage = {
        id: state.nextId,
        role: "assistant",
        text: action.response.reply,
        tools: action.response.tools_used,
      };
      const returned = action.response.user_id;
      const created = returned !== undefined && returned !== state.userId ? returned : null;
      return {
        ...state,
        messages: [...state.messages, message],
        threadId: action.response.thread_id,
        userId: returned ?? state.userId,
        createdUserId: created ?? state.createdUserId,
        pending: false,
        nextId: state.nextId + 1,
      };
    }

    case "failure": {
      if (!state.pending) return state;
      // a pergunta não foi respondida: sai da lista e o texto continua no campo para reenviar
      const last = state.messages.at(-1);
      const messages = last?.role === "user" ? state.messages.slice(0, -1) : state.messages;
      return { ...state, messages, pending: false, error: action.message };
    }

    case "new_conversation":
      return { ...state, messages: [], threadId: null, createdUserId: null, pending: false, error: null };
  }
}
