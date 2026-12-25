# frontend (porta 3000)

Next.js (App Router, TypeScript). Tem as rotas de proxy para a `agent-api`, o login, o chat, o painel de progresso e o cronograma de estudo. Detalhes no [LLD](../docs/lld/frontend.md).

Requer Node.js 24.

```bash
cd frontend
npm ci
cp .env.example .env.local   # PowerShell: Copy-Item .env.example .env.local
npm run dev                  # http://127.0.0.1:3000
```

Qualidade: `npm test`, `npm run lint`, `npm run typecheck`, `npm run build`, `npm audit`.

## Segurança e limites

- **Camadas:** `npm run lint` falha se `lib/` importar `react`/`next`, se `application/` importar `infrastructure/` etc. (regra `no-restricted-imports`, [ADR-0019](../docs/adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md)).
- **Cabeçalhos:** CSP com nonce (em `proxy.ts`) e `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy` e `Cross-Origin-*` (em `next.config.ts`). Atrás de HTTPS, acrescente HSTS e `upgrade-insecure-requests`.
- **Limite de tentativas** em `/api/chat` e `/api/progress` (429 com `Retry-After`): variáveis `RATE_LIMIT_*` no `.env.example`. É em memória e **por processo**: com várias instâncias o limite efetivo se multiplica. Sem `RATE_LIMIT_TRUST_PROXY=true` todos os clientes dividem um contador e o limite de 404 fica desligado; com ele vale o endereço mais à direita de `X-Forwarded-For`.
- **Não testado e como validar manualmente** (Docker, E2E visual, leitor de tela, stack real com LLM): [LLD, seção 9](../docs/lld/frontend.md#9-containerização-e-itens-não-testados).
- Os testes de componente usam `jsdom` e `@testing-library/react`; o fluxo real no navegador é conferido à mão.
