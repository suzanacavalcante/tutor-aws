# ADR-0011: AWS como cloud-alvo, Terraform como IaC, infraestrutura não aplicada por padrão e Docker Compose para desenvolvimento

- **Status:** aceito
- **Data:** 2026-11-23
- **Decisores:** responsável do projeto (decisões de 2026-11-22, em conversa); proposta da issue #64
- **Aceite:** decidido pelo responsável em 2026-11-23: aceito como está (Docker Compose no desenvolvimento; Terraform como material de estudo, aplicado só por ação explícita do responsável).

## Contexto

O Tutor AWS prepara para o exame CLF-C02 e é um projeto de portfólio (DS-01, no [system design](../arquitetura/system-design.md#1-decisões-do-responsável-e-escopo)). Hoje roda só em Docker Compose (RNF-20). A issue #64 pede decidir **onde** ele rodaria na nuvem, **como** a infraestrutura seria descrita e **se** ela é aplicada, com custo estimado. As issues #65 a #67 assumem Terraform e infraestrutura "não aplicada". A escala-alvo é de 1 a 3 alunos (DS-01) e não há SLO de disponibilidade (RNF-26). O responsável fixou um teto de ~US$ 50 por demonstração pontual (DC-01). Detalhes, mapa de serviços e custos em [cloud-aws.md](../arquitetura/cloud-aws.md).

Numeração: a issue #7 reserva do ADR-0001 ao ADR-0010; este é o 0011, o próximo livre. Reúne quatro decisões **ligadas** pelo mesmo contexto (nuvem, ferramenta, política de aplicação e papel do compose), por pedido da issue; se alguma mudar, este ADR é substituído por outro.

## Decisão

1. **AWS é a cloud-alvo**, na região `sa-east-1` (São Paulo), com o LLM no Amazon Bedrock (Claude) atrás da porta `LLMProvider`.
2. **Terraform é a ferramenta de IaC**, em `infra/terraform/` (issue #65).
3. **A infraestrutura não é aplicada por padrão.** A aplicação pontual (poucas horas, `terraform destroy` em seguida) é permitida dentro de ~US$ 50, só por ação explícita do responsável. Uso contínuo exige antes a autenticação (#55, RC-07).
4. **Docker Compose continua sendo o ambiente de desenvolvimento e de testes**; a AWS não o substitui, e os nomes e portas dos serviços são os mesmos nos dois.

Por quê: o projeto estuda AWS, então descrever e, quando valer a pena, demonstrar a implantação tem valor de aprendizado e de portfólio; o custo contínuo (~US$ 350 por mês de infraestrutura, [cloud-aws.md, seção 8](../arquitetura/cloud-aws.md#8-custo-estimado-por-ambiente)) não se justifica para 1 a 3 alunos; Terraform é a ferramenta do mercado que o responsável escolheu.

## Alternativas consideradas

### Alternativa A: outra nuvem (Azure ou Google Cloud)

- **Prós:** nenhuma; o produto prepara para uma certificação **da AWS**.
- **Contras:** perde a coerência com o exame e com o que o projeto ensina; preços e serviços equivalentes não foram levantados.

### Alternativa B: AWS CloudFormation (ou CDK) no lugar do Terraform

- **Prós:** o CloudFormation está na lista de serviços no escopo do CLF-C02 (consulta de 2026-11-22); nativo da AWS, sem arquivo de estado local.
- **Contras:** o responsável escolheu o Terraform; vale para mais de uma nuvem, e as issues #65 a #67 já o assumem. Custo aceito: o exame cita IaC como conceito, e o CloudFormation fica só como estudo à parte.

### Alternativa C: aplicar de forma contínua

- **Prós:** ambiente sempre disponível, e o `apply` real exercita o que só ele revela (permissões IAM, cotas, dependências entre recursos).
- **Contras:** ~US$ 350 por mês de infraestrutura contra ~US$ 50 de teto por demonstração; sem autenticação (RC-07) o chat ficaria exposto.

### Alternativa D: nunca aplicar (só descrever e validar)

- **Prós:** custo zero; nenhum risco de gasto esquecido.
- **Contras:** o que só o `apply` revela permanece sem teste; o portfólio mostra código, não uma implantação funcionando. É o padrão adotado, com exceção pontual.

### Alternativa E: sem IaC (console da AWS)

- **Prós:** nenhuma ferramenta nova.
- **Contras:** não repetível, não revisável e sem `destroy` confiável, que é a defesa de custo.

### Alternativa F: região `us-east-1` no lugar de `sa-east-1`

- **Prós:** infraestrutura ~44% mais barata na demonstração (US$ 2,70 contra US$ 3,90) e ~76% no mês (US$ 200 contra US$ 352); tem perfil de inferência geográfico e global para o Claude.
- **Contras:** mais longe dos alunos (latência não medida); também não mantém a inferência no Brasil. Rejeitada pela decisão do responsável (DC-02); o custo extra de `sa-east-1` cabe no teto.

### Alternativa G: Claude pela API direta ou Ollama em EC2 com GPU, no lugar do Bedrock

- **Prós:** a API direta tem o mesmo preço por token (Sonnet 5.5 US$ 2 e US$ 10 por milhão) e já é o cliente do RC-01; o Ollama em `g4dn.xlarge` mantém os dados na conta.
- **Contras:** a API direta exige chave de API (RNF-03) e leva os dados para fora da conta AWS; o Ollama em EC2 custa US$ 0,894 por hora ligada (US$ 3,58 em 4 h), tem cota de GPU não verificada e repete o gargalo de 1 requisição por vez. Detalhes na seção 7 do [cloud-aws.md](../arquitetura/cloud-aws.md#7-llm-bedrock-ollama-em-ec2-com-gpu-ou-api-do-claude).

## Consequências

### Positivas

- Decisões de custo e de segurança revisáveis em Git antes de gastar; teto de gasto explícito.
- Compose preservado: desenvolvimento e testes herméticos continuam sem conta AWS.
- A porta `LLMProvider` (system design) isola a troca de Ollama por Bedrock.

### Negativas

- **Três divergências a levar ao responsável**, sem editar `requisitos.md`: a premissa das issues #65 a #67 muda para "não aplicada por padrão" ([D-29](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)); o RC-01 cita `langchain-anthropic` e o Bedrock pede outro cliente ([D-34](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)); o RNF-03 e o `.env.example` falam em chave de API, e no Bedrock não há chave (D-25).
- Região `sa-east-1` custa ~44% a mais na infraestrutura que `us-east-1` e **não** mantém a inferência no Brasil (só há perfil global; [D-31](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)).
- O Terraform não é coberto pelo exame; o estado local pode se perder e deixar recursos cobrando ([D-35](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)).
- Um segundo adaptador de LLM a manter e a testar (eval nos dois provedores).
- Se virar débito técnico (uso contínuo sem autenticação, Langfuse v2 sem correções de segurança, já registrado pelo ADR-0007 e pela D-32), registrar em [../debito-tecnico.md](../debito-tecnico.md).

### Riscos

- **Gasto esquecido:** um `apply` sem `destroy` custa ~US$ 11 por dia. Mitigação: alerta de orçamento antes do primeiro `apply`, `destroy` no mesmo dia, tags em tudo.
- **Premissa de custo errada:** os custos vêm da lista de preços e de premissas (PC-01 a PC-09); nenhuma fatura real. Mitigação: conferir o orçamento no console durante a demonstração.
- **O que o `apply` revelaria** (permissões IAM, cotas do Bedrock e de GPU, disponibilidade por região) não foi testado; as issues #65 e #67 devem dizê-lo.

## Links

- **Requisitos:** [RNF-03, RNF-07, RNF-20, RNF-21, RNF-26, RC-01 e RC-07](../requisitos.md)
- **RFC:** não se aplica
- **LLD / componentes afetados:** todos os serviços do compose; [cloud-aws.md](../arquitetura/cloud-aws.md); [system-design.md](../arquitetura/system-design.md)
- **ADRs relacionados:** [ADR-0008](0008-estilo-interno-clean-hexagonal.md) (a `agent-api` teria a porta `LLMProvider`, proposta em D-27); [ADR-0007](0007-observabilidade-com-langfuse.md) (Langfuse v2 só para uso local; aceito) e [ADR-0005](0005-servicos-separados-com-contextos-delimitados.md) (serviços separados, aceito)
