# ADR-0015: Rascunhos de questões gerados por LLM, com revisão humana obrigatória

- **Status:** aceito (2026-11-26, por quem responde pelo projeto)
- **Data:** 2026-11-25
- **Decisores:** direção de quem responde pelo projeto (2026-11-25, na conversa registrada na [issue #80](https://github.com/suzanacavalcante/tutor-aws/issues/80): "eu quero perguntas boas no banco de questões"; o LLM escreve rascunhos fora do chat, com critério escrito, LLM revisor e aprovação humana por PR). Desenho (onde a ferramenta fica, o marcador de rascunho, o que o revisor faz): proposta do docs-architect, revisada e aprovada pelo Tech Lead em 2026-11-26. Aceito por quem responde pelo projeto em 2026-11-26, no PR #81 ("Confirmo", em resposta à lista de recomendações do Tech Lead), junto com as decisões D-59 a D-64.
- **Relação:** complementa o [ADR-0010](0010-banco-de-questoes-curado-e-original-com-source-ref.md) (aceito, não editado; defasagem registrada em [docs/README.md](../README.md#defasagens-conhecidas-de-documentos-aceitos)).

## Contexto

O banco é finito: o lote 1 (#18) tem pelo menos 65 questões e a meta do lote 2 (#76) é de pelo menos 130 (RF-03, D-58). Depois de alguns simulados completos, o aluno reencontra questões já respondidas e a nota estimada sobe sem aprendizado (RF-32). A autoria e a revisão são de uma pessoa e já são o maior custo do banco (ADR-0010, consequências negativas). O ADR-0010 deixou em aberto o uso de um LLM "só para rascunhar" ("não é decidido aqui") e rejeitou duas formas de usá-lo: gerar em tempo de execução (alternativa B) e publicar sem revisão (alternativa C). A regra de ouro continua valendo ([ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md), RC-04, RNF-02): o LLM nunca inventa questão, gabarito nem nota que chegue ao aluno.

## Decisão

Adotaremos **rascunhos de questões escritos por um LLM, fora do produto, que só entram no banco depois de aprovação humana por PR** (RN-12). Nenhuma exceção:

1. **Ferramenta de rascunhos fora dos quatro serviços.** Um comando de quem mantém o banco (`tools/question-drafts/`, executado na máquina dessa pessoa) recebe domínio, tópico (lista fechada, D-12) e a página da documentação oficial da AWS que será o `source_ref`, e pede ao LLM rascunhos no formato do seed. Não entra no docker-compose, nenhuma tool a expõe e o Tutor não a chama.
2. **Rascunho nunca é carregado** (INV-74). Os rascunhos ficam fora de `seed/` (`question-drafts/`, fora do Git) e cada um leva um marcador de rascunho (`draft: true`). O carregador lê só `seed/questions.json` e não carrega questão com o marcador (registra um erro com o `id`), e o teste do seed (#23) falha se encontrar o marcador; as duas barreiras valem porque não há CI no MVP (RF-26 é extensão).
3. **Critério de qualidade escrito** ([RN-11](../requisitos.md#52-regras-de-negócio)) para toda questão, de rascunho ou escrita por pessoa.
4. **LLM como segundo revisor, nunca como autor final.** Lê a questão junto com a fonte e aponta suspeitas: ambiguidade, gabarito que a fonte não sustenta, distrator que também poderia estar certo, preço ou limite volátil (RN-08), semelhança com questão de prova. Não aprova nem reprova. O relatório acompanha o PR do lote. Os reportes dos alunos (RF-35) não entram no prompt do gerador nem do revisor: quem mantém o banco os lê no relatório do banco e decide (AM-36).
5. **Aprovação humana por PR.** Uma pessoa confere cada rascunho contra a fonte e o RN-11, remove o marcador ao promover a questão para `seed/questions.json` e abre o PR do lote com o checklist do ADR-0010 e o relatório do revisor (D-54); os testes do seed passam; o merge é de uma pessoa (só quem responde pelo projeto revisa e aprova, em lotes de até 20 rascunhos por PR: D-62). Merge automático não existe.
6. **Rede depois do merge:** números de uso por questão (RF-34), reporte de questão pelo aluno (RF-35) e revisão periódica das fontes (RF-36). Erro achado depois segue a D-37 (gabarito errado: questão inativa e `id` novo, INV-64).

Modelos (D-64): gerador local (Ollama) e revisor no Bedrock (Sonnet 5.5); a credencial da AWS fica só na máquina de quem mantém o banco (RNF-03); o custo estimado por lote não foi reconferido (D-30). Recuo, se preciso: dois modelos locais de famílias diferentes. As fontes são revistas a cada lote e antes de cada demonstração (D-63, RF-36).

## Alternativas consideradas

### Alternativa A: só autoria humana (como hoje)

- **Prós:** nenhum risco novo; o ADR-0010 já basta.
- **Contras:** o banco cresce devagar e a repetição nos simulados aumenta (RF-32); a carga de autoria fica toda numa pessoa.

### Alternativa B: o LLM cria questões durante a conversa

- **Prós:** banco ilimitado.
- **Contras:** viola a regra de ouro (RC-04, RNF-02); já rejeitada no ADR-0010 (alternativa B).

### Alternativa C: o LLM gera um banco offline publicado sem revisão

- **Prós:** volume rápido.
- **Contras:** erro de gabarito chega ao aluno como verdade; já rejeitada no ADR-0010 (alternativa C).

### Alternativa D: o LLM revisor aprova sozinho o que não tiver suspeita

- **Prós:** menos trabalho humano.
- **Contras:** troca a pessoa por um segundo componente não confiável, com os mesmos vieses do gerador; um gabarito errado "sem suspeita" entraria sem ninguém conferir a fonte. Contraria a direção de quem responde pelo projeto (uma pessoa aprova por PR).

### Alternativa E: rascunho fora do produto, critério escrito, LLM revisor e aprovação humana por PR (adotada)

- **Prós:** o LLM acelera a escrita, a pessoa continua responsável pelo que entra; reaproveita o processo de lote por PR (D-54) e os testes do seed (#23).
- **Contras:** ver consequências negativas.

## Consequências

### Positivas

- O banco pode crescer mais rápido sem mudar a regra de ouro nem o caminho do conteúdo até o aluno (seed, Study API, tool).
- O critério RN-11 passa a valer também para as questões escritas à mão.
- Números de uso, reporte e revisão das fontes dão a quem mantém o banco sinais que hoje não existem.

### Negativas

- **Custo de revisão:** conferir um rascunho contra a fonte pode custar quase o mesmo que escrever a questão. Medir a proporção de rascunhos aprovados por lote; se não compensar, voltar à alternativa A sem mudar o resto.
- Uma ferramenta nova a manter, fora dos serviços, com dependência do LLM escolhido na D-64.
- Os rascunhos rejeitados não ficam no Git: perde-se o histórico do que foi descartado.

### Riscos

- **Gabarito errado aprovado por cansaço ou por confiança no revisor** (AM-34): lotes pequenos, conferência questão a questão pelo RN-11, o relatório do revisor como apoio e não como aprovação; depois do merge, RF-34 e RF-35.
- **Originalidade e semelhança com questões reais:** o modelo pode reproduzir texto que viu no treinamento, inclusive de dumps (RC-02). Mitigação: instrução explícita contra isso, o revisor aponta semelhança, a pessoa reescreve. Como no ADR-0010, não é verificável por teste.
- **Injeção pelo conteúdo da fonte** (AM-33): a página é dado, não instrução; a saída é só JSON validado pelo esquema do seed; nada é executado; a revisão humana é a barreira.
- **Gerador e revisor com o mesmo viés:** se forem o mesmo modelo, erram juntos. Preferir modelos diferentes (D-64).
- **Envelhecimento das fontes** (risco do ADR-0010): RF-36.

## Links

- **Requisitos:** [RF-03 e RF-33 a RF-36](../requisitos.md#21-cadastro-e-catálogo), [RF-32](../requisitos.md#22-estudo-e-correção-study-api), [RN-08, RN-11, RN-12](../requisitos.md#52-regras-de-negócio), RC-02, RC-04, RNF-02, RNF-17; invariantes [INV-64, INV-74 e INV-75](../dominio/agregados-e-invariantes.md#ag-02-questão)
- **RFC:** [RFC-0001](../rfc/0001-llm-como-componente-nao-confiavel.md) (o LLM como componente não confiável)
- **LLD / componentes afetados:** ferramenta de rascunhos e verificador de fontes (fora dos serviços); `study-api` (carregador do seed, relatório do banco); fluxo na [seção 3.5 do system design](../arquitetura/system-design.md#35-rascunho-de-questão-até-o-banco); ameaças AM-33 a AM-36 do [threat model](../seguranca/threat-model.md#4-tabela-de-ameaças)
- **ADRs relacionados:** complementa o [ADR-0010](0010-banco-de-questoes-curado-e-original-com-source-ref.md); respeita o [ADR-0001](0001-correcao-e-gabarito-fora-do-llm.md) e o [ADR-0009](0009-nota-do-simulado-como-estimativa-linear.md); a tool `report_question` (D-61) exige rever, por ADR novo na issue de implementação do reporte, a A1 do [ADR-0013](0013-guardas-de-acao-e-envio-do-simulado-montado-pelo-codigo.md)
- **Issues:** #18, #21, #22, #23, #27, #33, #36, #41, #48 e #76; issues de implementação novas, a abrir por quem responde pelo projeto: (1) ferramenta de rascunhos, revisor e verificador de fontes; (2) relatório do banco na `study-api` (RF-33, RF-34, leitura dos reportes); (3) reporte de questão (RF-35, tool `report_question` pela D-61, com o ADR novo que revê a A1 do ADR-0013)
- **Dúvidas:** [D-59 a D-64](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)
