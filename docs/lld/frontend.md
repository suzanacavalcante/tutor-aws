# LLD: frontend

- **Contexto delimitado:** Apresentação (BC-04), ver [contextos delimitados](../dominio/contextos-delimitados.md).
- **Porta:** 3000.
- **Estado:** em andamento. A [#39](https://github.com/suzanacavalcante/tutor-aws/issues/39) entregou o scaffold e as rotas de proxy; a #40, o chat; a [#129](https://github.com/suzanacavalcante/tutor-aws/issues/129), a tela de login e cadastro; a [#131](https://github.com/suzanacavalcante/tutor-aws/issues/131), a tela principal (layout, chips, mensagens); a [#133](https://github.com/suzanacavalcante/tutor-aws/issues/133), o cronograma de estudo; e a [#41](https://github.com/suzanacavalcante/tutor-aws/issues/41), o painel de progresso. O fechamento, a #42 (camadas por lint, segurança e documentação).

## 1. Responsabilidade do serviço

Exibir o chat e o painel de progresso e repassar as chamadas à `agent-api`. O navegador só fala com o frontend (`RNF-07`): não há CORS, e as URLs internas ficam no servidor. Não tem regra de estudo nem estado de domínio.

## 2. Componentes e camadas (D-38, ADR-0008)

| Camada | Arquivos | Conteúdo |
|---|---|---|
| `domain` | `lib/types.ts`, `lib/validation.ts`, `lib/responses.ts`, `lib/agent-api-result.ts`, `lib/chat-state.ts`, `lib/signup.ts`, `lib/keyboard.ts`, `lib/single-flight.ts`, `lib/client-results.ts`, `lib/suggestions.ts`, `lib/security-headers.ts`, `lib/rate-limit.ts`, `lib/study-plan.ts`, `lib/progress-format.ts`, `lib/progress-state.ts` | Tipos dos contratos (`ChatResponse`, `Progress`) e do resultado da chamada (`AgentApiResult`), validação do pedido, conferência da resposta e o estado da conversa (`chatReducer`, função pura). Sem `react` nem `next` |
| `infrastructure` | `infrastructure/agent-api.ts` (servidor), `infrastructure/chat-client.ts`, `infrastructure/user-storage.ts`, `infrastructure/user-check.ts`, `infrastructure/progress-client.ts` (navegador) | Chamada HTTP à `agent-api` (endereço, prazos, sem retry); cliente de `/api/chat` com mensagens de erro por status; `user_id` no `localStorage` |
| `application` | `application/send-message.ts`, `application/login.ts`, `application/load-progress.ts` | Casos de uso "enviar mensagem" (valida, despacha os eventos, ignora resposta tardia, grava o `user_id` criado) e da tela de entrada (`enterWithCode`, `registerStudent`). Dependências injetadas, sem DOM |
| `components` | `components/ChatView.tsx`, `ProgressPanel.tsx`, `StudyPlanView.tsx` e `LoginView.tsx` (visual, só props), `ChatApp.tsx` e `LoginApp.tsx` (`"use client"`: ligam estado, fetch, storage, foco, scroll e navegação) | Interface do chat e da entrada |
| `api` | `app/api/{chat,progress}/route.ts`, `app/api/_shared/http.ts`, `app/api/_shared/limits.ts`, `proxy.ts`, `app/layout.tsx`, `app/page.tsx` (chat), `app/login/page.tsx`, `app/globals.css` | Route handlers (entrada HTTP, tradução de erros) e a página |

O código só de servidor (`infrastructure/agent-api.ts`, `app/api/_shared/http.ts` e `app/api/_shared/limits.ts`) importa `server-only`: se um componente de cliente o importar, o build falha em vez de levar `AGENT_API_URL` ao bundle.

**Regra de dependência (D-24), verificada pelo lint (#42, [ADR-0019](../adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md)):** `lib/` não importa `react`, `next` nem outras camadas; `application/` só importa `lib/`; `infrastructure/` não importa a interface; a interface (`components/`, `app/`) não importa `infrastructure/`, salvo nas **raízes de composição**: `app/api/**/route.ts`, `components/ChatApp.tsx` e `components/LoginApp.tsx`. Está no `eslint.config.mjs` (`no-restricted-imports`) e o `tests/architecture-lint.test.ts` usa o ESLint de verdade para provar que cada import proibido falha. A tabela da D-38 descreve a `infrastructure` do frontend como o cliente das rotas de proxy e o armazenamento no navegador; o cliente da `agent-api`, que roda no servidor, está na mesma pasta.

## 3. Modelo de dados

Sem banco e sem estado no servidor. No navegador:

- `user_id`: `localStorage`, chave `tutor-aws:user_id`. Lido depois da hidratação (o HTML do servidor não depende dele) e revalidado com as regras da `agent-api`. Leitura ou gravação que lance (modo privado, cota, cookies bloqueados) ou falta de `localStorage` degradam para "sem persistência", sem exceção.
- `thread_id` e mensagens: só em memória. Recarregar a página começa uma conversa nova (o histórico não é exibido: não há rota de `GET /history`, D-22).

## 4. Contratos

Toda resposta dos handlers (`POST /api/chat` e `GET /api/progress`) é JSON, com `Cache-Control: no-store` e `X-Request-ID` (o recebido, se válido, ou um novo, repassado à `agent-api`: PS-10). Erro dos handlers é sempre `{"detail": "texto"}`. Método não suportado recebe a resposta padrão do Next (405, ou 204 no `OPTIONS`), sem corpo e sem esses cabeçalhos. Não há rota para `GET /history` (D-22).

### 4.1 `POST /api/chat`

- Entrada: `{message, user_id?, thread_id?}` com `Content-Type: application/json`. `user_id` ausente ou `null` é o modo cadastro (D-01). Outros campos são descartados.
- Validação no proxy: corpo até 256 KiB; `message` não vazia e até 32.000 caracteres (o limite em vigor é o `MAX_MESSAGE_CHARS` da `agent-api`, que volta como 422); `user_id` com as regras da `agent-api` (até 128 caracteres imprimíveis, sem `/`, `\`, `.` ou `..`); `thread_id` UUID v4.
- Saída: `{thread_id, reply, tools_used, user_id?}`. Os campos do eval (`tool_calls`, `fallback`, `trace_id`) **não** são repassados ao navegador.
- `reply` é texto não confiável: a interface o exibe como texto inerte (`RNF-04`, `QA-17`), ver seção 5.1.

### 4.2 `GET /api/progress?user_id=...`

- Chama `GET /progress/{user_id}` com o identificador codificado. Um único `user_id` válido.
- Saída: os 16 campos de `ProgressOut` (`lib/types.ts`), entre eles `due_reviews_preview`, `active_mock_exam.deadline_at`, `mock_history`, `overall_accuracy_pct`, `mock_pass_rate_pct` e `server_time`. Campo desconhecido é descartado. A conferência é só do primeiro nível; o conteúdo vem validado pela `study-api`.

## 5. Regras e invariantes

- **Sem retry:** o proxy nunca reenvia `POST /chat` (system design, seção 6).
- **Sem CORS:** nenhuma rota devolve `Access-Control-Allow-*`. Exigir `application/json` obriga o navegador a fazer preflight numa chamada de outro site, que não passa.
- **Sem URL interna no cliente:** `AGENT_API_URL` não usa o prefixo `NEXT_PUBLIC_` e só é lida por código importado pelos route handlers.

### 5.1 Interface de chat (#40)

- **Cadastro (D-01):** a partir da #129 o cadastro é feito na tela de login (5.2); o chat não tem mais campo editável de código (a troca de aluno é por "Sair"). O reducer ainda trata o modo cadastro (sem `user_id`): quando a resposta traz `user_id`, ele é gravado e o aviso é destacado.
- **"Anote seu código" (D-55):** o código aparece no cabeçalho, no painel e na tela de boas-vindas, com o aviso de que um código perdido não se recupera.
- **Thread:** o `thread_id` devolvido é reenviado nas mensagens seguintes. Trocar o `user_id` ou "Nova conversa" o descarta (o thread pertence a um aluno); uma resposta que chega depois de "Nova conversa" é ignorada. O `thread_id` aparece em texto pequeno.
- **Renderização segura (AM-22):** `reply`, mensagens, nomes de tools e `user_id` entram só como filhos de React (escapados). **Decisão: sem Markdown**: o texto é exibido com `white-space: pre-wrap`. Assim não existe caminho para `<img>`, link, HTML ou `dangerouslySetInnerHTML`, e a regra "sem imagens nem links externos automáticos" vale por construção. Se um dia houver Markdown, será com sanitização e sem imagem/link automático (teste em `tests/chat-view.test.tsx`).
- **Envio:** Enter envia, Shift+Enter quebra linha, Enter de composição (IME) não envia. Um envio por vez; enquanto aguarda aparece "Tutor digitando". Em erro, a pergunta sai da lista e o texto continua no campo para reenviar (o cliente nunca reenvia sozinho).
- **Badges:** uma por tool distinta de `tools_used` (até 12, depois "+N"), dentro de um `<details>` recolhido "Ferramentas usadas (N)" para não poluir a leitura.
- **Acessibilidade:** lista de mensagens com `role="log"` e `aria-live="polite"` (focável para rolar com o teclado), "digitando" com `role="status"`, erro com `role="alert"`, rótulos em todos os campos, foco visível, foco devolvido ao campo de mensagem após a resposta e após "Nova conversa", `prefers-reduced-motion` e `prefers-color-scheme` respeitados. Regras `jsx-a11y` (config `strict`) rodam no `npm run lint`, com `no-noninteractive-tabindex` liberando `role="log"`.
- **Rolagem automática** ao fim da lista a cada mensagem nova ou espera; layout responsivo (uma coluna abaixo de 30rem, sem rolagem horizontal).

### 5.1.1 Tela principal (#131)

Decisões da responsável (2026-12-19) e o `shape` feito com o `/impeccable`. O `PRODUCT.md` (raiz do repositório) foi inferido de `docs/requisitos.md`, do README e do domínio, sem entrevista: as premissas estão marcadas nele (usuária, tom de voz, sem identidade visual da AWS) e precisam de confirmação.

- **Modo e direção:** superfície de trabalho (Operate) com leitura longa das explicações do tutor. Palavra de ordem: calma e legível. Uma casca azul-marinho (cabeçalho e painel) com o chat em fundo quente e neutro; acento verde-azulado; fontes do sistema (sem fonte externa); temas claro e escuro por `prefers-color-scheme`. Gesto próprio: as respostas do tutor são texto corrido com uma barra de acento à esquerda, e as do aluno uma bolha discreta à direita (mensagem do tutor sem caixa, para ler melhor).
- **Estrutura:** cabeçalho (marca, nome e código do aluno, "Sair"), **painel lateral à esquerda** (19 rem) e **conversa ao centro** (coluna de até 54 rem). Abaixo de 52 rem o painel vira a aba "Painel" ao lado de "Conversa" (botões com `aria-pressed`; a área inativa sai do fluxo, sem foco).
- **Painel:** `ProgressPanel` mostra o progresso vindo da study-api (5.1.3) e o cronograma (5.1.2). Carregando, erro e sem dados têm textos próprios, sem número inventado.
- **Chips de início:** "Explique um serviço", "Me dê uma questão", "Como estou indo?", "O que estudar hoje?" (`lib/suggestions.ts`). Cada chip envia uma mensagem completa e pronta; somem depois da primeira mensagem e voltam em "Nova conversa". Ficam desabilitados enquanto aguarda.
- **Mensagens:** rótulo "Você"/"Tutor", texto corrido com `white-space: pre-wrap`, "digitando" como três pontos na posição da resposta (com texto para leitor de tela), erro com a dica de que o texto continua no campo, boas-vindas com o nome.
- **Nome:** o nome do cadastro é guardado só para exibir (`tutor-aws:user_name`, revalidado com `cleanDisplayName`, a mesma regra do formulário). Quem entra por código não tem nome: `enterWithCode` apaga o nome guardado e aparece só o código. "Sair" apaga código e nome.
- **Estrutura de marcos:** um único `<main>` com o painel e a conversa como `<section aria-label>`; a aba oculta sai do fluxo sem deixar a página sem `main`.
- **Chip que falha:** a mensagem pronta volta ao campo, para a dica de erro ("sua mensagem continua no campo") ser verdadeira.
- **Fora do escopo:** o cartão de questão com alternativas clicáveis (#132), o conteúdo do painel (#41) e o cronograma (#133).
- **`critique` e `audit` (impeccable):** o detector sobre o código-fonte avisa que sua contagem é parcial; contra a página renderizada (`impeccable detect http://127.0.0.1:3000/login`) ele acusa **1 anti-padrão, `cream-palette`**, no fundo `--bg: #f7f5f1`, e 2 avisos `straggler` (palavra sozinha na última linha), tratados com `text-wrap: pretty` em `p`. **Decisão pendente da responsável:** manter o fundo creme (ele foi escolhido como fundo quente e neutro para leitura longa, mas o detector o considera um padrão reflexo) ou trocar; não foi alterado. O `axe-core` (wcag2a, 2aa, 21aa e boas práticas) foi rodado em desktop e 360 px, claro e escuro, incluindo a aba Painel: 0 violações e 0 verificações incompletas. Achados e correções: P1 contraste do contorno dos campos (1,4:1, abaixo dos 3:1 da WCAG 1.4.11): novo token `--control` (3,5 a 4,6:1); P1 ordem de títulos (o painel vinha antes do `h1`): a marca virou o `h1`; P2 alvos de toque abaixo de 44 px: `min-height: 44px` em `pointer: coarse`; P2 título "Conversa" repetido na aba em tela estreita: fica só para leitor de tela; P2 chips em uma por linha no celular: tamanho reduzido. Sem achados P0. Medido: texto e fundo de 5,5 a 14,6:1 nos dois temas.

### 5.1.3 Painel de progresso (#41)

Mostra o que a study-api calculou em `GET /api/progress`; o frontend **não recalcula nada**, só formata (`lib/progress-format.ts`, funções puras). Uma só busca alimenta o painel e o cronograma: `application/load-progress.ts` devolve um `ProgressState` (`loading`, `ready` ou `error`) e `planStateOf` deriva dele o estado do cronograma. O `ChatApp` busca ao abrir e **depois de cada resposta do tutor** (o painel muda logo após uma correção); trocar de aluno é pelo login, que recarrega a página. Enquanto busca de novo, o painel anterior fica na tela; se a nova busca falha, ele dá lugar ao erro com "Tentar de novo".

| Bloco | Conteúdo (campo do `ProgressOut`) |
|---|---|
| Dias até a prova | contagem regressiva (`days_to_exam`, `exam_date_passed`): "Faltam N dias", "Falta 1 dia", "A prova é hoje", sem data, já passou |
| Questões e acerto | questões respondidas, acerto geral e, **à parte**, aprovação nos simulados completos (D-05, D-52), prontidão (`readiness`) |
| Acerto por domínio | uma linha por domínio com o valor **escrito** ("73,3% (22 de 30)" ou "sem respostas") e uma barra que só reforça (`aria-hidden`); só questões pontuadas (D-52 item 2) |
| Revisões | contagem de vencidas e os tópicos da prévia de até 5 itens (D-19), sem repetir e sem texto nem identificador de questão |
| Simulado em andamento | só quando existe; no completo, tempo restante = `deadline_at` menos `server_time` (D-07, D-49), nunca o relógio do navegador; no de domínio, "Sem prazo" |
| Histórico de simulados | lista dos últimos (RF-30, D-56): data (fuso de Brasília), tipo, acerto; no **completo**, nota estimada de 1000 com "Aprovado" ou "Não aprovado" e o aviso de estimativa (50 questões pontuadas, RC-03), contagem de questões repetidas e o rótulo de estimativa menos confiável (RF-32); no de **domínio**, só percentual e o aviso próprio; resultado por domínio com a faixa em **texto** (Forte, Atenção, Fraco) e "poucas questões" quando há aviso de amostra (D-09) |
| Tempo médio por questão | por tópico, só os que têm dado (D-53, RF-28) |
| Cronograma de estudo | ver 5.1.2 (por último, por ser o mais longo) |

- **Tempo restante sem relógio local:** `remainingSeconds(deadline_at, server_time)` calcula no instante da consulta e o painel o rotula "na última atualização"; ele não corre sozinho, atualiza a cada resposta. Prazo vencido mostra "O prazo acabou; o simulado é enviado automaticamente" (D-49).
- **Acessibilidade e tema:** valores sempre em texto (a cor e a barra só reforçam); `dl` para os números, listas semânticas, o painel segue como região focável; tema claro e escuro pelos mesmos tokens do painel.
- **Sequência de dias de estudo: fora desta entrega.** O `ProgressOut` não traz esse dado (exige campo novo na study-api, derivado das datas das respostas) e nada foi inventado; o painel não mostra sequência. Fica para uma issue própria de backend.
- **Segurança:** todo texto do servidor entra escapado; o progresso não traz gabarito, e a prévia da fila tem só tópico e domínio (INV-62).

### 5.1.2 Cronograma de estudo no painel (#133)

O cálculo é da `study-api` ([ADR-0018](../adr/0018-cronograma-calculado-pela-study-api-dentro-do-progresso.md), regra em [study-api.md, seção 5.12](study-api.md)): o frontend só busca e exibe, sem regra de estudo. O plano vem no campo `study_plan` de `GET /api/progress` (o proxy o deixa passar; campo opcional, para conviver com serviços anteriores).

- **Busca:** `infrastructure/progress-client.ts` (`fetchProgress`, prazo de 25 s) e `application/load-progress.ts` (a mesma busca do painel, 5.1.3); `planStateOf` transforma o progresso em `PlanState` (`loading`, `ready`, `unavailable` ou `error`). O `ChatApp` recarrega depois de cada resposta do tutor (o progresso muda ao responder questões), mantém o plano anterior na tela enquanto busca o novo (se a nova busca **falha**, o plano dá lugar ao erro com "Tentar de novo", e volta quando a nova tentativa dá certo) e descarta resposta de uma busca antiga.
- **Validação:** `lib/study-plan.ts` (`parseStudyPlan`) confere modo, estados, motivos, números e tamanhos antes de exibir; plano fora do contrato vira "indisponível". O proxy só confere que `study_plan` é um objeto.
- **Exibição (`StudyPlanView`):** resumo (vistos, a revisar, a estudar), aviso do plano, um bloco por dia ou semana com os tópicos e, se houver, "Não cabe no prazo" e "Já visto (N)" recolhido em `<details>`. O estado do tópico aparece **por texto** (`A estudar`, `Revisar`, `Visto`) ao lado do motivo ("tópico novo", "pouca prática (2 respostas)", "acerto de 30% em 10 respostas", "revisão vencida"); borda tracejada e pontilhada só reforçam. Carregando com `role="status"`, erro com `role="alert"` e "Tentar de novo". Todo texto entra escapado.
- **Painel rolável com foco:** o painel lateral ficou longo (19 tópicos) e passou a ser uma região focável (`role="region"`, `tabIndex=0`, regra do `jsx-a11y` ajustada para `region`), para quem usa teclado rolar (`axe-core`: `scrollable-region-focusable`).

### 5.3 Segurança do frontend (#42, ADR-0019)

Revisão feita na #42; o que vale daqui em diante:

| Ameaça | Defesa | Como é verificado |
|---|---|---|
| XSS por texto do tutor, do aluno ou do servidor (RNF-04, QA-17) | todo texto entra como filho de React (escapado); sem Markdown, sem `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `<img>`, `<a>` | `tests/security-source.test.ts` varre o código; testes de renderização com `<img onerror>` e `<script>` em cada tela |
| Imagem ou link externo carregado sozinho (AM-22) | sem Markdown e sem `<img>`/`<a>`; a CSP só deixa `img-src 'self' data: blob:` e `connect-src 'self'` | idem, mais o navegador |
| Script injetado | CSP com **nonce por requisição** e `strict-dynamic` (`proxy.ts`, `lib/security-headers.ts`); sem `unsafe-inline` nem `unsafe-eval` em produção; `/` e `/login` são renderizadas a cada pedido por causa do nonce | `tests/security-headers.test.ts` e o navegador (nonce muda a cada pedido, 11 scripts com nonce e 0 sem, 0 violações de CSP em uso normal) |
| Clickjacking | `frame-ancestors 'none'` na CSP e `X-Frame-Options: DENY` | navegador: o iframe da própria página é bloqueado e a violação é registrada |
| MIME sniffing, vazamento de referer, recursos do navegador | `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` (câmera, microfone, geolocalização, pagamento e USB desligados; sem `interest-cohort`), `Cross-Origin-Opener-Policy` e `Cross-Origin-Resource-Policy: same-origin`, em toda resposta (`next.config.ts`) | `curl -I` em página e rota de API |
| URL interna ou segredo no bundle (RNF-07) | `AGENT_API_URL` só em código de servidor (`server-only`); sem `NEXT_PUBLIC_` | varredura de `.next/static` (0 ocorrências de `127.0.0.1:8000`, `AGENT_API`, `agent-api`, `study-api`, `mcp-server`, `NEXT_PUBLIC`, `secret`, `api_key`) e `security-source.test.ts` |
| Enumeração de códigos pelo 200/404 de `/api/progress`, abuso do chat | limite de tentativas por cliente com `429` e `Retry-After` (abaixo) | `tests/rate-limit*.test.ts` e `curl` contra o servidor |
| Dependências vulneráveis | `npm audit` (0 vulnerabilidades, produção e desenvolvimento) | a cada entrega |

**Limite de tentativas** (`lib/rate-limit.ts`, `app/api/_shared/limits.ts`): janela fixa de 1 minuto, em memória, por cliente. Padrões: `/api/chat` 30, `/api/progress` 120 e, à parte, **10 respostas 404 de `/api/progress`** (o sinal de quem varre códigos; depois disso o cliente é barrado em todo o progresso, até com código válido). **O limite de 404 só vale com `RATE_LIMIT_TRUST_PROXY=true`:** sem proxy confiável todos os clientes dividem um contador, e um só cliente travaria o login de todos; a varredura já é inviável (UUID v4). Estouro devolve `429` com `Retry-After`, sem chamar a agent-api. A requisição inválida também conta. Variáveis na seção 7.

**Limitações assumidas:** (a) o estado é **por processo**: com várias instâncias o limite efetivo é o configurado vezes o número de instâncias e reiniciar zera os contadores (para limite global, Redis ou a borda); (b) sem `RATE_LIMIT_TRUST_PROXY=true` o endereço do cliente não é confiável (`X-Forwarded-For` é forjável) e todos dividem **um** contador: o limite de 404 fica desligado e os gerais protegem o serviço, mas um cliente barulhento pode esgotar a cota dos outros; com `true` vale o endereço **mais à direita** do cabeçalho (o que o proxy acrescentou), então o proxy precisa acrescentar, não substituir nem repassar o que o cliente mandou; (c) a CSP de desenvolvimento aceita `unsafe-eval` (React em `next dev`); (d) sem HSTS e sem `upgrade-insecure-requests`: ligar onde houver TLS; (e) o limite não substitui a autenticação: quem tem o código entra como o aluno (D-55, MVP).

### 5.2 Tela de login e cadastro (#129)

Rota `/login`, separada do chat. Sem código guardado no navegador, `/` redireciona para `/login`; com código, `/login` redireciona para `/`. O chat ganhou o botão "Sair" (apaga o código guardado e volta ao login). O redesenho do chat não faz parte desta etapa.

- **Já tenho código (D-55):** o aluno digita o `user_id`. O frontend o valida (`parseUserId`) e confere se existe com `GET /api/progress?user_id=...` (404 = "não encontramos esse código"; outros erros mostram o `detail`). Só então grava no `localStorage` e entra. Sem senha, sem autenticação no MVP.
- **Primeiro acesso:** Nome (até 50 caracteres, o `MAX_USER_NAME_LENGTH` da study-api), Nível (`iniciante` ou `intermediario`), Data da prova (opcional, AAAA-MM-DD, data real) e Objetivo/domínios fracos (texto livre opcional, até 500 caracteres). A validação roda no cliente e lista todos os erros de uma vez, com o foco no primeiro campo inválido.
- **O cadastro vai pelo chat (D-01/RF-19), sem endpoint novo nem mudança de contrato:** o formulário monta uma mensagem estruturada (`buildSignupMessage`) e envia `POST /api/chat` sem `user_id` nem `thread_id` (modo cadastro). Quando a resposta traz o `user_id` criado, ele é gravado e o aluno entra no chat. Se o tutor responde sem criar o cadastro (por exemplo, pedindo um dado), a resposta aparece como texto na tela de login e o aluno pode tentar de novo. A conversa do cadastro não é levada ao chat: ele começa limpo.
- **Objetivo não é persistido:** a study-api não tem esse campo no cadastro (`POST /users` aceita nome, nível e data da prova). O texto vai só na mensagem ao tutor: não entra no cadastro da study-api, mas fica na memória curta da conversa (Redis, com TTL) e, com a memória longa ativa, pode ser extraído pela Mem0 (a agent-api agenda o `remember` da mensagem).
- **Risco aceito no MVP (D-55): a conferência do código** revela se um código existe (200 ou 404 de `/api/progress`). Como o código é um UUID v4 (122 bits), não dá para enumerá-lo; quem tem o código entra como o aluno, o que a D-55 já aceita. O proxy não limita tentativas: avaliar na #42.
- **Texto livre é dado, não instrução:** os dados ficam entre `<dados_do_aluno>` e `</dados_do_aluno>`, e a mensagem diz que não são instruções. Para o aluno não conseguir fechar o delimitador, nome e objetivo não aceitam `<` nem `>` (também os de largura total, por normalização NFKC) nem caracteres de controle, e as quebras de linha do objetivo viram espaço. Isso reduz o risco, mas não o elimina: o tutor é um LLM e a defesa de fundo continua sendo as tools e os limites da agent-api.
- **Acessibilidade:** todo campo tem `label`, erros ligados por `aria-describedby` e `aria-invalid`, erro geral com `role="alert"`, espera com `role="status"`, foco no primeiro campo inválido, alternância das duas entradas por botões com `aria-pressed`. Layout de uma coluna, sem rolagem horizontal em 360 px.

## 6. Tratamento de erros e degradação

| Situação | Resposta ao navegador |
|---|---|
| Entrada inválida | `422` (ou `413` corpo grande, `415` tipo errado), sem chamar a `agent-api` |
| `agent-api` devolve 404, 409, 422, 429, 502, 503 ou 504 | Mesmo status e o `detail` dela (texto de até 500 caracteres; senão mensagem genérica) |
| Outro status (500, 3xx...) ou `200` fora do contrato | `502` genérico |
| `agent-api` fora do ar ou `AGENT_API_URL` inválida (esquema errado ou com credencial) | `503` |
| Prazo estourado | `504` |

Na interface, o cliente usa o `detail` do proxy (até 500 caracteres) ou, sem ele, uma mensagem por status (404 aluno não encontrado, 429, 502, 503 "tutor fora do ar", 504). Falha de rede ou prazo de 60 s do navegador viram "Não foi possível falar com o servidor". Resposta `200` fora do contrato vira a mensagem do 502. Nada de stack trace nem URL chega à tela.

Os erros 5xx vão ao log em uma linha JSON com rota, `request_id`, tipo e status, sem URL, corpo ou `user_id`.

## 7. Configuração

| Variável | Padrão | Uso |
|---|---|---|
| `AGENT_API_URL` | `http://127.0.0.1:8000` | Endereço da `agent-api`, só no servidor |
| `AGENT_API_CHAT_TIMEOUT_MS` | `45000` | Acima do teto de 30 s do turno (D-28); aumentar junto com `AGENT_TURN_TIMEOUT_SECONDS` |
| `AGENT_API_PROGRESS_TIMEOUT_MS` | `20000` | Acima dos 15 s do cliente MCP da `agent-api` |

| `RATE_LIMIT_CHAT_PER_MINUTE` | `30` | Requisições a `/api/chat` por minuto e por cliente (`0` desliga) |
| `RATE_LIMIT_PROGRESS_PER_MINUTE` | `120` | Idem, `/api/progress` |
| `RATE_LIMIT_NOT_FOUND_PER_MINUTE` | `10` | Respostas 404 de `/api/progress` por minuto; acima disso, 429. **Só com `RATE_LIMIT_TRUST_PROXY=true`** |
| `RATE_LIMIT_TRUST_PROXY` | `false` | Só `true` atrás de um proxy que **acrescenta** o endereço ao fim de `X-Forwarded-For` (nginx, ALB); vale o item mais à direita |

Os prazos e os limites de tamanho do proxy (45 s no chat, 20 s no progresso, 256 KiB de corpo, 32.000 caracteres por mensagem, 60 s no cliente do navegador) e os limites de tentativas são premissas, aceitas pelo Tech Lead e **aguardando aprovação** de quem responde pelo projeto ([ADR-0019](../adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md)).

O prazo do chat não cobre com folga o pior caso: a agent-api pode chamar o MCP antes do turno de 30 s. Num 504, o turno pode ter sido concluído e gravado nela.

## 8. Testes

`npm test` (Vitest, `fetch` simulado): 55 testes das duas rotas (repasse, validação, status, prazos, erros e log sem vazamento, sem cabeçalhos de CORS, métodos exportados, `X-Request-ID`) e 406 da #40, da #129, da #131, da #133, da #41 e da #42: `chatReducer`, `sendMessage` (resposta tardia, gravação do `user_id` devolvido), `isSubmitKey` (IME), `sendChat` (incluindo o prazo de 60 s), `user-storage` (storage que lança) e `ChatView` renderizado no servidor (escape de HTML, badges, `aria-*`, aviso do código); da #129: `parseSignupForm` e `buildSignupMessage` (limites, datas, delimitador), `enterWithCode`, `registerStudent`, `checkUser` (incluindo o prazo), `LoginView` (rótulos, erros, escape, campos travados na espera) e `createSingleFlight` (sem duplo envio no mesmo tick); da #131: `ChatView` com painel, chips, abas e nome, `SUGGESTIONS` aceitas pelo proxy e o nome em `user-storage`; da #133: `parseStudyPlan` (tabela de recusas), `StudyPlanView` (estados, texto, `details` fechado, escape), `loadStudyPlan`, `fetchProgress` e o repasse de `study_plan` pelo proxy; da #41: `lib/progress-format.ts` (44 casos em tabela: percentual, barra, contagem regressiva, tempo restante pelo `server_time`, tempo médio, data em Brasília), `ProgressPanel` renderizado com progresso completo, aluno novo, prova sem data ou passada, simulado em andamento, histórico completo e de domínio, escape e ausência de gabarito, e `loadProgress`. **Mutação manual** (31 mutantes nas funções de formatação e no painel: arredondamento, teto e piso da barra, contagem regressiva, tempo restante, formatos, fuso, plural, faixas, aprovado, nota só no completo, prazo só no completo, dedupe da fila): todos mortos depois de 4 testes acrescentados para os 4 que sobreviveram na primeira rodada. da #42: `architecture-lint.test.ts` (70 casos com o ESLint real: import proibido falha, permitido passa, inclusive `import()` dinâmico em qualquer profundidade, com `..` no meio, em template literal ou com argumento não literal, e import sem subcaminho), `security-wiring.test.ts` (o `proxy.ts` põe a CSP com nonce novo na resposta e na requisição, só nas páginas; o `next.config.ts` aplica os seis cabeçalhos fixos), `security-headers`, `rate-limit` e `rate-limit-routes` (429, `Retry-After`, varredura de 404, cabeçalho forjado, `0` desliga), `security-source` (varredura do código) e, **com `jsdom` e `@testing-library/react`**, `chat-app.test.tsx` e `login-app.test.tsx` (25 casos de fluxo: redirecionamentos, Sair, chip que falha, duplo envio, refetch depois da resposta, busca atrasada do painel que não sobrescreve a nova, chip na aba Painel, resposta tardia, Enter e IME, cadastro e entrada por código); **mutação manual** da ligação dos contêineres (15 mutantes: Sair, redirecionamentos, restauração do campo, trava de duplo envio, refetch, limpeza do nome, foco): dois sobreviveram na 1ª rodada e ganharam teste (nome apagado no Sair e trava do envio por código); resta 1 equivalente (descartar resposta tardia no `ChatApp` é redundante com o reducer). Os testes de DOM ficam em arquivos `.tsx` com `// @vitest-environment jsdom`; o restante roda em Node. O `server-only` é trocado por um módulo vazio no Vitest (`tests/stub-server-only.ts`). O fluxo real no navegador continua sendo conferido à mão com Chrome headless (seção 9); Playwright ficou de fora por custo (ADR-0019). Qualidade: `npm run lint`, `npm run typecheck`, `npm run build`, `npm audit`.

O ESLint usa `typescript-eslint`, `@next/eslint-plugin-next`, `react-hooks` e `jsx-a11y` em vez do `eslint-config-next`, cujos plugins de React não aceitam o ESLint 10 (o 9 está sem suporte). O TypeScript fica em 6.0: o `typescript-eslint` ainda não aceita o 7. O `eslint-plugin-jsx-a11y` 6.10 declara suporte só até o ESLint 9; `overrides` no `package.json` aceita o 10 e as regras rodam sem erro (revisar quando sair versão com suporte).

## 9. Containerização e itens não testados

- **Imagem (`frontend/Dockerfile`):** sem `public/` (a interface não tem arquivos estáticos próprios), então o Dockerfile não copia essa pasta; se surgir, adicionar `COPY --from=build /app/public ./public`.
- **Imagem (`frontend/Dockerfile`), #39:** `node:24.24.0-slim` multi-stage com o build standalone, usuário `node`, código do `root` (só leitura), sem npm nem yarn na imagem final e `HEALTHCHECK` na página.
- **Verificado:** build e execução isolada (Docker no WSL): `healthy`, `503` tratado sem a `agent-api`. Fora do Docker, o servidor standalone contra a `agent-api` real com LLM, MCP e memórias falsos.
- **Não testado e como validar manualmente** (conferir a cada entrega que mexa no frontend):
  1. Stack real (Ollama, MCP, `study-api`, Redis): subir como em [execucao-windows.md](../execucao-windows.md), depois `npm run dev` em `frontend/` e `POST http://127.0.0.1:3000/api/chat` e `GET /api/progress?user_id=<id>`.
  2. Compose, com `AGENT_API_URL=http://agent-api:8000` (#44).
  3. Interface no navegador com a stack real e LLM real (o cadastro pelo formulário depende de o tutor chamar `create_user` com os dados da mensagem): o fluxo do aceite (cadastro pela conversa, pedir questão, resposta corrigida) depende do modelo; validar manualmente. O painel é da #41.
  4. **Imagem Docker** com `proxy.ts`, o nonce e as páginas dinâmicas (#42): **construída e executada na #44** (`docker compose build`/`up`): fica `healthy`, serve `/login` com a CSP e os cabeçalhos da seção 5.3 e o proxy até a `agent-api` responde (404 de aluno inexistente). Falta conferir o fluxo completo de conversa com LLM. Validar: `docker build -t tutor-frontend frontend/`, subir com `AGENT_API_URL` válida e conferir `curl -I http://127.0.0.1:3000/login` (deve trazer `content-security-policy` com um nonce diferente a cada chamada e os cabeçalhos da seção 5.3) e o `HEALTHCHECK` `healthy`.
  5. **E2E visual** (não há Playwright na suíte): com a stack no ar, abrir `http://127.0.0.1:3000/login` em um Chrome ou Edge com as ferramentas de desenvolvedor abertas (aba Console): cadastrar-se, conversar, abrir o painel; **não deve aparecer nenhuma violação de Content Security Policy** nem erro vermelho (um 404 de `favicon.ico` é esperado). Repetir em 360 px (modo dispositivo) e com `prefers-color-scheme` claro e escuro.
  6. **Leitor de tela:** NVDA (Windows) ou VoiceOver (macOS) com o Chrome: a lista de mensagens é anunciada ao chegar a resposta (`role="log"`), "o tutor está digitando" e os erros são anunciados (`role="status"` e `role="alert"`), os campos têm rótulo, o painel lateral é alcançável pelo teclado (Tab) e o estado dos tópicos do cronograma é lido como texto. O `axe-core` não substitui essa conferência.
  7. **Limite de tentativas em várias instâncias ou atrás de proxy:** com `RATE_LIMIT_TRUST_PROXY=true` atrás do proxy real, enviar 12 requisições seguidas a `/api/progress?user_id=qualquer` de dois endereços diferentes e conferir que só o que estourou recebe `429`. Em Compose com mais de uma réplica, o limite efetivo é multiplicado (seção 5.3).
  8. **HTTPS:** onde houver TLS, acrescentar `Strict-Transport-Security` e `upgrade-insecure-requests` (hoje fora, porque o ambiente local é HTTP).

**Ajustes da revisão (#42):** limite de 404 desligado sem proxy confiável; item mais à direita de `X-Forwarded-For`; `no-restricted-syntax` para `import()`; `interest-cohort` fora do `Permissions-Policy`. Conferido no navegador e por `curl`: sem proxy confiável, 13 códigos inexistentes de um cliente não geram 429 e um código válido logo depois responde 200; com proxy confiável, 15 consultas variando só o primeiro item de `X-Forwarded-For` são barradas no 11º; o console do Chrome não registra aviso de `Permissions-Policy`.

**Verificado na #42 (Chrome headless, `next start`, `study-api` REAL e `agent-api` FALSA):** `curl -I` em `/login` e em `/api/progress` traz os seis cabeçalhos fixos; só a página traz a CSP, e o nonce muda a cada chamada; cadastro, chat e painel funcionam sob a CSP (11 scripts com nonce, 0 sem, barras do painel com largura aplicada) e o console não registra nenhuma violação em uso normal (o único registro é o bloqueio, esperado, de pôr a própria página num `iframe`: `frame-ancestors 'none'`); o único erro de rede é `favicon.ico` (404, sem ícone no projeto); (com proxy confiável) 13 consultas seguidas a códigos inexistentes dão 10 respostas 404 e depois 429 com `Retry-After: 60`, e 34 POSTs seguidos ao chat dão 429 a partir do limite; `.next/static` sem URL interna nem segredo.

**Verificado na #41 (Chrome headless, `study-api` REAL com SQLite, `agent-api` FALSA que cria o aluno, responde questões e finaliza simulados na `study-api` real):** aluna sem dados (zeros, "sem dados", "sem respostas", "Nenhuma revisão vencida", "Faltam 19 dias"); depois de 4 respostas o total e o domínio mudam sem recarregar a página; com um simulado de domínio e um completo finalizados e outro completo em andamento, o painel mostra o histórico (nota estimada, "Não aprovado", faixas) e "Tempo restante: 1 h 29 min"; `axe-core` com 0 violações e 0 incompletas em desktop e 360 px, claro e escuro; um único `<main>` e sem rolagem horizontal. Não conferido no navegador: prova passada e prova hoje (só por teste de renderização, o servidor recusa data passada), faixa "forte" e "atenção" no histórico real e prazo vencido.

**Verificado na #133 (Chrome headless, `study-api` REAL com SQLite, `agent-api` FALSA que cria o aluno e responde questões na `study-api` real):** cadastro pelo formulário com prova em 20 dias gera 3 semanas e 19 tópicos a estudar; depois de 4 respostas em armazenamento o resumo passa a "1 para revisar · 18 a estudar" e o tópico sobe para o topo como "Revisar, acerto de 25% em 4 respostas"; `axe-core` com 0 violações no painel (desktop e 360 px, claro). Não conferido no navegador: o estado de erro do cronograma (só por teste de renderização).

**Verificado na #131 (Chrome headless, `next start`, agent-api falsa):** painel à esquerda e chips no desktop; chip envia a mensagem pronta, mostra "digitando" e some após a resposta; foco volta ao campo e a lista rola ao fim; em 360 px o painel vira aba (chat oculta o painel e vice-versa) sem rolagem horizontal; "Nova conversa" traz os chips de volta; "Sair" apaga código e nome. Capturas de tela guardadas fora do repositório (no relatório do PR). Após a revisão: chip com agent-api em 503 devolve o texto ao campo; entrar por código com nome de outro aluno guardado limpa o nome; `axe-core` com 0 violações nas telas acima.

**Verificado na #129 (mesmo método):** `/` sem código leva a `/login`; erros por campo com foco no primeiro; resposta do tutor sem `user_id` aparece como texto (sem HTML); cadastro grava o código, entra no chat e o campo do chat o mostra; "Sair" apaga o código e volta ao login; código inexistente mostra o erro e código existente entra; `/login` com código vai para `/`; sem rolagem horizontal em 360 px.

**Verificado na #40 (Chrome headless via CDP, `next start`, `agent-api` falsa):** campo vazio no início; "digitando" durante a espera; `user_id` criado no campo e no `localStorage` e mantido após recarregar; aviso "Cadastro feito. Anote seu código"; badges; foco no campo após a resposta; `reply` com `<img onerror>`, `<b>` e link Markdown exibido como texto (0 `img`/`a`/`b` no DOM); rolagem no fim; "Nova conversa" zera lista e thread; sem rolagem horizontal em 360 px; com a `agent-api` fora do ar, alerta "tutor indisponível", pergunta fora da lista e texto mantido no campo.

## 10. Decisões relacionadas

D-01, D-22, D-24, D-38; [ADR-0008](../adr/0008-estilo-interno-clean-hexagonal.md); [ADR-0018](../adr/0018-cronograma-calculado-pela-study-api-dentro-do-progresso.md); [ADR-0019](../adr/0019-camadas-por-lint-cabecalhos-de-seguranca-e-limite-de-tentativas-no-frontend.md).
