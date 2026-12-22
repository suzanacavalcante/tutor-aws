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
      view="chat"
      plan={{ status: "loading" }}
      onViewChange={vi.fn()}
      onSend={vi.fn()}
      onDraftChange={vi.fn()}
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
    expect(html).toMatch(/role="status"/);
    expect(html).toContain("O tutor está digitando");
  });

  it("erro aparece com role=alert e avisa que o texto continua no campo", () => {
    const html = render({ error: "O tutor está fora do ar." });
    expect(html).toMatch(/role="alert"[^>]*><p>O tutor está fora do ar\./);
    expect(html).toContain("continua no campo");
    expect(render()).not.toContain('role="alert"');
  });

  it("o código do aluno aparece no cabeçalho, sem campo editável (a troca é pelo login)", () => {
    const html = render({ userId: "ana-1", userName: "Ana" });
    expect(html).toContain("ana-1");
    expect(html).toContain("Ana");
    expect(html).not.toContain('id="user-id"');
  });

  it("campo de mensagem fica somente leitura enquanto aguarda", () => {
    expect(render({ pending: true })).toMatch(/<textarea[^>]*id="message"[^>]*readOnly=""/);
    expect(render({ pending: false })).not.toMatch(/<textarea[^>]*readOnly/);
  });

  it("user_id e nome vindos do estado entram escapados", () => {
    const html = render({ userId: '"><script>x</script>', userName: "<img src=x>" });
    expect(html).not.toContain("<script");
    expect(html).not.toContain("<img");
  });

  it("o aviso 'anote seu código' fica no painel e na tela de boas-vindas", () => {
    const html = render({ userId: "ana-1" });
    expect(html.match(/Anote/g)?.length).toBeGreaterThanOrEqual(2);
    expect(html).toContain("não dá para recuperar");
  });

  it("boas-vindas com o nome, ou sem ele", () => {
    expect(render({ userName: "Ana" })).toContain("Olá, Ana!");
    expect(render()).toContain("Olá!");
    expect(render({ messages: [msg(1, "user", "oi")] })).not.toContain("Sou o seu tutor");
  });

  it("chips de início aparecem só antes da primeira mensagem", () => {
    const html = render();
    expect(html).toContain("Explique um serviço");
    expect(html).toContain("Me dê uma questão");
    expect(render({ messages: [msg(1, "user", "oi")] })).not.toContain('class="chip"');
  });

  it("chips ficam desabilitados enquanto aguarda", () => {
    expect(render({ pending: true })).toMatch(/<button type="button" class="chip" disabled/);
  });

  it("painel lateral com os quatro blocos e estado vazio honesto, sem números inventados", () => {
    const html = render();
    for (const title of ["Acerto por domínio", "Questões e sequência", "Dias até a prova", "Cronograma de estudo"]) {
      expect(html).toContain(title);
    }
    expect(html).toContain("Ainda não aparece aqui");
    expect(html).not.toMatch(/\d+\s*%/);
  });

  it("aba Painel só marca aria-pressed conforme a visão", () => {
    expect(render({}, { view: "chat" })).toMatch(/aria-pressed="true"[^>]*>Conversa/);
    expect(render({}, { view: "panel" })).toMatch(/aria-pressed="true"[^>]*>Painel/);
    expect(render({}, { view: "panel" })).toContain('data-view="panel"');
  });

  it("ferramentas ficam recolhidas em um details", () => {
    expect(render({ messages: [msg(1, "assistant", "ok", ["a"])] })).toContain("<details");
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

  it("ferramentas ficam recolhidas: o details não renderiza aberto", () => {
    const html = render({ messages: [msg(1, "assistant", "ok", ["a"])] });
    expect(html).toMatch(/<details class="tools">/);
    expect(html).not.toMatch(/<details[^>]*\sopen/);
  });

  it("painel sem dados mostra só o estado vazio, sem nenhum dígito", () => {
    const panel = render().match(/<div class="side"[\s\S]*?<section/)?.[0] ?? "";
    expect(panel).toContain("Cronograma de estudo");
    const text = panel.replace(/<[^>]+>/g, " ").replace(/ana-\d+|#\d+/g, "");
    expect(text).not.toMatch(/\d/);
  });

  it("há um único <main>, com o painel e a conversa dentro dele como regiões (não aside)", () => {
    const html = render();
    expect(html.match(/<main/g)).toHaveLength(1);
    expect(html).not.toContain("<aside");
    const main = html.slice(html.indexOf("<main"), html.indexOf("</main>"));
    expect(main).toContain('aria-label="Painel do aluno"');
    expect(main).toContain('aria-label="Conversa com o tutor"');
    expect(html.indexOf("</header>")).toBeLessThan(html.indexOf("<main"));
  });
});
