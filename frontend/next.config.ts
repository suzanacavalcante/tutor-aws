import type { NextConfig } from "next";

import { STATIC_SECURITY_HEADERS } from "./lib/security-headers";

// Sem `env`, `rewrites` nem CORS: o navegador só fala com as rotas de `app/api` (RNF-07).
const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  // o monorepo não tem `package.json` na raiz; sem isto o standalone pode sair aninhado
  outputFileTracingRoot: import.meta.dirname,
  // cabeçalhos fixos em toda resposta; a CSP com nonce vem do `proxy.ts` (ADR-0019)
  headers: async () => [{ source: "/:path*", headers: [...STATIC_SECURITY_HEADERS] }],
};

export default nextConfig;
