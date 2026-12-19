// Parte visual do chat, sem estado próprio: tudo chega por props (testável sem navegador).
// O texto do aluno e o `reply` do agente (não confiável, RNF-04/QA-17) entram só como filhos
// de React, que escapa tudo. Sem Markdown, sem HTML e sem `dangerouslySetInnerHTML`: não há como
// um link ou imagem externa ser carregado sozinho (AM-22).

import type { KeyboardEvent, RefObject } from "react";

import { isSubmitKey } from "@/lib/keyboard";
import type { ChatMessage, ChatState } from "@/lib/chat-state";

const MAX_BADGES = 12;

export interface ChatViewProps {
  state: ChatState;
  draft: string;
  /** `false` até o `user_id` guardado ser lido do navegador. */
  ready: boolean;
  composerRef?: RefObject<HTMLTextAreaElement | null>;
  logRef?: RefObject<HTMLDivElement | null>;
  onDraftChange: (value: string) => void;
  onUserIdChange: (value: string) => void;
  onSubmit: () => void;
  onNewConversation: () => void;
  onLogout: () => void;
}

export function ChatView(props: ChatViewProps) {
  const { state, draft, ready, composerRef, logRef } = props;
  const canSend = ready && !state.pending && draft.trim() !== "";

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (isSubmitKey({ key: event.key, shiftKey: event.shiftKey, isComposing: event.nativeEvent.isComposing })) {
      event.preventDefault();
      if (canSend) props.onSubmit();
    }
  }

  return (
    <div className="chat">
      <header className="chat-header">
        <h1>Tutor AWS</h1>
        <button type="button" className="secondary" onClick={props.onNewConversation}>
          Nova conversa
        </button>
        <button type="button" className="secondary" onClick={props.onLogout}>
          Sair
        </button>
      </header>

      <section className="student" aria-labelledby="student-title">
        <h2 id="student-title" className="sr-only">
          Código do aluno
        </h2>
        <label htmlFor="user-id">Código do aluno</label>
        <input
          id="user-id"
          name="user_id"
          type="text"
          autoComplete="off"
          autoCapitalize="off"
          spellCheck={false}
          maxLength={128}
          value={state.userId}
          disabled={!ready}
          // trocar de aluno com um turno em andamento misturaria a resposta com o aluno novo
          readOnly={state.pending}
          aria-describedby="user-id-hint"
          placeholder="Deixe vazio para se cadastrar"
          onChange={(event) => props.onUserIdChange(event.target.value)}
        />
        <p id="user-id-hint" className="hint">
          {state.userId.trim() === ""
            ? "Sem código, o tutor vai cadastrar você na conversa e mostrar seu código aqui."
            : "Você pode trocar o código para voltar a outro aluno."}
        </p>
        {state.userId.trim() !== "" && (
          <p className={state.createdUserId ? "notice notice-strong" : "notice"} role={state.createdUserId ? "status" : undefined}>
            {state.createdUserId ? "Cadastro feito. " : ""}
            Anote seu código: <strong className="code">{state.userId}</strong>. Não há login: se perder o código,
            não dá para recuperar seu progresso.
          </p>
        )}
      </section>

      <div className="log-wrap">
        <div ref={logRef} className="log" role="log" aria-live="polite" aria-relevant="additions" aria-label="Conversa" tabIndex={0}>
          {state.messages.length === 0 && (
            <p className="empty">Escreva uma mensagem para começar. Por exemplo: &quot;Quero uma questão de segurança&quot;.</p>
          )}
          <ul className="messages">
            {state.messages.map((message) => (
              <MessageItem key={message.id} message={message} />
            ))}
          </ul>
          
        </div>
      </div>

      <div className="status-area">
        {state.pending && (
          <p className="typing" role="status">
            Tutor digitando<span className="dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span>
          </p>
        )}
        {state.error && (
          <p className="error" role="alert">
            {state.error}
          </p>
        )}
      </div>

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
    </div>
  );
}

function MessageItem({ message }: { message: ChatMessage }) {
  const mine = message.role === "user";
  const tools = [...new Set(message.tools)];
  return (
    <li className={mine ? "message mine" : "message tutor"}>
      <span className="sr-only">{mine ? "Você: " : "Tutor: "}</span>
      <p className="text">{message.text}</p>
      {tools.length > 0 && (
        <ul className="badges" aria-label="Ferramentas usadas">
          {tools.slice(0, MAX_BADGES).map((tool) => (
            <li key={tool} className="badge">
              {tool}
            </li>
          ))}
          {tools.length > MAX_BADGES && <li className="badge">+{tools.length - MAX_BADGES}</li>}
        </ul>
      )}
    </li>
  );
}
