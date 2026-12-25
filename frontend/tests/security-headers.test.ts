import { describe, expect, it } from "vitest";

import { buildCsp, newNonce, STATIC_SECURITY_HEADERS } from "@/lib/security-headers";

const directive = (csp: string, name: string) => csp.split("; ").find((d) => d.startsWith(name + " ") || d === name);

describe("buildCsp", () => {
  const csp = buildCsp("abc123");

  it("scripts só com nonce e strict-dynamic, sem unsafe-inline nem unsafe-eval", () => {
    expect(directive(csp, "script-src")).toBe("script-src 'self' 'nonce-abc123' 'strict-dynamic'");
    expect(csp).not.toContain("unsafe-inline");
    expect(csp).not.toContain("unsafe-eval");
  });

  it("estilos com nonce", () => {
    expect(directive(csp, "style-src")).toBe("style-src 'self' 'nonce-abc123'");
  });

  it("fecha embed, plugins, base e formulários externos", () => {
    expect(directive(csp, "frame-ancestors")).toBe("frame-ancestors 'none'");
    expect(directive(csp, "object-src")).toBe("object-src 'none'");
    expect(directive(csp, "base-uri")).toBe("base-uri 'self'");
    expect(directive(csp, "form-action")).toBe("form-action 'self'");
  });

  it("o navegador só fala com a própria origem (RNF-07): sem host externo em nenhuma diretiva", () => {
    expect(directive(csp, "default-src")).toBe("default-src 'self'");
    expect(directive(csp, "connect-src")).toBe("connect-src 'self'");
    expect(directive(csp, "img-src")).toBe("img-src 'self' data: blob:");
    expect(csp).not.toMatch(/https?:/);
    expect(csp).not.toContain("*");
  });

  it("unsafe-eval só no desenvolvimento", () => {
    expect(directive(buildCsp("n", true), "script-src")).toContain("'unsafe-eval'");
    expect(directive(buildCsp("n", false), "script-src")).not.toContain("'unsafe-eval'");
  });

  it("não liga upgrade-insecure-requests (ambiente local é HTTP)", () => {
    expect(csp).not.toContain("upgrade-insecure-requests");
  });
});

describe("newNonce", () => {
  it("é base64 de 16 bytes e muda a cada chamada", () => {
    const a = newNonce();
    expect(a).toMatch(/^[A-Za-z0-9+/]{22}==$/);
    expect(newNonce()).not.toBe(a);
  });

  it("usa a fonte aleatória injetada", () => {
    expect(newNonce((b) => b.fill(0))).toBe("AAAAAAAAAAAAAAAAAAAAAA==");
  });
});

describe("STATIC_SECURITY_HEADERS", () => {
  const byKey = new Map(STATIC_SECURITY_HEADERS.map((h) => [h.key, h.value]));

  it.each([
    ["X-Content-Type-Options", "nosniff"],
    ["X-Frame-Options", "DENY"],
    ["Referrer-Policy", "strict-origin-when-cross-origin"],
    ["Cross-Origin-Opener-Policy", "same-origin"],
    ["Cross-Origin-Resource-Policy", "same-origin"],
  ])("%s = %s", (key, value) => expect(byKey.get(key)).toBe(value));

  it("Permissions-Policy desliga recursos que o app não usa", () => {
    const value = byKey.get("Permissions-Policy") ?? "";
    for (const feature of ["camera", "microphone", "geolocation", "payment"]) expect(value).toContain(`${feature}=()`);
  });

  it("não tem chave repetida", () => {
    expect(byKey.size).toBe(STATIC_SECURITY_HEADERS.length);
  });
});
