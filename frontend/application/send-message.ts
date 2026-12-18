// Caso de uso "enviar mensagem" (D-38): valida, despacha os eventos de estado e grava o `user_id`
// criado no cadastro. Sem React nem DOM: as dependências entram por parâmetro e dá para testar.

import type { ChatClientResult } from "@/infrastructure/chat-client";
import type { ChatAction } from "@/lib/chat-state";
import type { ChatRequest } from "@/lib/types";
import { parseChatRequest } from "@/lib/validation";

export interface SendMessageDeps {
  dispatch: (action: ChatAction) => void;
  send: (request: ChatRequest) => Promise<ChatClientResult>;
  saveUserId: (userId: string) => void;
  /** `false` quando a conversa foi reiniciada depois do envio: a resposta não deve entrar na nova. */
  isCurrent: () => boolean;
}

export interface SendMessageInput {
  draft: string;
  userId: string;
  threadId: string | null;
}

/** `delivered`: o texto pode sair do campo; `failed`: fica para reenviar; `stale`: ignorada. */
export type SendOutcome = "delivered" | "failed" | "stale";

export async function sendMessage(input: SendMessageInput, deps: SendMessageDeps): Promise<SendOutcome> {
  const userId = input.userId.trim();
  const request = parseChatRequest({
    message: input.draft,
    ...(userId !== "" && { user_id: userId }),
    ...(input.threadId !== null && { thread_id: input.threadId }),
  });
  if (!request.ok) {
    deps.dispatch({ type: "send", text: input.draft });
    deps.dispatch({ type: "failure", message: request.detail });
    return "failed";
  }

  deps.dispatch({ type: "send", text: request.value.message });
  const result = await deps.send(request.value);
  if (!deps.isCurrent()) return "stale";

  if (!result.ok) {
    deps.dispatch({ type: "failure", message: result.message });
    return "failed";
  }
  deps.dispatch({ type: "reply", response: result.data });
  // cadastro: o código criado passa a valer também depois de recarregar a página (D-01)
  if (result.data.user_id) deps.saveUserId(result.data.user_id);
  return "delivered";
}
