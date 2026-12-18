"use client";

// Contêiner do chat: liga o estado puro (`lib/chat-state`) ao navegador (fetch, localStorage, foco).

import { useCallback, useEffect, useReducer, useRef, useState, useSyncExternalStore } from "react";

import { sendChat } from "@/infrastructure/chat-client";
import { browserUserStorage } from "@/infrastructure/user-storage";
import { chatReducer, initialChatState } from "@/lib/chat-state";
import { parseChatRequest } from "@/lib/validation";

import { ChatView } from "./ChatView";

const subscribeNever = () => () => {};

export function ChatApp() {
  const [state, dispatch] = useReducer(chatReducer, "", initialChatState);
  const [draft, setDraft] = useState("");
  // `false` no HTML do servidor e na hidratação, `true` depois; evita setState dentro de efeito
  const ready = useSyncExternalStore(subscribeNever, () => true, () => false);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  // a resposta de uma conversa já reiniciada não pode cair na nova
  const generation = useRef(0);

  // `localStorage` só existe no navegador: lido depois da hidratação, para o HTML do servidor bater
  useEffect(() => {
    if (!ready) return;
    const stored = browserUserStorage.load();
    if (stored !== "") dispatch({ type: "user_id_changed", value: stored });
  }, [ready]);

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [state.messages.length, state.pending]);

  const submit = useCallback(async () => {
    if (state.pending) return;
    const userId = state.userId.trim();
    const request = parseChatRequest({
      message: draft,
      ...(userId !== "" && { user_id: userId }),
      ...(state.threadId !== null && { thread_id: state.threadId }),
    });
    if (!request.ok) {
      dispatch({ type: "send", text: draft });
      dispatch({ type: "failure", message: request.detail });
      return;
    }

    const mine = generation.current;
    dispatch({ type: "send", text: request.value.message });
    const result = await sendChat(request.value);
    if (generation.current !== mine) return;

    if (result.ok) {
      dispatch({ type: "reply", response: result.data });
      // cadastro: o código criado pelo tutor passa a valer também depois de recarregar a página (D-01)
      if (result.data.user_id) browserUserStorage.save(result.data.user_id);
      setDraft("");
    } else {
      dispatch({ type: "failure", message: result.message });
    }
    composerRef.current?.focus();
  }, [draft, state.pending, state.threadId, state.userId]);

  const newConversation = useCallback(() => {
    generation.current += 1;
    dispatch({ type: "new_conversation" });
    setDraft("");
    composerRef.current?.focus();
  }, []);

  return (
    <ChatView
      state={state}
      draft={draft}
      ready={ready}
      composerRef={composerRef}
      logRef={logRef}
      onDraftChange={setDraft}
      onUserIdChange={(value) => {
        browserUserStorage.save(value);
        dispatch({ type: "user_id_changed", value });
      }}
      onSubmit={() => void submit()}
      onNewConversation={newConversation}
    />
  );
}
