# frontend (porta 3000)

Next.js (App Router, TypeScript). Por enquanto há só as rotas de proxy para a `agent-api` e uma página provisória. Detalhes no [LLD](../docs/lld/frontend.md).

Requer Node.js 24.

```bash
cd frontend
npm ci
cp .env.example .env.local   # PowerShell: Copy-Item .env.example .env.local
npm run dev                  # http://127.0.0.1:3000
```

Qualidade: `npm test`, `npm run lint`, `npm run typecheck`, `npm run build`, `npm audit`.
