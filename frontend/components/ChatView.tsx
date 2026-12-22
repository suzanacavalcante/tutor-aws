// Tela principal, sem estado próprio: tudo chega por props (testável sem navegador).
// O texto do aluno e o `reply` do agente (não confiável, RNF-04/QA-17) entram só como filhos
// de React, que escapa tudo. Sem Markdown, sem HTML e sem `dangerouslySetInnerHTML`: não há como
// um link ou imagem externa ser carregado sozinho (AM-22).

import type { KeyboardEvent, RefObject } from "react";

import type { ChatMessage, ChatState } from "@/lib/chat-state";
import { isSubmitKey } from "@/lib/keyboard";
import { SUGGESTIONS } from "@/lib/suggestions";

import type { ProgressState } from "@/lib/progress-state";

import { ProgressPanel } from "./ProgressPanel";

const MAX_BADGES = 12;

export type MainView = "chat" | "panel";

export interface ChatViewProps {
  state: ChatState;
  draft: string;
  /** `false` até o `user_id` guardado ser lido do navegador. */
  ready: boolean;
  /** Só vale em tela estreita: lá o painel é uma aba; em tela larga os dois aparecem. */
  view: MainView;
  /** Progresso do aluno (study-api), com o cronograma; `loading` até a primeira resposta. */
  progress: ProgressState;
  composerRef?: RefObject<HTMLTextAreaElement | null>;
  logRef?: RefObject<HTMLDivElement | null>;
  onViewChange: (view: MainView) => void;
  onDraftChange: (value: string) => void;
  onSubmit: () => void;
  /** Atalho de início de conversa: envia a mensagem pronta. */
  onSend: (message: string) => void;
  onNewConversation: () => void;
  onLogout: () => void;
  onRetryProgress?: () => void;
}

export function ChatView(props: ChatViewProps) {
  const { state, draft, ready, view, progress, composerRef, logRef } = props;
  const canSend = ready && !state.pending && draft.trim() !== "";
  const empty = state.messages.length === 0;
  const greeting = state.userName !== "" ? `Olá, ${state.userName}!` : "Olá!";

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (isSubmitKey({ key: event.key, shiftKey: event.shiftKey, isComposing: event.nativeEvent.isComposing })) {
      event.preventDefault();
      if (canSend) props.onSubmit();
    }
  }

  return (
    <div className="app" data-view={view}>
      <header className="topbar">
        <h1 className="brand">Tutor AWS</h1>
        <div className="views" role="group" aria-label="Seção">
          <button type="button" aria-pressed={view === "chat"} onClick={() => props.onViewChange("chat")}>
            Conversa
          </button>
          <button type="button" aria-pressed={view === "panel"} onClick={() => props.onViewChange("panel")}>
            Painel
          </button>
        </div>
        <p className="who">
          {state.userName !== "" && <span className="who-name">{state.userName}</span>}
          <span className="who-code">
            Código <strong className="code">{state.userId}</strong>
          </span>
        </p>
        <button type="button" className="ghost" onClick={props.onLogout}>
          Sair
        </button>
      </header>

      <main className="workspace">
      <div className="side" role="region" aria-label="Painel do aluno" tabIndex={0}>
        <p className="notice-side">
          Anote seu código: <strong className="code">{state.userId}</strong>. Não há senha; se perder o código, não
          dá para recuperar seu progresso.
        </p>
        <ProgressPanel state={progress} onRetry={props.onRetryProgress} />
      </div>

      <section className="stage" aria-label="Conversa com o tutor">
        <div className="stage-bar">
          <h2>Conversa</h2>
          <button type="button" className="secondary" onClick={props.onNewConversation}>
            Nova conversa
          </button>
        </div>

        {state.createdUserId && (
          <p className="notice notice-strong" role="status">
            Cadastro feito. Anote seu código: <strong className="code">{state.createdUserId}</strong>. Não há login:
            se perder o código, não dá para recuperar seu progresso.
          </p>
        )}

        <div ref={logRef} className="log" role="log" aria-live="polite" aria-relevant="additions" aria-label="Mensagens" tabIndex={0}>
          {empty && (
            <div className="welcome">
              <h3>{greeting}</h3>
              <p>
                Sou o seu tutor para o exame AWS Certified Cloud Practitioner (CLF-C02). Peça uma explicação, uma
                questão para praticar ou tire uma dúvida.
              </p>
              <p className="hint">
                Seu código de aluno é <strong className="code">{state.userId}</strong>. Anote: sem senha, um código
                perdido não se recupera.
              </p>
            </div>
          )}
          <ul className="messages">
            {state.messages.map((message) => (
              <MessageItem key={message.id} message={message} />
            ))}
            {state.pending && (
              <li className="message tutor">
                <p className="who-label">Tutor</p>
                <p className="typing" role="status">
                  <span className="sr-only">O tutor está digitando</span>
                  <span className="dots" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </span>
                </p>
              </li>
            )}
          </ul>
        </div>

        {state.error && (
          <div className="error" role="alert">
            <p>{state.error}</p>
            <p className="error-hint">Sua mensagem continua no campo. Quando quiser, envie de novo.</p>
          </div>
        )}

        {empty && (
          <ul className="chips" aria-label="Sugestões para começar">
            {SUGGESTIONS.map((suggestion) => (
              <li key={suggestion.label}>
                <button
                  type="button"
                  className="chip"
                  disabled={!ready || state.pending}
                  onClick={() => props.onSend(suggestion.message)}
                >
                  {suggestion.label}
                </button>
              </li>
            ))}
          </ul>
        )}

        <form
          className="composer"
          onSubmit={(event) => {
            event.preventDefault();
            if (canSend) props.onSubmit();
          }}
        >
          <label htmlFor="message" className="sr-only">
            Sua mensagem
          </label>
          <textarea
            id="message"
            name="message"
            ref={composerRef}
            rows={2}
            value={draft}
            placeholder="Escreva sua mensagem. Enter envia, Shift+Enter quebra a linha."
            readOnly={state.pending}
            aria-busy={state.pending}
            onChange={(event) => props.onDraftChange(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <button type="submit" disabled={!canSend}>
            Enviar
          </button>
        </form>

        {state.threadId && <p className="thread">Conversa: {state.threadId}</p>}
      </section>
      </main>
    </div>
  );
}

function MessageItem({ message }: { message: ChatMessage }) {
  const mine = message.role === "user";
  const tools = [...new Set(message.tools)];
  return (
    <li className={mine ? "message mine" : "message tutor"}>
      <p className="who-label">{mine ? "Você" : "Tutor"}</p>
      <p className="text">{message.text}</p>
      {tools.length > 0 && (
        <details className="tools">
          <summary>Ferramentas usadas ({tools.length})</summary>
          <ul className="badges" aria-label="Ferramentas usadas">
            {tools.slice(0, MAX_BADGES).map((tool) => (
              <li key={tool} className="badge">
                {tool}
              </li>
            ))}
            {tools.length > MAX_BADGES && <li className="badge">+{tools.length - MAX_BADGES}</li>}
          </ul>
        </details>
      )}
    </li>
  );
}
