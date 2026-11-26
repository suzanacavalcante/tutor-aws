# Domínio

Artefatos de DDD do Tutor AWS: descoberta do domínio antes de modelar o código. Diagramas em Mermaid (convenção em [../README.md](../README.md)). Documentação em português (RC-08).

## Índice

| Documento | Propósito | Issue | Estado |
|---|---|---|---|
| [storytelling.md](storytelling.md) | Domain Storytelling: 6 histórias (cadastro e data da prova, responder e ser corrigido, simulado e resultado por domínio, e 3 variações ou complementos), com atores, atividades, objetos de trabalho e o papel do Tutor (LLM) vs. Study API | #3 | pronto para revisão |
| [event-storming.md](event-storming.md) | Event Storming simplificado: eventos (laranja), comandos, atores, políticas, modelos de leitura, sistemas externos, hot spots; cada evento aponta para o comando, endpoint ou tool que o dispara | #3 | pronto para revisão |
| [glossario.md](glossario.md) | Linguagem ubíqua: definição, nome no código (EN) e sinônimos proibidos de cada termo; termos ambíguos; nomes dos contratos | #3 | pronto para revisão |
| [agregados-e-invariantes.md](agregados-e-invariantes.md) | Agregados candidatos e invariantes, com critério de teste e a issue F1-xx que deve cobri-los (entrada para os testes da Fase 1) | #3 | pronto para revisão |
| [duvidas-em-aberto.md](duvidas-em-aberto.md) | Perguntas em aberto (para o refinamento) e premissas assumidas | #3 | pronto para revisão |
| [contextos-delimitados.md](contextos-delimitados.md) | Contextos delimitados (Estudo, Conversa, Integração e Apresentação), Context Map, modelo publicado, regras de fronteira, termos com sentido diferente por contexto e mapeamento dos serviços do compose | #4 | pronto para revisão |

Os documentos da #3 antecipavam os contextos como "candidato"; a #4 os confirmou em [contextos-delimitados.md](contextos-delimitados.md), e as colunas de contexto dos outros documentos passaram a se chamar "Contexto".

## Ordem de leitura

1. [glossario.md](glossario.md): o vocabulário.
2. [storytelling.md](storytelling.md): as histórias, na linguagem do domínio.
3. [event-storming.md](event-storming.md): o que acontece, o que dispara e onde estão as dúvidas.
4. [agregados-e-invariantes.md](agregados-e-invariantes.md): as regras que viram teste.
5. [contextos-delimitados.md](contextos-delimitados.md): onde ficam as fronteiras, quem depende de quem e o que atravessa cada uma.
6. [duvidas-em-aberto.md](duvidas-em-aberto.md): o que ainda precisa de decisão.

## Rótulos de apoio usados neste diretório

| Prefixo | Significado | Onde |
|---|---|---|
| EV-NN | Evento de domínio | [event-storming.md](event-storming.md) |
| CM-NN | Comando | [event-storming.md](event-storming.md) |
| PO-NN | Política | [event-storming.md](event-storming.md) |
| RM-NN | Modelo de leitura | [event-storming.md](event-storming.md) |
| EX-NN | Sistema externo | [event-storming.md](event-storming.md) |
| HS-NN | Hot spot (ponto de atenção) | [event-storming.md](event-storming.md) |
| AG-NN | Agregado candidato | [agregados-e-invariantes.md](agregados-e-invariantes.md) |
| NM-NN | Nota de modelagem | [agregados-e-invariantes.md](agregados-e-invariantes.md) |
| INV-NN | Invariante | [agregados-e-invariantes.md](agregados-e-invariantes.md) |
| D-NN | Pergunta em aberto | [duvidas-em-aberto.md](duvidas-em-aberto.md) |
| PD-NN | Premissa de domínio | [duvidas-em-aberto.md](duvidas-em-aberto.md) |
| BC-NN | Contexto delimitado | [contextos-delimitados.md](contextos-delimitados.md#1-visão-geral) |
| RL-NN | Relacionamento do Context Map | [contextos-delimitados.md](contextos-delimitados.md#41-relacionamentos) |
| CT-NN | Modelo publicado (contrato) de um contexto | [contextos-delimitados.md](contextos-delimitados.md#5-modelo-publicado-contratos) |
| FN-NN | Regra de fronteira ("nunca atravessa") | [contextos-delimitados.md](contextos-delimitados.md#6-o-que-nunca-atravessa-a-fronteira) |
| TM-NN | Termo com sentido diferente por contexto | [contextos-delimitados.md](contextos-delimitados.md#7-mesma-palavra-contextos-diferentes) |

São rótulos de apoio, como os P-NN, Q-NN e T-NN de [../requisitos.md](../requisitos.md): não substituem os IDs estáveis RF, RNF, RN, RC e QA, que continuam sendo a fonte da rastreabilidade no [DAS](../das.md) (issue #10).

## Como manter

- Um termo novo entra primeiro em [glossario.md](glossario.md), com o nome no código e os sinônimos proibidos; só depois aparece em requisito, código ou prompt.
- Um evento ou comando novo entra em [event-storming.md](event-storming.md) com o endpoint ou a tool que o dispara.
- Uma invariante nova entra em [agregados-e-invariantes.md](agregados-e-invariantes.md) com o critério de teste e a issue que a cobre.
- Uma dúvida resolvida sai de [duvidas-em-aberto.md](duvidas-em-aberto.md) e vira requisito, ADR ou LLD; registre onde.
- Uma mudança de contrato entre contextos (endpoint, tool ou rota) entra no [modelo publicado](contextos-delimitados.md#5-modelo-publicado-contratos), junto da regra de fronteira que ela afeta.
