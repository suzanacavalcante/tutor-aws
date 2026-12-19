import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { ChatView, type ChatViewProps } from "@/components/ChatView";
import { initialChatState, type ChatState } from "@/lib/chat-state";

import { THREAD_ID } from "./helpers";

function render(state: Partial<ChatState> = {}, props: Partial<ChatViewProps> = {}) {
  return renderToStaticMarkup(
    <ChatView
      state={{ ...initialChatState(""), ...state }}
      draft=""
      ready
      onDraftChange={vi.fn()}
      onUserIdChange={vi.fn()}
      onSubmit={vi.fn()}
      onNewConversation={vi.fn()}
      onLogout={vi.fn()}
      {...props}
    />,
  );
}

const msg = (id: number, role: "user" | "assistant", text: string, tools: string[] = []) => ({ id, role, text, tools });

describe("ChatView", () => {
  it("texto do agente e do aluno é escapado: sem HTML, imagem nem link carregados", () => {
    const evil = '<img src="https://evil.test/x.png" onerror="alert(1)"><script>alert(1)</script>[x](https://evil.test)';
    const html = render({ messages: [msg(1, "assistant", evil), msg(2, "user", evil)] });
    expect(html).not.toContain("<img");
    expect(html).not.toContain("<script");
    expect(html).not.toContain("<a ");
    expect(html).toContain("&lt;img");
    expect(html).toContain("[x](https://evil.test)");
  });

  it("badges de tools_used por resposta, sem repetir", () => {
    const html = render({ messages: [msg(1, "assistant", "ok", ["get_next_question", "get_next_question", "submit_answer"])] });
    expect(html.match(/class="badge"/g)).toHaveLength(2);
    expect(html).toContain("get_next_question");
    expect(html).toContain('aria-label="Ferramentas usadas"');
  });

  it("nome de tool malicioso também é escapado", () => {
    const html = render({ messages: [msg(1, "assistant", "ok", ["<b>x</b>"])] });
    expect(html).not.toContain("<b>");
  });

  it("limita a quantidade de badges", () => {
    const tools = Array.from({ length: 30 }, (_, i) => `t${i}`);
    const html = render({ messages: [msg(1, "assistant", "ok", tools)] });
    expect(html.match(/class="badge"/g)).toHaveLength(13);
    expect(html).toContain("+18");
  });

  it("o log é uma região aria-live educada", () => {
    const html = render();
    expect(html).toMatch(/role="log"[^>]*aria-live="polite"/);
  });

  it("mostra 'digitando' com role=status só enquanto aguarda", () => {
    expect(render({ pending: false })).not.toContain("digitando");
    const html = render({ pending: true });
    expect(html).toMatch(/role="status"[^>]*>Tutor digitando/);
  });

  it("erro aparece com role=alert", () => {
    const html = render({ error: "O tutor está fora do ar." });
    expect(html).toMatch(/role="alert"[^>]*>O tutor está fora do ar\./);
    expect(render()).not.toContain('role="alert"');
  });

  it("campo de user_id é rotulado e editável", () => {
    const html = render({ userId: "ana-1" });
    expect(html).toContain('<label for="user-id">');
    expect(html).toMatch(/<input[^>]*id="user-id"[^>]*value="ana-1"/);
    expect(html).not.toMatch(/<input[^>]*id="user-id"[^>]*(readonly|disabled)/i);
  });

  it("campo de código fica somente leitura enquanto aguarda a resposta", () => {
    expect(render({ userId: "a", pending: true })).toMatch(/<input[^>]*id="user-id"[^>]*readOnly=""/);
    expect(render({ userId: "a", pending: false })).not.toMatch(/<input[^>]*id="user-id"[^>]*readOnly/);
  });

  it("user_id vindo do estado entra como valor escapado", () => {
    const html = render({ userId: '"><script>x</script>' });
    expect(html).not.toContain("<script");
  });

  it("sem user_id explica o cadastro e não mostra o aviso de código", () => {
    const html = render();
    expect(html).toContain("cadastrar");
    expect(html).not.toContain("Anote seu código");
  });

  it("com user_id mostra o aviso 'anote seu código' (D-55)", () => {
    const html = render({ userId: "ana-1" });
    expect(html).toContain("Anote seu código");
    expect(html).toContain("não dá para recuperar");
  });

  it("logo após o cadastro o aviso é destacado e anunciado", () => {
    const html = render({ userId: "ana-1", createdUserId: "ana-1" });
    expect(html).toContain("Cadastro feito.");
    expect(html).toContain('role="status"');
  });

  it("mostra o thread_id depois da primeira resposta", () => {
    expect(render()).not.toContain("Conversa:");
    expect(render({ threadId: THREAD_ID })).toContain(THREAD_ID);
  });

  it("botão Enviar desabilitado sem texto ou aguardando", () => {
    expect(render()).toMatch(/<button type="submit" disabled/);
    expect(render({}, { draft: "oi" })).not.toMatch(/<button type="submit" disabled/);
    expect(render({ pending: true }, { draft: "oi" })).toMatch(/<button type="submit" disabled/);
  });

  it("tem o botão Nova conversa e o campo de mensagem rotulado", () => {
    const html = render();
    expect(html).toContain("Nova conversa");
    expect(html).toContain("Sair");
    expect(html).toContain('<label for="message"');
  });
});
