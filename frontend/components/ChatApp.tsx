"use client";

// Contêiner do chat: liga o estado puro (`lib/chat-state`) ao navegador (fetch, localStorage, foco).

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useReducer, useRef, useState, useSyncExternalStore } from "react";

import { sendMessage } from "@/application/send-message";
import { sendChat } from "@/infrastructure/chat-client";
import { browserUserStorage } from "@/infrastructure/user-storage";
import { chatReducer, initialChatState } from "@/lib/chat-state";

import { ChatView } from "./ChatView";

const subscribeNever = () => () => {};

export function ChatApp() {
  const [state, dispatch] = useReducer(chatReducer, "", initialChatState);
  const router = useRouter();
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
    // sem código guardado, quem manda é a tela de entrada
    if (stored === "") router.replace("/login");
    else dispatch({ type: "user_id_changed", value: stored });
  }, [ready, router]);

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [state.messages.length, state.pending]);

  const submit = useCallback(async () => {
    if (state.pending) return;
    const mine = generation.current;
    const outcome = await sendMessage(
      { draft, userId: state.userId, threadId: state.threadId },
      {
        dispatch,
        send: sendChat,
        saveUserId: browserUserStorage.save,
        isCurrent: () => generation.current === mine,
      },
    );
    if (outcome === "stale") return;
    if (outcome === "delivered") setDraft("");
    composerRef.current?.focus();
  }, [draft, state.pending, state.threadId, state.userId]);

  const newConversation = useCallback(() => {
    generation.current += 1;
    dispatch({ type: "new_conversation" });
    setDraft("");
    composerRef.current?.focus();
  }, []);

  const logout = useCallback(() => {
    generation.current += 1;
    browserUserStorage.save("");
    router.replace("/login");
  }, [router]);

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
      onLogout={logout}
    />
  );
}
