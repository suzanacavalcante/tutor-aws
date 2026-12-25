// Cabeçalhos de segurança do frontend (#42, ADR-0019). Funções puras: o `proxy.ts` e o
// `next.config.ts` só as aplicam.

/**
 * Content-Security-Policy com nonce por requisição (guia de CSP do Next). `strict-dynamic` deixa os
 * scripts do próprio Next carregarem os demais; sem `unsafe-inline` nem `unsafe-eval` em produção.
 * Sem `upgrade-insecure-requests`: o ambiente local é HTTP; ligar junto com HTTPS (README).
 */
export function buildCsp(nonce: string, isDev = false): string {
  const directives = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' 'nonce-${nonce}'`,
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  return directives.join("; ");
}

/** 128 bits de aleatoriedade em base64, uma vez por requisição. */
export function newNonce(random: (bytes: Uint8Array) => Uint8Array = (b) => crypto.getRandomValues(b)): string {
  const bytes = random(new Uint8Array(16));
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

/** Cabeçalhos fixos, em toda resposta (páginas e rotas de API). */
export const STATIC_SECURITY_HEADERS: readonly { key: string; value: string }[] = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // `frame-ancestors` da CSP é o principal; este cobre navegadores antigos
  { key: "X-Frame-Options", value: "DENY" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
  },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Cross-Origin-Resource-Policy", value: "same-origin" },
];
