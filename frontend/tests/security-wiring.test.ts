// A ligação da segurança: o que o `proxy.ts` e o `next.config.ts` realmente aplicam às respostas.
// As funções puras estão em `security-headers.test.ts`; aqui se prova que elas são usadas.

import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";

import nextConfig from "@/next.config";
import { config as proxyConfig, proxy } from "@/proxy";

const page = () => new NextRequest("http://localhost:3000/login");
const nonceOf = (csp: string | null) => /'nonce-([^']+)'/.exec(csp ?? "")?.[1];

describe("proxy.ts (CSP das páginas)", () => {
  it("põe a CSP com nonce na resposta", () => {
    const csp = proxy(page()).headers.get("content-security-policy");
    expect(csp).toContain("script-src 'self' 'nonce-");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(nonceOf(csp)).toBeTruthy();
  });

  it("repassa a MESMA CSP na requisição, para o Next aplicar o nonce aos scripts dele", () => {
    const response = proxy(page());
    const csp = response.headers.get("content-security-policy");
    // `NextResponse.next({ request: { headers } })` publica os cabeçalhos da requisição assim:
    expect(response.headers.get("x-middleware-request-content-security-policy")).toBe(csp);
    expect(response.headers.get("x-middleware-override-headers")).toContain("content-security-policy");
  });

  it("o nonce é novo a cada requisição", () => {
    const a = nonceOf(proxy(page()).headers.get("content-security-policy"));
    const b = nonceOf(proxy(page()).headers.get("content-security-policy"));
    expect(a).not.toBe(b);
  });

  it("não deixa a requisição seguir com outra CSP que a do cliente", () => {
    const forged = new NextRequest("http://localhost:3000/login", { headers: { "content-security-policy": "script-src *" } });
    const response = proxy(forged);
    expect(response.headers.get("x-middleware-request-content-security-policy")).not.toContain("script-src *");
    expect(response.headers.get("content-security-policy")).not.toContain("script-src *");
  });

  it("não roda em rotas de API nem em arquivos estáticos, só nas páginas", () => {
    const source = (proxyConfig.matcher[0] as { source: string }).source;
    const matches = (path: string) => new RegExp("^" + source + "$").test(path);
    expect(matches("/login")).toBe(true);
    expect(matches("/")).toBe(true);
    expect(matches("/api/chat")).toBe(false);
    expect(matches("/_next/static/chunks/a.js")).toBe(false);
  });
});

describe("next.config.ts (cabeçalhos fixos)", () => {
  it("aplica os cabeçalhos de segurança a toda rota", async () => {
    const rules = await nextConfig.headers!();
    expect(rules).toHaveLength(1);
    expect(rules[0]!.source).toBe("/:path*");
    const keys = rules[0]!.headers.map((h) => h.key).sort();
    expect(keys).toEqual(
      [
        "Cross-Origin-Opener-Policy",
        "Cross-Origin-Resource-Policy",
        "Permissions-Policy",
        "Referrer-Policy",
        "X-Content-Type-Options",
        "X-Frame-Options",
      ].sort(),
    );
  });

  it("não anuncia o framework e mantém o build standalone", () => {
    expect(nextConfig.poweredByHeader).toBe(false);
    expect(nextConfig.output).toBe("standalone");
  });

  it("Permissions-Policy não cita recursos descontinuados (o Edge avisa no console)", async () => {
    const policy = (await nextConfig.headers!())[0]!.headers.find((h) => h.key === "Permissions-Policy")!.value;
    expect(policy).not.toContain("interest-cohort");
  });
});
