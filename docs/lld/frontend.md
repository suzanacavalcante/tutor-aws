# LLD: frontend

- **Contexto delimitado:** Apresentação (BC-04), ver [contextos delimitados](../dominio/contextos-delimitados.md).
- **Porta:** 3000.
- **Estado:** em andamento. A [#39](https://github.com/suzanacavalcante/tutor-aws/issues/39) entrega o scaffold e as rotas de proxy; o chat é da #40, o painel da #41 e o fechamento da #42.

## 1. Responsabilidade do serviço

Exibir o chat e o painel de progresso e repassar as chamadas à `agent-api`. O navegador só fala com o frontend (`RNF-07`): não há CORS, e as URLs internas ficam no servidor. Não tem regra de estudo nem estado de domínio.

## 2. Componentes e camadas (D-38, ADR-0008)

| Camada | Arquivos | Conteúdo |
|---|---|---|
| `domain` | `lib/types.ts`, `lib/validation.ts`, `lib/responses.ts`, `lib/agent-api-result.ts` | Tipos dos contratos (`ChatResponse`, `Progress`) e do resultado da chamada (`AgentApiResult`), validação do pedido e conferência da resposta. Sem `react` nem `next` |
| `infrastructure` | `infrastructure/agent-api.ts` | Chamada HTTP à `agent-api`: endereço, prazos, sem retry |
| `api` | `app/api/{chat,progress}/route.ts`, `app/api/_shared/http.ts`, `app/layout.tsx`, `app/page.tsx` | Route handlers (entrada HTTP, tradução de erros) e interface. A página é provisória |

`application/` e `components/` ainda não existem (sob demanda).

**Pendente para a #42:** os `route.ts` (e só eles) importam `infrastructure/`, o que a regra 3 do [estilo arquitetural](../arquitetura/estilo-arquitetural.md#6-regra-de-dependência) só permite à raiz de composição. No Next não há `main`, então a proposta é tratar `app/api/**/route.ts` como essa raiz ao escrever o `no-restricted-imports` (D-24). Não está aprovada. A tabela da D-38 também descreve a `infrastructure` do frontend como o cliente das rotas de proxy e o armazenamento no navegador; o cliente da `agent-api`, que roda no servidor, foi colocado na mesma pasta.

## 3. Modelo de dados

Sem banco e sem estado no servidor. O armazenamento no navegador (`user_id`, `thread_id`) chega na #40.

## 4. Contratos

Toda resposta dos handlers (`POST /api/chat` e `GET /api/progress`) é JSON, com `Cache-Control: no-store` e `X-Request-ID` (o recebido, se válido, ou um novo, repassado à `agent-api`: PS-10). Erro dos handlers é sempre `{"detail": "texto"}`. Método não suportado recebe a resposta padrão do Next (405, ou 204 no `OPTIONS`), sem corpo e sem esses cabeçalhos. Não há rota para `GET /history` (D-22).

### 4.1 `POST /api/chat`

- Entrada: `{message, user_id?, thread_id?}` com `Content-Type: application/json`. `user_id` ausente ou `null` é o modo cadastro (D-01). Outros campos são descartados.
- Validação no proxy: corpo até 256 KiB; `message` não vazia e até 32.000 caracteres (o limite em vigor é o `MAX_MESSAGE_CHARS` da `agent-api`, que volta como 422); `user_id` com as regras da `agent-api` (até 128 caracteres imprimíveis, sem `/`, `\`, `.` ou `..`); `thread_id` UUID v4.
- Saída: `{thread_id, reply, tools_used, user_id?}`. Os campos do eval (`tool_calls`, `fallback`, `trace_id`) **não** são repassados ao navegador.
- `reply` é texto não confiável: a #40 o exibe como texto inerte (`RNF-04`, `QA-17`).

### 4.2 `GET /api/progress?user_id=...`

- Chama `GET /progress/{user_id}` com o identificador codificado. Um único `user_id` válido.
- Saída: os 16 campos de `ProgressOut` (`lib/types.ts`), entre eles `due_reviews_preview`, `active_mock_exam.deadline_at`, `mock_history`, `overall_accuracy_pct`, `mock_pass_rate_pct` e `server_time`. Campo desconhecido é descartado. A conferência é só do primeiro nível; o conteúdo vem validado pela `study-api`.

## 5. Regras e invariantes

- **Sem retry:** o proxy nunca reenvia `POST /chat` (system design, seção 6).
- **Sem CORS:** nenhuma rota devolve `Access-Control-Allow-*`. Exigir `application/json` obriga o navegador a fazer preflight numa chamada de outro site, que não passa.
- **Sem URL interna no cliente:** `AGENT_API_URL` não usa o prefixo `NEXT_PUBLIC_` e só é lida por código importado pelos route handlers.

## 6. Tratamento de erros e degradação

| Situação | Resposta ao navegador |
|---|---|
| Entrada inválida | `422` (ou `413` corpo grande, `415` tipo errado), sem chamar a `agent-api` |
| `agent-api` devolve 404, 409, 422, 429, 502, 503 ou 504 | Mesmo status e o `detail` dela (texto de até 500 caracteres; senão mensagem genérica) |
| Outro status (500, 3xx...) ou `200` fora do contrato | `502` genérico |
| `agent-api` fora do ar ou `AGENT_API_URL` inválida (esquema errado ou com credencial) | `503` |
| Prazo estourado | `504` |

Os erros 5xx vão ao log em uma linha JSON com rota, `request_id`, tipo e status, sem URL, corpo ou `user_id`.

## 7. Configuração

| Variável | Padrão | Uso |
|---|---|---|
| `AGENT_API_URL` | `http://127.0.0.1:8000` | Endereço da `agent-api`, só no servidor |
| `AGENT_API_CHAT_TIMEOUT_MS` | `45000` | Acima do teto de 30 s do turno (D-28); aumentar junto com `AGENT_TURN_TIMEOUT_SECONDS` |
| `AGENT_API_PROGRESS_TIMEOUT_MS` | `20000` | Acima dos 15 s do cliente MCP da `agent-api` |

Os dois prazos são premissa da #39, **não aprovada**.

O prazo do chat não cobre com folga o pior caso: a agent-api pode chamar o MCP antes do turno de 30 s. Num 504, o turno pode ter sido concluído e gravado nela.

## 8. Testes

`npm test` (Vitest, `fetch` simulado): 55 testes das duas rotas (repasse, validação, status, prazos, erros e log sem vazamento, sem cabeçalhos de CORS, métodos exportados, `X-Request-ID`). Qualidade: `npm run lint`, `npm run typecheck`, `npm run build`, `npm audit`.

O ESLint usa `typescript-eslint`, `@next/eslint-plugin-next` e `react-hooks` em vez do `eslint-config-next`, cujos plugins de React não aceitam o ESLint 10 (o 9 está sem suporte). O TypeScript fica em 6.0: o `typescript-eslint` ainda não aceita o 7.

## 9. Containerização e itens não testados

- **Imagem (`frontend/Dockerfile`):** `node:24.24.0-slim` multi-stage com o build standalone, usuário `node`, código do `root` (só leitura), sem npm nem yarn na imagem final e `HEALTHCHECK` na página.
- **Verificado:** build e execução isolada (Docker no WSL): `healthy`, `503` tratado sem a `agent-api`. Fora do Docker, o servidor standalone contra a `agent-api` real com LLM, MCP e memórias falsos.
- **Não testado (validar manualmente):**
  1. Stack real (Ollama, MCP, `study-api`, Redis): subir como em [execucao-windows.md](../execucao-windows.md), depois `npm run dev` em `frontend/` e `POST http://127.0.0.1:3000/api/chat` e `GET /api/progress?user_id=<id>`.
  2. Compose, com `AGENT_API_URL=http://agent-api:8000` (#44).
  3. Interface no navegador: não há chat nem painel ainda (#40, #41).

## 10. Decisões relacionadas

D-01, D-22, D-24, D-38; [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md). Headers de segurança e a regra de imports ficam para a #42.
