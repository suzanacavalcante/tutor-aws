import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { LoginView, type LoginViewProps } from "@/components/LoginView";

function render(props: Partial<LoginViewProps> = {}) {
  return renderToStaticMarkup(
    <LoginView
      mode="signup"
      ready
      pending={false}
      code=""
      codeError={null}
      form={{ name: "", level: "", examDate: "", goal: "" }}
      errors={{}}
      formError={null}
      tutorReply={null}
      onModeChange={vi.fn()}
      onCodeChange={vi.fn()}
      onFormChange={vi.fn()}
      onEnter={vi.fn()}
      onRegister={vi.fn()}
      {...props}
    />,
  );
}

describe("LoginView", () => {
  it("duas entradas, indicadas com aria-pressed", () => {
    const html = render();
    expect(html).toContain("Primeiro acesso");
    expect(html).toContain("Já tenho código");
    expect(html.match(/aria-pressed="true"/g)).toHaveLength(1);
  });

  it("primeiro acesso: campos rotulados, limite do nome e aviso do código", () => {
    const html = render();
    for (const id of ["su-name", "su-level", "su-date", "su-goal"]) expect(html).toContain(`<label for="${id}"`);
    expect(html).toMatch(/id="su-name"[^>]*maxLength="50"|maxLength="50"[^>]*id="su-name"/);
    expect(html).toContain('value="iniciante"');
    expect(html).toContain('value="intermediario"');
    expect(html).toContain("Anote");
    expect(html).toContain("não se recupera");
  });

  it("já tenho código: um campo rotulado e sem senha", () => {
    const html = render({ mode: "code" });
    expect(html).toContain('<label for="code"');
    expect(html).not.toContain('type="password"');
    expect(html).not.toContain("su-name");
  });

  it("erros por campo ligados com aria-invalid e aria-describedby", () => {
    const html = render({ errors: { name: "Informe seu nome.", level: "Escolha seu nível." } });
    expect(html).toContain('id="su-name-error"');
    expect(html).toMatch(/id="su-name"[^>]*aria-invalid="true"/);
    expect(html).toMatch(/aria-describedby="su-level-error"/);
  });

  it("sem erro, sem aria-invalid", () => {
    expect(render()).not.toContain("aria-invalid");
  });

  it("erro do código", () => {
    const html = render({ mode: "code", codeError: "Não encontramos esse código." });
    expect(html).toContain("Não encontramos esse código.");
    expect(html).toMatch(/aria-describedby="code-hint code-error"/);
  });

  it("erro geral com role=alert; pendente com role=status e botão desabilitado", () => {
    expect(render({ formError: "O tutor está fora do ar." })).toMatch(/role="alert"[^>]*>O tutor está fora do ar\./);
    const html = render({ pending: true });
    expect(html).toContain('role="status"');
    expect(html).toMatch(/<button type="submit" disabled/);
  });

  it("resposta do tutor e texto do aluno são escapados", () => {
    const evil = '<img src=x onerror="1"><script>1</script>';
    const html = render({ tutorReply: evil, form: { name: evil, level: "", examDate: "", goal: evil } });
    expect(html).not.toContain("<img");
    expect(html).not.toContain("<script");
    expect(html).toContain("&lt;img");
  });

  it("durante a espera os campos ficam somente leitura ou desabilitados", () => {
    const signup = render({ pending: true });
    expect(signup).toMatch(/<input[^>]*id="su-name"[^>]*readOnly=""/);
    expect(signup).toMatch(/<input[^>]*id="su-date"[^>]*readOnly=""/);
    expect(signup).toMatch(/<textarea[^>]*id="su-goal"[^>]*readOnly=""/);
    expect(signup).toMatch(/<select[^>]*id="su-level"[^>]*disabled=""/);
    expect(signup).toMatch(/aria-pressed="true"[^>]*disabled=""|disabled=""[^>]*aria-pressed/);
    expect(render({ pending: true, mode: "code" })).toMatch(/<input[^>]*id="code"[^>]*readOnly=""/);
    expect(render({ pending: false })).not.toMatch(/readOnly/);
  });
});
