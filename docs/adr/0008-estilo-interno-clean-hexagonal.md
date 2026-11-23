# ADR-0008: Estilo interno Clean/Hexagonal em todos os serviços

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** decidido pelo responsável em 2026-11-23: **alternativa C (Clean/Hexagonal completo em todos os serviços)**, aceitando camadas vazias; proposta da issue #5 (que recomendava a alternativa D, Clean só na study-api)

## Contexto

A study-api guarda as regras de negócio (`rules.py`) e a fonte única da verdade; o LLM nunca decide questão, correção nem nota (RC-04). O RNF-15 exige regras puras e domínio sem `fastapi` nem `sqlalchemy`, o RNF-22 pede Clean/Hexagonal verificável e memória longa atrás de uma porta, e o RNF-01 exige que o schema público não tenha o gabarito. A equipe é de uma pessoa (PD-16) e há trade-off declarado entre testabilidade e simplicidade (T-05). A agent-api, o mcp-server e o frontend não têm **agregado** de domínio (PD-15; [contextos-delimitados.md, seção 2](../dominio/contextos-delimitados.md#2-como-os-contextos-foram-confirmados)), mas **têm regras próprias**, que não são regras do domínio do estudo: na agent-api, as guardas de ação (propostas, D-27), a política da memória (janela e TTL, RF-17, RNF-24) e a orquestração do turno; no mcp-server, a tradução de erro, a política de repetição só em leituras (P-03) e a identidade (FN-04). Comparação dos estilos em [estilo-arquitetural.md](../arquitetura/estilo-arquitetural.md).

Numeração: a issue #7 reserva o ADR-0008 para esta decisão; os ADR-0001 a 0007, 0009 e 0010 são escritos pela mesma issue (#7).

## Decisão

**Decidido pelo responsável em 2026-11-23:** adotamos **Clean/Hexagonal em todos os serviços**, com as mesmas quatro pastas (`domain`, `application`, `infrastructure`, `api`) e a **mesma regra de dependência**, apontando para dentro, em `study-api`, `agent-api`, `mcp-server` e `frontend` (no frontend, adaptadas ao Next.js: proposta, D-38). A study-api segue verificada por fitness function (F1-14, #24); como verificar nos outros serviços e em qual issue é a [D-24](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto). **Camadas vazias são aceitas** onde o serviço ainda não tem o que pôr nelas. O que cada camada contém em cada serviço está em [estilo-arquitetural.md, seção 4](../arquitetura/estilo-arquitetural.md#4-decisão) e as pastas finais, na [seção 5](../arquitetura/estilo-arquitetural.md#5-estrutura-de-pastas-final); o que ainda não está definido (sobretudo no frontend, e se as camadas vazias nascem de início ou sob demanda) é a [D-38](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto).

Por quê (argumento do responsável): os três serviços também têm regras próprias, e uma estrutura uniforme, com a mesma regra de dependência, facilita testar essas regras sem framework, trocar as bordas (Redis, Mem0, LLM, HTTP) e navegar entre serviços. Os casos de uso ficam um por arquivo em `application`.

## Alternativas consideradas

### Alternativa A: Vertical Slice em todos os serviços

- **Prós:** menos cerimônia; mudar uma funcionalidade toca poucos arquivos.
- **Contras:** não há camada de domínio a verificar, então o RNF-15 só valeria por disciplina; a regra pode duplicar entre fatias.

### Alternativa B: Onion

- **Prós:** domínio protegido, com o mesmo efeito de dependência.
- **Contras:** mais camadas nominais (serviços de domínio e de aplicação) do que o projeto precisa; sem ganho sobre o Clean para este escopo.

### Alternativa C: Clean/Hexagonal completo em todos os serviços (adotada)

- **Prós:** uniformidade entre serviços; a regra de dependência e a fitness function valem em todos; as regras próprias de agent-api e mcp-server (guardas, política de memória, tradução de erro, repetição) ficam em `domain` puro, testável sem framework; bordas trocáveis por portas.
- **Contras:** camadas vazias e mais arquivos e cerimônia onde há pouca regra (T-05); no frontend (Next.js), a divisão em camadas disputa espaço com a convenção do framework (App Router); ver consequências negativas.

### Alternativa D: Clean/Hexagonal só na study-api e estrutura enxuta nos demais (a proposta original da issue #5, não escolhida)

- **Prós:** estrutura proporcional ao que cada serviço faz; menos arquivos; abstração só onde há borda externa trocável (portas `ShortMemory` e `LongMemory`).
- **Contras:** estilos diferentes entre serviços; a regra de dependência dos outros serviços ficaria só por convenção; as regras próprias da agent-api e do mcp-server ficariam misturadas ao código de framework.

### Alternativa E: sem estilo definido (módulos livres)

- **Prós:** custo zero agora.
- **Contras:** o RNF-15 e o RNF-22 ficam sem como verificar; o risco é o framework invadir as regras.

## Consequências

### Positivas

- `rules.py` e os casos de uso testáveis sem banco, rede nem framework (RNF-15, RNF-17), e o mesmo vale para as regras da agent-api e do mcp-server.
- Dependência verificável por script (a definir fora da study-api: D-24); o schema público é separado da entidade com `correct_keys` (RNF-01).
- A transação atômica de `Attempt` e `ReviewState` fica no caso de uso, por uma porta `UnitOfWork` (RNF-06).
- Um só vocabulário de camadas nos quatro serviços; a regra de dependência é a mesma.

### Negativas

- **Camadas vazias** nos serviços com pouca regra (hoje, o mcp-server tem três módulos de código planejados e o frontend não tem regra de domínio): arquivos e pastas que existem só para manter a estrutura.
- **Mais arquivos e cerimônia** (portas, casos de uso, mapeamentos) em serviços pequenos, para uma pessoa (PD-16, T-05).
- **Tensão no frontend:** o Next.js (App Router) já impõe uma estrutura; encaixar quatro camadas nela não está definido (D-38), e o risco é brigar com o framework.
- Mapeamento ORM <-> entidade duplica campos nos cinco agregados da study-api.
- **Diverge de requisitos escritos:** o RNF-22 e o RC-05 dizem "Study API em Clean/Hexagonal"; precisam ser revisados (D-39), sem edição de `requisitos.md` neste PR.
- **O ADR muda o que a issue #5 propôs** (e que o PR da #5 já mesclou): os textos de `estilo-arquitetural.md` e dos documentos vizinhos foram ajustados no mesmo PR da #7.

### Riscos

- A regra só vale se for verificada: a #24 cobre apenas parte da regra do `domain` da study-api; o import de `application` pelo `domain`, a regra de `application`, a regra entre `infrastructure` e `api` e as regras dos outros três serviços não estão no escopo atual (D-24). Mitigação: ampliar a #24 ou abrir issue própria; até lá, revisão de PR.
- Cerimônia crescente (portas demais). Mitigação: portas só onde há borda externa ou regra (T-05).
- O LangGraph, o FastMCP e o Next.js são frameworks que atravessam camadas; onde ficam em cada serviço está em aberto (D-38).
- Pydantic no domínio ainda não decidido (D-23).

## Links

- **Requisitos:** [RC-05, RNF-01, RNF-06, RNF-15, RNF-22 e T-05](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** study-api, agent-api, mcp-server, frontend; LLDs por serviço (templates em [lld/](../lld/0000-template.md)); [estilo-arquitetural.md](../arquitetura/estilo-arquitetural.md)
- **ADRs relacionados:** [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md) (serviços separados) define as fronteiras que esta decisão supõe; [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md) (grafo da `agent-api`); dúvidas [D-23, D-24, D-38 e D-39](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
