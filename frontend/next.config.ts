import type { NextConfig } from "next";

// Sem `env`, `rewrites` nem CORS: o navegador só fala com as rotas de `app/api` (RNF-07).
const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  // o monorepo não tem `package.json` na raiz; sem isto o standalone pode sair aninhado
  outputFileTracingRoot: import.meta.dirname,
};

export default nextConfig;
