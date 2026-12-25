# ADR-0019: Camadas do frontend por lint, cabeçalhos de segurança com CSP por nonce e limite de tentativas no proxy

- **Status:** proposto (implementado na issue #42; **aguardando aprovação** de quem responde pelo projeto)
- **Data:** 2026-12-25
- **Decisores:** a verificação por `no-restricted-imports` é a D-24 (aprovada em 2026-11-25); o Tech Lead aceitou `app/api/**/route.ts` como raiz de composição e os prazos e tetos do proxy nas revisões das #127 e #128; o restante é do dev-engineer, para revisão do Tech Lead

## Contexto

A #42 fecha a Fase 5: verificar a regra de dependência do frontend (D-24, D-38, [estilo arquitetural, seção 6](../arquitetura/estilo-arquitetural.md#6-regra-de-dependência)), revisar a segurança (XSS, cabeçalhos, segredos no bundle, AM-22) e documentar o que não foi testado. As revisões das #129 e #131 deixaram uma pendência: o código de aluno é conferido por `/api/progress`, e o 200 ou 404 revela se um código existe; sem limite de tentativas no proxy, dá para varrer códigos. Os códigos são UUID v4, então varrer é inviável na prática, mas o limite é barato.

## Decisão

1. **Camadas por lint.** O `eslint.config.mjs` aplica `no-restricted-imports` por pasta:
   - `lib/` (domain): não importa `react`, `react-dom`, `next`, nem `application/`, `infrastructure/`, `components/` ou `app/`;
   - `application/`: só `lib/`; sem framework, sem `infrastructure/`, sem interface;
   - `infrastructure/`: não importa a interface;
   - interface (`components/`, `app/`): não importa `infrastructure/`, **exceto nas raízes de composição**.
   O `tests/architecture-lint.test.ts` usa o ESLint de verdade para provar que cada import proibido falha e que os permitidos passam. A regra cobre também o **import dinâmico** (`no-restricted-syntax`): a camada proibida não pode aparecer como segmento do caminho em nenhuma profundidade nem com `..` no meio (`../../infrastructure/x`), e o argumento de `import()` tem de ser um texto literal (template literal e variável escondem o destino); e o import **sem subcaminho** (`@/infrastructure`, `../infrastructure`). As raízes de composição ficam fora dessas restrições.
2. **Raízes de composição do frontend:** `app/api/**/route.ts` (aceita pelo Tech Lead na #127) e os dois contêineres de cliente, `components/ChatApp.tsx` e `components/LoginApp.tsx`, que ligam `fetch` e `localStorage` aos casos de uso. Não há `main` no Next; estes são os únicos pontos que montam as dependências. As *views* (`ChatView`, `LoginView`, `ProgressPanel`, `StudyPlanView`) continuam sem `infrastructure/`.
3. **Cabeçalhos de segurança.** Em toda resposta, por `next.config.ts`: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy` (câmera, microfone, geolocalização, pagamento e USB desligados; sem `interest-cohort`, descontinuado e avisado no console do Edge), `Cross-Origin-Opener-Policy` e `Cross-Origin-Resource-Policy: same-origin`. Nas páginas, por `proxy.ts`, uma **CSP com nonce por requisição** e `strict-dynamic`: `default-src 'self'`, scripts e estilos só com nonce, `connect-src 'self'` (o navegador só fala com a própria origem, RNF-07), `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`. As duas páginas passam a ser renderizadas a cada pedido (`connection()`), porque o nonce é por requisição. Sem `upgrade-insecure-requests` e sem HSTS: o ambiente local é HTTP; ligar os dois onde houver TLS.
4. **Limite de tentativas no proxy.** Em memória, por cliente, janela fixa de 1 minuto: `/api/chat` 30 e `/api/progress` 120 (freios do custo do LLM e do serviço) e, à parte, **10 respostas 404 de `/api/progress` por minuto, só com proxy confiável**. Estouro vira `429` com `Retry-After`, sem chamar a agent-api. Configurável por `RATE_LIMIT_CHAT_PER_MINUTE`, `RATE_LIMIT_PROGRESS_PER_MINUTE`, `RATE_LIMIT_NOT_FOUND_PER_MINUTE` (0 desliga) e `RATE_LIMIT_TRUST_PROXY`. **Sem proxy confiável (o padrão, e o caso do Compose) todos os clientes dividem um contador**, então o limite de 404 fica **desligado**: um único cliente que errasse 10 códigos travaria o login de todos, e a varredura já é inviável (UUID v4, 122 bits); só os limites gerais valem. **Com `RATE_LIMIT_TRUST_PROXY=true`** o cliente é o endereço **mais à direita** de `X-Forwarded-For`, o que o proxy confiável acrescentou (os itens à esquerda vêm do cliente e são forjáveis); o proxy precisa acrescentar o endereço que viu, como nginx (`$proxy_add_x_forwarded_for`) e ALB. Os números são premissas, a confirmar.
5. **Testes de componente.** Adotar `jsdom` e `@testing-library/react` (`@testing-library/dom` e `user-event`), só em devDependencies, para cobrir `ChatApp` e `LoginApp` (Sair, chip que falha, duplo envio, refetch, redirecionamentos). Playwright ficou de fora.
6. **Premissas do proxy já aceitas pelo Tech Lead (a aprovar por quem responde pelo projeto):** prazo de 45 s no chat (acima do teto de 30 s do turno, D-28), 20 s no progresso (acima dos 15 s do cliente MCP), corpo de até 256 KiB, mensagem de até 32.000 caracteres e 60 s no cliente do navegador.

## Alternativas consideradas

### Camadas
- **Teste por `ast` (como nos outros serviços):** mais código e outra ferramenta; a D-24 já escolheu o ESLint para o frontend, e o lint roda junto com o desenvolvimento.
- **Exigir que `components/` nunca importe `infrastructure/` (compor em `app/`):** exigiria mover o `fetch` e o `localStorage` para as páginas ou para um provedor de contexto, só para esconder a composição. Manter os dois contêineres como raízes é mais simples e honesto.

### CSP
- **`script-src 'self' 'unsafe-inline'` sem nonce:** mantém as páginas estáticas, mas anula a proteção contra XSS. Descartada.
- **Hash de scripts:** os scripts do Next mudam a cada build e a cada rota; frágil.

### Limite de tentativas
- **Biblioteca ou Redis:** o Redis já existe na stack, mas o frontend não fala com ele (RNF-07) e o limite precisa de poucas linhas. Em memória basta no MVP.
- **Limite na agent-api:** é onde ficaria com várias instâncias, mas é outro serviço e outra issue; o proxy é o ponto de entrada do navegador.
- **Sem limite:** o 200/404 de `/api/progress` ficaria aberto à varredura.

### Testes de componente
- **Playwright:** cobre o fluxo real e a CSP, mas traz navegador, tempo de execução e servidores a subir na suíte. O fluxo real continua sendo conferido à mão, com Chrome headless, a cada entrega (LLD, seção 9).

## Consequências

### Positivas
- A regra de camadas deixa de depender de revisão: import proibido derruba o `npm run lint` e o teste de arquitetura.
- A CSP sem `unsafe-inline` reduz o dano de um XSS futuro; a varredura de `.next/static` não achou URL interna nem segredo.
- A enumeração de códigos pelo 200/404 fica limitada a 10 tentativas por minuto por endereço **quando há proxy confiável**; sem ele, só pelo custo (UUID v4) e pelos limites gerais.

### Negativas e limitações
- **Várias instâncias:** o contador é por processo; com N instâncias o limite efetivo é N vezes o configurado, e reiniciar zera os contadores. Para limite global, mover para um armazenamento compartilhado (Redis) ou para a borda (proxy reverso, WAF).
- **Sem proxy confiável, os limites são globais:** todos dividem um contador. Por isso o de 404 fica desligado nesse caso; os gerais (30 e 120 por minuto) ainda permitem que um cliente barulhento esgote a cota dos outros, o preço de proteger o LLM sem identificar o cliente. Com `RATE_LIMIT_TRUST_PROXY=true` o limite é por endereço, e só é seguro atrás de um proxy que **acrescenta** o endereço ao fim de `X-Forwarded-For`.
- **Páginas dinâmicas:** `/` e `/login` passam a ser renderizadas por requisição (custo irrisório: são cascas de cliente).
- A CSP de desenvolvimento precisa de `'unsafe-eval'` (exigência do React em `next dev`); a de produção não.
- O dev-engineer não repetiu o teste da imagem Docker com `proxy.ts`; o build `standalone` passa.
