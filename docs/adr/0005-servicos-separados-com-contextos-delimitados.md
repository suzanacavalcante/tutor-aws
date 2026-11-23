# ADR-0005: Serviços separados, um por contexto delimitado, em vez de monólito modular

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** proposta da issue #7; a separação já consta do ROADMAP, da especificação e do RC-01; os contextos foram confirmados na issue #4 (PD-07), sujeitos à aprovação do responsável; aceito pelo responsável em 2026-11-23
- **Aceite:** decidido pelo responsável em 2026-11-23: alternativa A (serviços separados, um por contexto) confirmada como está escrita.

## Contexto

O domínio tem quatro contextos delimitados: **Estudo** (`study-api`), **Conversa** (`agent-api`), **Integração** (`mcp-server`) e **Apresentação** (`frontend`) ([contextos-delimitados.md](../dominio/contextos-delimitados.md#3-os-contextos)). A pergunta é se cada um vira um serviço (processo e imagem) ou se o lado Python seria um **monólito modular**, com os contextos como pacotes. A análise de forças, custos e do que mudaria já foi feita na [seção 9 do contextos-delimitados.md](../dominio/contextos-delimitados.md#9-justificativa-serviços-separados-e-quando-um-monólito-modular-bastaria); este ADR **não a repete**, resume o essencial e registra a decisão. Escala-alvo: 1 a 3 alunos (DS-01); equipe de uma pessoa (PD-16); sem alta disponibilidade (RNF-26).

## Decisão

Adotamos **serviços separados, um por contexto**, com portas fixas (RC-06) e sem código nem schema de domínio compartilhado (PD-14, FN-06): `study-api` (Estudo), `agent-api` (Conversa), `mcp-server` (Integração, camada anticorrupção) e `frontend` (Apresentação). As forças decisivas, nesta ordem: (1) o isolamento estrutural do gabarito, pois só o processo do Estudo enxerga `correct_keys` (RNF-01, T-01), **com força plena só se as credenciais do banco forem separadas (D-21)**; (2) o determinismo do Estudo, testável sem I/O, contra o não determinismo da Conversa (RNF-15, RNF-17); (3) falhas independentes (RNF-08, RNF-09, RNF-10); (4) o MCP exige um servidor de tools (RC-01, [ADR-0002](0002-mcp-como-camada-de-tools.md)); (5) o objetivo de portfólio: fronteiras de DDD visíveis (RNF-27). A fronteira Estudo e Conversa é a mais bem justificada; a Conversa e Integração é a mais fraca do ponto de vista de domínio (seção 9.4).

## Alternativas consideradas

### Alternativa A: serviços separados, um por contexto (adotada)

- **Prós:** as forças acima; transações do Estudo não cruzam a fronteira (`Attempt`, `ReviewState` e `MockExam` ficam todos no Estudo), então não há consistência distribuída; cada serviço tem testes herméticos com fakes.
- **Contras:** custos 1 a 5 da seção 9.2 (sete peças no compose, salto de rede, falhas distribuídas, contratos duplicados, operação por uma pessoa).

### Alternativa B: monólito modular no lado Python mais o frontend

- **Prós:** menos peças (um deploy), sem salto de rede nem contratos duplicados, sem timeouts entre contextos; mais simples de operar por uma pessoa e de depurar; cabe na escala de 1 a 3 alunos.
- **Contras:** perde o isolamento por processo do gabarito, que teria de ser compensado por regra de dependência (fitness function) e permissão de banco; o MCP deixaria de ser necessário (conflita com o RC-01) ou viraria só um adaptador interno; o objetivo de portfólio de mostrar a separação perde força. As fronteiras, o modelo publicado e a ACL **seriam as mesmas**; mudaria o meio (chamada de função em vez de HTTP e MCP).

### Alternativa C: intermediária, `study-api` isolada e um único serviço para Conversa e Integração

- **Prós:** mantém o isolamento mais importante (Estudo contra Conversa) com um serviço a menos e sem o salto MCP interno entre Conversa e Integração.
- **Contras:** a camada anticorrupção vira parte da Conversa; o RC-01 e o RNF-10 (o servidor de tools sobe separado e a `agent-api` sobe sem bloqueio) perdem o sentido; a mudança exigiria rever o ADR-0002 e o RC-01. É a alternativa mais forte contra a escolhida e a primeira a considerar se o custo operacional pesar.

## Consequências

### Positivas

- Fronteiras explícitas, contratos publicados (CT-01 a CT-04) e uma narrativa de arquitetura para entrevista.
- Degradação por serviço, como descrita no [system design](../arquitetura/system-design.md#5-falhas-e-degradação).
- O desenho passa a servir de base para uma evolução para a nuvem sem refatorar fronteiras ([ADR-0011](0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md), aceito: a AWS é material de estudo, nada implantado).

### Negativas

- **Custo operacional real:** sete serviços no compose (`postgres`, `redis`, `langfuse` se mantido, `study-api`, `mcp-server`, `agent-api`, `frontend`) para uma pessoa e 1 a 3 alunos; mais build, mais healthchecks, mais ordem de subida (RNF-20).
- **Latência de rede:** um salto a mais por turno (Conversa, Integração, Estudo); a segurança prevalece sobre a latência (T-01), com cada ida e volta de tool até 0,5 s (RNF-14).
- **Consistência e falha distribuída:** timeouts, retries só em leituras, tradução de erro e tools ainda não carregadas (P-03, RNF-09, RNF-10); evitar consistência distribuída depende de a gravação de uma resposta continuar sendo uma transação **única no Estudo** (RNF-06).
- **Contratos duplicados** (`QuestionPublic`, `ProgressOut`, `ChatResponse` em até quatro lugares): risco de deriva, mitigado por testes de contrato (#14, #28), não eliminado.
- **O isolamento é parcial até a D-21:** com o mesmo banco e as mesmas credenciais, o processo do Tutor poderia ler a tabela de questões; hoje só a convenção (PD-14) o impede (HR-05).
- **A fronteira Conversa e Integração e a RL-04** (progresso pela `agent-api`, fora da camada anticorrupção, D-20) ainda estão em aberto.
- **Pode ser desproporcional:** se o objetivo mudar para só entregar a funcionalidade, o monólito modular (B) ou a variante C bastariam. Gatilho para revisitar: o custo operacional atrapalhar o desenvolvimento ou o MCP deixar de ser exigido.

### Riscos

- **Deriva de contrato** entre serviços: testes de contrato em cada fronteira.
- **Complexidade operacional** acima do valor: acompanhar na revisão final de débito técnico (issue #49).

## Links

- **Requisitos:** [RC-01, RC-06, RNF-01, RNF-10, RNF-15, RNF-17, RNF-20, RNF-26, RNF-27, T-01](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** todos os serviços; [contextos-delimitados.md, seções 4, 8 e 9](../dominio/contextos-delimitados.md#9-justificativa-serviços-separados-e-quando-um-monólito-modular-bastaria); [hld.md](../hld.md)
- **ADRs relacionados:** [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), [ADR-0002](0002-mcp-como-camada-de-tools.md), [ADR-0008](0008-estilo-interno-clean-hexagonal.md) (estilo **dentro** de cada serviço), [ADR-0011](0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md); dúvidas [D-20, D-21](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
