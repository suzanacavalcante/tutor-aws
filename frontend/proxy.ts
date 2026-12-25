// Proxy do Next (antigo middleware): põe a CSP com nonce nas páginas. As rotas de API e os
// arquivos estáticos ficam de fora (não carregam script). Os demais cabeçalhos de segurança estão
// em `next.config.ts`. Ver ADR-0019.

import { NextResponse, type NextRequest } from "next/server";

import { buildCsp, newNonce } from "@/lib/security-headers";

export function proxy(request: NextRequest): NextResponse {
  const nonce = newNonce();
  const csp = buildCsp(nonce, process.env.NODE_ENV === "development");

  // o Next lê o nonce da CSP da requisição e o aplica aos scripts e estilos que ele mesmo gera
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
