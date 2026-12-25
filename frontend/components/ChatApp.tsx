"use client";

// Contêiner do chat: liga o estado puro (`lib/chat-state`) ao navegador (fetch, localStorage, foco).

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useReducer, useRef, useState, useSyncExternalStore } from "react";

import { loadProgress } from "@/application/load-progress";
import { sendMessage } from "@/application/send-message";
import { fetchProgress } from "@/infrastructure/progress-client";
import { sendChat } from "@/infrastructure/chat-client";
import { browserUserStorage } from "@/infrastructure/user-storage";
import type { ProgressState } from "@/lib/progress-state";
import { createSingleFlight } from "@/lib/single-flight";
import { chatReducer, initialChatState } from "@/lib/chat-state";

import { ChatView, type MainView } from "./ChatView";

const subscribeNever = () => () => {};

export function ChatApp() {
  const [state, dispatch] = useReducer(chatReducer, "", initialChatState);
  const router = useRouter();
  const [draft, setDraft] = useState("");
  const [view, setView] = useState<MainView>("chat");
  const [progress, setProgress] = useState<ProgressState>({ status: "loading" });
  const [progressRefresh, setProgressRefresh] = useState(0);
  // `false` no HTML do servidor e na hidratação, `true` depois; evita setState dentro de efeito
  const ready = useSyncExternalStore(subscribeNever, () => true, () => false);
  // trava síncrona contra dois envios no mesmo tick (o `pending` do estado só muda no próximo render)
  const flight = useRef(createSingleFlight()).current;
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
    else {
      dispatch({ type: "user_id_changed", value: stored });
      dispatch({ type: "name_loaded", value: browserUserStorage.loadName() });
    }
  }, [ready, router]);

  // O cronograma depende do progresso, que muda a cada resposta do tutor: recarrega depois de cada
  // resposta (não a cada tecla) e mantém o plano anterior na tela enquanto busca o novo.
  const replies = state.messages.filter((message) => message.role === "assistant").length;
  const { userId } = state;
  useEffect(() => {
    if (!ready || userId === "") return;
    let current = true;
    void loadProgress(userId, { fetchProgress }).then((next) => {
      if (current) setProgress(next);
    });
    return () => {
      current = false;
    };
  }, [ready, userId, replies, progressRefresh]);

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [state.messages.length, state.pending]);

  // `text` vem dos atalhos; sem ele vale o que está no campo
  const doSubmit = useCallback(async (text?: string) => {
    if (state.pending) return;
    const mine = generation.current;
    const outcome = await sendMessage(
      { draft: text ?? draft, userId: state.userId, threadId: state.threadId },
      {
        dispatch,
        send: sendChat,
        saveUserId: browserUserStorage.save,
        isCurrent: () => generation.current === mine,
      },
    );
    if (outcome === "stale") return;
    if (outcome === "delivered" && text === undefined) setDraft("");
    // atalho que falhou: a mensagem pronta volta ao campo, como a dica de erro promete
    if (outcome === "failed" && text !== undefined) setDraft(text);
    composerRef.current?.focus();
  }, [draft, state.pending, state.threadId, state.userId]);

  const submit = (text?: string) => flight(() => doSubmit(text));

  const newConversation = useCallback(() => {
    generation.current += 1;
    dispatch({ type: "new_conversation" });
    setDraft("");
    composerRef.current?.focus();
  }, []);

  const logout = useCallback(() => {
    generation.current += 1;
    browserUserStorage.save("");
    browserUserStorage.saveName("");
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
      view={view}
      progress={progress}
      onRetryProgress={() => {
        setProgress({ status: "loading" });
        setProgressRefresh((n) => n + 1);
      }}
      onViewChange={setView}
      onSend={(message) => {
        setView("chat");
        void submit(message);
      }}
      onSubmit={() => void submit()}
      onNewConversation={newConversation}
      onLogout={logout}
    />
  );
}
