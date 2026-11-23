# ADR-0008: Estilo interno Clean/Hexagonal na study-api e estrutura enxuta nos demais serviços

- **Status:** proposto
- **Data:** 2026-11-21
- **Decisores:** responsável do projeto (aprovação pendente); proposta da issue #5

## Contexto

A study-api guarda as regras de negócio (`rules.py`) e a fonte única da verdade; o LLM nunca decide questão, correção nem nota (RC-04). O RNF-15 exige regras puras e domínio sem `fastapi` nem `sqlalchemy`, o RNF-22 pede Clean/Hexagonal verificável e memória longa atrás de uma porta, e o RNF-01 exige que o schema público não tenha o gabarito. A equipe é de uma pessoa (PD-16) e há trade-off declarado entre testabilidade e simplicidade (T-05). O mcp-server e o frontend não têm regra de negócio (PD-15) e a agent-api não tem agregado de domínio ([contextos-delimitados.md, seção 2, item 3](../dominio/contextos-delimitados.md#2-como-os-contextos-foram-confirmados)). Comparação completa em [estilo-arquitetural.md](../arquitetura/estilo-arquitetural.md).

Numeração: a issue #7 reserva o ADR-0008 para esta decisão; os ADR-0001 a 0007, 0009 e 0010 são escritos pela mesma issue (#7).

## Decisão

Adotaremos **Clean/Hexagonal pragmático** na study-api, em quatro pastas (`domain`, `application`, `infrastructure`, `api`), com a **regra de dependência** apontando para dentro, verificada por fitness function (F1-14, #24). Nos demais serviços, estrutura enxuta: agent-api plana com as portas `ShortMemory` e `LongMemory`; mcp-server em `config`, `client` e `server`; frontend na convenção do Next.js. Os casos de uso ficam um por arquivo em `application`. As pastas finais estão na [seção 5](../arquitetura/estilo-arquitetural.md#5-estrutura-de-pastas-final) do documento.

Por quê: a regra de dependência é o único critério dos RNFs que exige camadas (domínio verificável sem framework, borda trocável, schema separado da entidade); fora da study-api não há regra de negócio a proteger, e camadas só somariam arquivos.

## Alternativas consideradas

### Alternativa A: Vertical Slice em todos os serviços

- **Prós:** menos cerimônia; mudar uma funcionalidade toca poucos arquivos.
- **Contras:** não há camada de domínio a verificar, então o RNF-15 só valeria por disciplina; a regra pode duplicar entre fatias.

### Alternativa B: Onion

- **Prós:** domínio protegido, com o mesmo efeito de dependência.
- **Contras:** mais camadas nominais (serviços de domínio e de aplicação) do que o projeto precisa; sem ganho sobre o Clean para este escopo.

### Alternativa C: Clean/Hexagonal completo em todos os serviços

- **Prós:** uniformidade entre serviços.
- **Contras:** agent-api, mcp-server e frontend não têm regra de negócio; as camadas seriam vazias (over-engineering, T-05).

### Alternativa D: sem estilo definido (módulos livres)

- **Prós:** custo zero agora.
- **Contras:** o RNF-15 e o RNF-22 ficam sem como verificar; o risco é o framework invadir as regras.

## Consequências

### Positivas

- `rules.py` e os casos de uso testáveis sem banco, rede nem framework (RNF-15, RNF-17).
- Dependência verificável por script; o schema público é separado da entidade com `correct_keys` (RNF-01).
- A transação atômica de `Attempt` e `ReviewState` fica no caso de uso, por uma porta `UnitOfWork` (RNF-06).
- Estruturas diferentes por serviço, proporcionais ao que cada um faz.

### Negativas

- Mapeamento ORM <-> entidade duplica campos nos cinco agregados.
- Mais arquivos na study-api do que um CRUD direto sobre o ORM.
- Estilos diferentes entre serviços exigem lembrar a regra de cada um (mitigado pela tabela do documento).

### Riscos

- A regra só vale se for verificada: a #24 cobre apenas parte da regra do `domain`; o import de `application` pelo `domain`, a regra de `application`, a regra entre `infrastructure` e `api` e as regras dos outros serviços não estão no escopo atual (D-24). Mitigação: ampliar a #24 ou revisar no PR.
- Cerimônia crescente (portas demais). Mitigação: portas só onde há borda externa ou regra (T-05).
- Pydantic no domínio ainda não decidido (D-23).

## Links

- **Requisitos:** [RC-05, RNF-01, RNF-06, RNF-15, RNF-22 e T-05](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** study-api, agent-api, mcp-server, frontend; LLDs por serviço (templates em [lld/](../lld/0000-template.md))
- **ADRs relacionados:** [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md) (serviços separados, proposto) define as fronteiras que esta decisão supõe; [ADR-0006](0006-langgraph-com-grafo-de-3-nos.md) (grafo da `agent-api`)
