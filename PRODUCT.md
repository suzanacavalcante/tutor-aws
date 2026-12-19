# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Pessoa que se prepara para o exame AWS Certified Cloud Practitioner (CLF-C02), em português do Brasil, estudando sozinha, em sessões curtas e repetidas, no computador ou no celular. Vai ao Tutor para tirar dúvidas sobre serviços, resolver questões, ver o que errou e saber se está pronta para a prova. Pode ser iniciante ou ter alguma experiência (nível `iniciante` ou `intermediario`).

Secundários: quem responde pelo projeto (revisa e aprova) e avaliadores de portfólio, que precisam entender as decisões de arquitetura. [inferido de docs/requisitos.md, seção 1]

## Product Purpose

Tutor virtual em chat para estudar para o CLF-C02. O LLM conversa e explica; a Study API é a fonte única da verdade (escolhe questões, corrige, guarda progresso). Sucesso: o aluno consegue, só pelo chat, se cadastrar, pedir questão, responder, ver a correção e acompanhar o progresso, com confiança de que a correção é exata.

## Positioning

A correção e o gabarito nunca passam pelo LLM: só saem depois de o aluno responder, e vêm da Study API. Um chatbot genérico não pode afirmar isso.

## Operating Context

- Entrada sem senha: o aluno se identifica por um código (`user_id`) mostrado no cadastro; código perdido não se recupera no MVP (D-55).
- Cadastro pelo chat (D-01), sem endpoint novo; a tela de login monta a mensagem.
- Frontend (Next.js) fala só com as rotas de proxy; a `agent-api` está atrás.
- Uso em sessões de estudo: ler explicações longas, responder questões, voltar no dia seguinte.

## Capabilities and Constraints

- Idioma: português do Brasil. Termos de serviços AWS ficam em inglês (S3, IAM).
- Respostas do tutor são texto não confiável: sem HTML, sem Markdown com imagem ou link automático (AM-22).
- Tela principal: painel lateral à esquerda e chat ao centro; no celular o painel vira aba; chips de início de conversa acima do campo (decisão de 2026-12-19, issue #131).
- O conteúdo do painel (progresso) é da #41; o cartão de questão com alternativas clicáveis é da #132; o cronograma de estudo, da #133.
- Em aberto: marca, logotipo, tom de voz definitivo (ver Brand Commitments).

## Brand Commitments

Nome: Tutor AWS. Não há identidade visual, logotipo nem voz definidos no repositório. Premissa registrada para confirmação: tom acolhedor e direto, tratamento por "você", sem gírias nem emojis; o produto não usa a identidade visual da AWS (projeto independente, sem vínculo com a Amazon).

## Evidence on Hand

Requisitos em `docs/requisitos.md`, domínio em `docs/dominio/`, LLD em `docs/lld/frontend.md`. Não há depoimentos, métricas de uso nem pesquisa com alunos: não inventar.

## Product Principles

1. A confiança vem da correção exata: a interface deixa claro o que é explicação do tutor e o que é correção do sistema.
2. Ler vem antes de decorar: explicações longas precisam de leitura confortável.
3. O aluno sempre sabe onde está: quem é, em que conversa, o que o tutor está fazendo e o que deu errado.
4. Sem senha, o código é a chave: o aviso "anote seu código" nunca some do caminho.
5. Honestidade sobre o que ainda não existe: estado vazio explica, não finge dados.

## Accessibility & Inclusion

Mínimo WCAG 2.1 AA: contraste, foco visível, navegação por teclado, `aria-live` para mensagens, respeito a `prefers-reduced-motion` e `prefers-color-scheme`. Responsivo até 360 px. Público brasileiro, texto em pt-BR.
