# Cloud AWS: mapa de serviços, segurança, região e custo

Propósito: dizer **onde e como** o Tutor AWS rodaria na AWS, sem aplicar nada. Responde à issue #64 (F0.5-12) e alimenta as issues #65 (módulos Terraform), #66 (análise estática e custo) e #67 (C4 de implantação). A decisão formal está no [ADR-0011](../adr/0011-aws-cloud-alvo-terraform-nao-aplicada-por-padrao.md) (aceito em 2026-11-23). Serviços, portas e fronteiras vêm de [contextos-delimitados.md, seção 8](../dominio/contextos-delimitados.md#8-mapeamento-dos-serviços-do-docker-compose); comportamento sob falha e carga, do [system design](system-design.md), que este documento **mapeia e não contradiz**.

Estado: **proposta para aprovação de quem responde pelo projeto**. **Nada foi implantado nem testado na AWS**: a infraestrutura não foi aplicada, não há conta nem credenciais neste repositório. Tudo o que não tem fonte é **premissa** (`PC-NN`, seção 11) ou dúvida em [duvidas-em-aberto.md](../dominio/duvidas-em-aberto.md) (D-29 a D-35, decididas em 2026-11-25: "Decidido pelo Tech Lead por delegação em 2026-11-25, sujeito à aprovação final de quem responde pelo projeto no relatório de 2026-11-25."; a D-30 tem gatilho no eval e a D-34, ADR na implementação do adaptador). Preços e disponibilidade vêm de fontes oficiais consultadas em **2026-11-22** (seção 12); o que não foi conferido está na seção 13.

## 1. Decisões do responsável

Tomadas em **2026-11-22**, em conversa, e registradas sem reabrir. `requisitos.md` **não foi editado**.

| ID | Decisão | Efeito |
|---|---|---|
| DC-01 | **Teto de gasto: até ~US$ 50 por demonstração pontual** (poucas horas, com `terraform destroy` logo depois). A infraestrutura é **não aplicada por padrão**; a aplicação pontual é permitida dentro do teto. | Seção 8 desenha o "ambiente de demonstração" e mostra a conta. A premissa das issues #65 a #67 ("não aplicada") muda para "não aplicada por padrão, aplicação pontual possível" ([D-29](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)); as issues não foram editadas. |
| DC-02 | **Região `sa-east-1` (São Paulo).** | Seção 6 compara com `us-east-1` e mostra o que a escolha custa. |
| DC-03 | **LLM na AWS: Amazon Bedrock (Claude)**, atrás da porta `LLMProvider`. Local: Ollama (candidato `qwen3:8b`, [DS-02](system-design.md#1-decisões-do-responsável-e-escopo)). | Seção 7. O adaptador Bedrock é **novo** na porta (D-27 item 5, D-25, [D-34](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto): `langchain-aws`, `ChatBedrockConverse`, credenciais pelo papel IAM; ADR na implementação). |
| DC-04 | **IaC: Terraform** (já assumido pelas issues #65 a #67). | ADR-0011. |

Valem também a escala-alvo de 1 a 3 alunos (DS-01) e o Docker Compose como ambiente de desenvolvimento ([RNF-20](../requisitos.md), [RNF-21](../requisitos.md)).

## 2. Visão de implantação

Rascunho para a #65; a #67 o refina como C4 de implantação. Nomes iguais aos do compose; só o `frontend` é alcançável de fora (RNF-07).

```mermaid
flowchart TB
    Op["Operador: IP autorizado"]
    subgraph CONTA["Conta AWS"]
        subgraph REG["Regiao sa-east-1"]
            ECR["ECR: imagens"]
            SM["Secrets Manager"]
            KMS["KMS"]
            CW["CloudWatch Logs"]
            BR["Bedrock: Claude por perfil global"]
            subgraph VPC["VPC"]
                subgraph PUB["Sub-redes publicas, 2 AZ"]
                    ALB["ALB"]
                    NAT["NAT Gateway"]
                end
                subgraph APP["Sub-redes privadas de aplicacao"]
                    FE["frontend 3000"]
                    AG["agent-api 8000"]
                    MC["mcp-server 8002"]
                    ST["study-api 8001"]
                    LF["langfuse"]
                end
                subgraph DATA["Sub-redes privadas de dados"]
                    PG[("postgres: RDS, bancos da aplicacao e do Langfuse")]
                    RD[("redis: ElastiCache")]
                end
            end
        end
    end
    Op -->|"HTTP 80, SG restrito"| ALB
    ALB --> FE
    FE --> AG
    AG --> MC
    MC --> ST
    AG --> RD
    AG -->|"Mem0 e pgvector"| PG
    ST --> PG
    AG -.->|"traces"| LF
    LF --> PG
    AG -->|"443, via NAT"| NAT
    NAT --> BR
    APP -.->|"pull de imagem"| ECR
    APP -.->|"segredos na subida"| SM
    APP -.->|"logs"| CW
    SM --- KMS
```

A aresta `agent-api` a `study-api` direta **não** existe: o progresso passa pelo `mcp-server` ([D-20](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto), decidida em 2026-11-23; [ADR-0012](../adr/0012-get-progress-da-agent-api-pela-tool-get-progress.md), aceito por delegação em 2026-11-25). `GET /health` (RNF-19) serve de healthcheck das tarefas e do alvo do ALB.

## 3. Mapa de serviços

Cada componente do compose ligado a um serviço AWS **candidato**, com duas alternativas e o trade-off que decide. Preços da seção 8; "não verificado" = não conferido em fonte oficial.

| Componente | Candidato | Alternativa 1 | Alternativa 2 | Trade-off que decide |
|---|---|---|---|---|
| `frontend` | **ECS Fargate** | AWS Amplify (hospedagem) | EC2 com Docker | Fargate roda a mesma imagem do compose e atende as rotas `api/chat` e `api/progress` (RNF-07); Amplify gerencia mais, mas muda o empacotamento (suporte a Next.js na região não verificado); EC2 é barata, mas exige gerir o sistema operacional |
| `agent-api`, `mcp-server`, `study-api` | **ECS Fargate** (3 serviços) | EC2 com Docker Compose | EKS | Fargate não tem servidor para corrigir (menos trabalho operacional) e cobra por vCPU e GB por hora; EC2 é mais simples e barata em uso contínuo, com mais responsabilidade nossa; EKS é excessivo para 1 a 3 alunos (custo do plano de controle não levantado) |
| Descoberta de serviços (nomes `study-api`, `mcp-server`...) | **ECS Service Connect** (nomes iguais aos do compose) | AWS Cloud Map (DNS) | ALB interno por serviço | Service Connect e Cloud Map mantêm os nomes do compose sem balanceador extra; o ALB interno soma ~US$ 0,045/h por serviço. Custo e comportamento de Service Connect não verificados (confirmar na #65) |
| Entrada | **ALB** (HTTP, SG restrito ao IP do operador) | CloudFront na frente do ALB | API Gateway | ALB é o balanceador padrão para Fargate; CloudFront daria HTTPS sem domínio próprio (não verificado); API Gateway não agrega: o tráfego já é HTTP simples. TLS e domínio: [D-33](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) |
| `postgres` (banco da aplicação, vetores do Mem0, banco do Langfuse) | **RDS for PostgreSQL 16**, uma instância, dois bancos (F6-01, #43) | Aurora PostgreSQL | PostgreSQL em contêiner (Fargate ou EC2 com EBS) | RDS dá backup e patches gerenciados, com pgvector (0.8.2 no 16.15, documentação do RDS; por região não verificado); Aurora custa mais e é desnecessário aqui (preço não levantado); contêiner é o mais barato e o mais arriscado: o banco guarda `Attempt` e `MockExam`, insubstituíveis (system design, seção 7) |
| `redis` (memória curta e questão pendente) | **ElastiCache**, nó único | ElastiCache com Valkey (nó ~20% mais barato) | Redis em contêiner Fargate | ElastiCache é gerenciado; Valkey é compatível com Redis, mas o RC-01 diz "Redis" e trocar exige ADR (rótulo "compatível" não verificado nesta sessão); contêiner é mais simples e sem persistência, aceitável porque a memória curta é descartável (system design, seção 7). Criptografia em trânsito exige URL TLS na porta `ShortMemory` |
| `langfuse` (v2) | **Fargate**, banco no RDS | Langfuse Cloud (SaaS) | Desligado na nuvem (RNF-08) | Contêiner mantém o texto das conversas na conta (Q-11, T-04); SaaS tira esse custo operacional, mas o texto sai da conta (preço e termos não verificados); desligar é permitido (opcional), com perda dos traces. A v2 não recebe mais correções de segurança desde o fim do 1º trimestre de 2025 segundo a documentação do Langfuse: [D-32](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto). **ADR-0007 (aceito em 2026-11-23):** a v2 vale só para uso local ou demonstração; **antes de aplicar esta infraestrutura, migrar para a v4** (mais serviços: ClickHouse, Redis, S3; custo não estimado aqui), e este mapa muda |
| LLM (`LLMProvider`) | **Amazon Bedrock (Claude)** | Ollama em EC2 com GPU | API do Claude direta | Seção 7 |
| Segredos | **Secrets Manager** (US$ 0,40 por segredo por mês) | SSM Parameter Store (SecureString; preço não verificado) | Variável na definição da tarefa | Secrets Manager injeta o segredo na tarefa e rotaciona o da senha do banco; Parameter Store é mais barato, com menos recursos; segredo na definição da tarefa fica no estado do Terraform: **rejeitado** (RNF-03, #65) |
| Imagens | **ECR** (US$ 0,10 por GB por mês) | Docker Hub | GitHub Container Registry | ECR autentica por IAM e fica na conta; os outros dependem de limites e credenciais externas (limites não verificados) |
| Logs (RNF-18, RNF-19) | **CloudWatch Logs** (retenção definida, #65) | Firehose para S3 | Loki em contêiner | CloudWatch já é o destino do driver `awslogs`; a ingestão custa US$ 0,90 por GB em `sa-east-1`; Loki e S3 são mais peças para um ganho que a escala não pede |
| Rede | **VPC com NAT Gateway**, tarefas em sub-rede privada | VPC com VPC endpoints (Bedrock, ECR, Logs, Secrets) | Tarefas em sub-rede pública sem NAT | NAT custa ~US$ 0,093/h mais US$ 0,093 por GB; endpoints eliminam o NAT, mas cobram por endpoint (preço não levantado); sub-rede pública poupa o NAT e abandona a "rede privada" das tarefas (seção 5) |
| Criptografia | **Chaves gerenciadas pela AWS**; uma chave KMS própria (US$ 1 por mês) só para segredos | Chave KMS própria para tudo | Sem chave própria | A chave própria dá trilha e controle de revogação; o custo é pequeno, mas cada chave soma ao teto. Qual chave em cada recurso: #65 |
| Orçamento | **AWS Budgets** com alerta | Alarme de cobrança no CloudWatch | Cost Explorer manual | Budgets alerta por valor; preço **não verificado** (premissa: custo desprezível); Cost Explorer só informa depois |
| Autenticação (EXT-04, #55; fora do MVP, RC-07) | **Amazon Cognito** (candidato, só se a #55 for implantada) | Autenticação própria na `agent-api` (a #55 como está) | Autenticação OIDC no ALB com um provedor externo | Cognito é gerenciado e está no escopo do exame, mas troca a solução da #55 por outra (preço não levantado); a própria é a única que o Compose já exercita; OIDC no ALB exige provedor e domínio com HTTPS (D-33). Nada disso entra na demonstração: o acesso é por IP (seção 5.3) |
| Domínio e certificado (D-33) | **Route 53 + ACM** (só antes de uso contínuo: a D-33 aceitou HTTP na demonstração) | CloudFront com o domínio padrão (não verificado) | HTTP por IP, como na demonstração | Route 53 e ACM custam domínio e configuração para um ambiente de poucas horas; preço não levantado; escolha da D-33 |
| Trilha de auditoria | **CloudTrail** (trilha de eventos de gerenciamento, padrão da conta) | Sem trilha própria | Trilha para S3 com retenção | O histórico de 90 dias de eventos de gerenciamento vem sem configurar (não verificado nesta sessão); trilha em S3 soma armazenamento e não é necessária à demonstração (preço não levantado) |
| Firewall de aplicação | **Nenhum** (restrição do security group do ALB ao IP do operador) | AWS WAF no ALB | CloudFront com WAF | WAF cobra por regra e por requisição (preço não levantado) e não se justifica para 1 a 3 alunos; o filtro por IP é mais forte para este caso. Ver "não será adotado" |

## 4. Well-Architected e exame CLF-C02 por serviço

**Pilares** (seis, [guia do usuário do Well-Architected](https://docs.aws.amazon.com/wellarchitected/latest/userguide/waf.html), consulta de 2026-11-22; a página do Framework tem "última atualização" de 2026-11-16 e cita pilares "atualizados" em uma lente, **não conferida**). **Domínios do CLF-C02** com peso, do [guia oficial do exame](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/cloud-practitioner-02.html) (consulta de 2026-11-22): 1 Cloud Concepts (24%), 2 Security and Compliance (30%), 3 Cloud Technology and Services (34%), 4 Billing, Pricing, and Support (12%). As tarefas 3.x abaixo foram lidas no guia; as tarefas 2.x e 4.x também foram lidas no guia (consulta de 2026-11-22). A fonte da verdade futura é o `exam_spec.py` (F1-01, #11), que **ainda não existe**: se divergir (Q-01), este mapa muda.

| Serviço | Pilar principal | Domínio e tarefa do CLF-C02 |
|---|---|---|
| ECS e Fargate | Excelência operacional (menos servidor a gerir) | 3 (3.3, contêineres e serverless) |
| RDS | Confiabilidade (backup e patch gerenciados) | 3 (3.4, bancos relacionais; gerenciado ou em EC2) |
| ElastiCache | Eficiência de desempenho | 3 (3.4, bancos em memória) |
| ALB | Confiabilidade | 3 (3.3, finalidade dos balanceadores) |
| VPC, sub-redes, security groups, NAT | Segurança | 3 (3.5, componentes e segurança da VPC) e 2 |
| Regiões e zonas de disponibilidade | Confiabilidade | 3 (3.2, infraestrutura global) |
| IAM | Segurança | 2 (2.3, gestão de acesso e privilégio mínimo) |
| Secrets Manager e KMS | Segurança | 2 (2.3, armazenamento de credenciais; 2.2, criptografia) |
| Modelo de responsabilidade compartilhada | Segurança | 2 (2.1) |
| ECR | Excelência operacional | 3 (contêineres) |
| CloudWatch e CloudTrail | Excelência operacional | 2 (2.2, monitoramento com CloudWatch e auditoria com CloudTrail) |
| Cognito (se a #55 for implantada) | Segurança | 2 (2.3, gestão de identidade e autenticação; o guia não nomeia o Cognito, que consta da lista de serviços no escopo) |
| Route 53 | Confiabilidade | 3 (3.5, finalidade do Route 53) |
| ACM (se a D-33 pedir HTTPS) | Segurança | 2 (2.2, criptografia em trânsito; o guia não nomeia o ACM, que consta da lista de serviços no escopo) |
| WAF (não adotado) | Segurança | 2 (2.4, serviços de segurança como o AWS WAF) |
| ECS Service Connect e Cloud Map (descoberta de serviços) | Excelência operacional | 3 (3.3, contêineres); **não constam da lista de serviços no escopo** |
| Budgets e Cost Explorer | Otimização de custos | 4 (4.2, AWS Budgets e Cost Explorer) |
| Pagar por uso e `destroy` | Otimização de custos | 1 (economia da nuvem) |
| IaC | Excelência operacional | 3 (3.1, IaC como método de implantação) |
| Bedrock | Eficiência de desempenho | **Fora da lista de serviços no escopo** (lista consultada em 2026-11-22) |

Serviços citados só como alternativa descartada (Amplify, EKS, Aurora, API Gateway, CloudFront, SSM, CloudFormation e outros) não têm linha; os candidatos e os serviços do mapa da seção 3 têm.

Sustentabilidade: nada específico além de usar o mínimo necessário e destruir o ambiente depois. **Terraform não é serviço AWS**: o exame cobre IaC como conceito, com o AWS CloudFormation na lista de serviços no escopo; a escolha do Terraform (DC-04) custa esse alinhamento direto (ADR-0011).

## 5. Responsabilidade compartilhada e segurança

### 5.1 Quem cuida de quê

Princípio, na [página oficial](https://aws.amazon.com/compliance/shared-responsibility-model/) (consulta de 2026-11-22): a AWS protege a infraestrutura que roda os serviços ("segurança **da** nuvem"); o cliente cuida do que constrói e configura ("segurança **na** nuvem"), e a parte dele depende do serviço escolhido (no EC2, inclui o sistema operacional convidado; em serviços abstratos, a AWS opera a infraestrutura e o cliente cuida de dados, criptografia e IAM). O detalhe por serviço abaixo **não foi conferido um a um** na documentação de cada serviço.

| Serviço | AWS | Nós (via Terraform e código) |
|---|---|---|
| Fargate | Hospedeiro, hipervisor, sistema do hospedeiro | Imagem (dependências, varredura, #46), definição da tarefa, papéis IAM, security groups |
| RDS | Hardware, instalação e correção do motor, infraestrutura de backup | Security group, criptografia ligada, usuários e senhas, parâmetros, retenção de backup, **os dados** |
| ElastiCache | Hardware e software do nó | Security group, criptografia, autenticação, o que se grava |
| Bedrock | Infraestrutura do serviço e dos modelos | Papel IAM mínimo, o que se envia no prompt (dados pessoais, Q-11), região e perfil de inferência |
| Secrets Manager e KMS | Cofre e hardware de chaves | Quem pode ler (IAM), política das chaves, rotação |
| ECR, CloudWatch, ALB | O serviço | Política de acesso, retenção de logs, regras do ALB |
| Conta | Nada disso | Usuário com MFA, sem chave de acesso longa em arquivo, orçamento e alertas |

### 5.2 IAM de privilégio mínimo por serviço

Dois papéis por serviço do ECS: **papel de execução** (o ECS baixa a imagem, grava logs e lê os segredos da própria tarefa) e **papel da tarefa** (o que o código pode chamar). Escopo por ARN, nunca `*`.

| Serviço | Papel de execução | Papel da tarefa |
|---|---|---|
| `frontend` | Imagem do seu repositório no ECR; seu grupo de logs; segredos próprios (se houver) | Nenhuma permissão AWS |
| `agent-api` | Idem, com os segredos do Redis e do banco do Mem0 | **Só** `bedrock:InvokeModel` e `bedrock:InvokeModelWithResponseStream` sobre o perfil de inferência e o modelo (inclui as regiões de destino do perfil global: forma exata da política **não verificada**, #65) |
| `mcp-server` | Idem, sem segredos de dados | Nenhuma |
| `study-api` | Idem, com o segredo do banco da aplicação | Nenhuma |
| `langfuse` | Idem, com os segredos do Langfuse e do seu banco | Nenhuma |

Nenhum papel de tarefa lê Secrets Manager, S3 ou RDS pela API: os segredos chegam como variável de ambiente injetada pelo ECS na subida. Quem aplica o Terraform usa um usuário ou papel **à parte**, com MFA, fora do repositório; o escopo mínimo dele é tarefa da #65 e não foi levantado aqui. A análise estática de IAM (`*` indevido) é a #66.

### 5.3 Segredos, criptografia e rede privada

- **Segredos (RNF-03):** nada no código, na definição da tarefa nem no estado do Terraform; senha do banco **gerada e guardada pelo RDS no Secrets Manager** (recurso de senha gerenciada pelo RDS, a confirmar na #65) em vez de `random_password` (que entraria no estado). Com o Bedrock **não há chave de API**: o papel da tarefa faz o papel da `ANTHROPIC_API_KEY`. Segredos novos: chaves e salt do Langfuse e os usuários do banco por contexto ([D-21](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto); a criação dos usuários é do script de init, #43, fora do Terraform).
- **Em repouso:** RDS, ElastiCache, logs e segredos criptografados (a configuração de cada um é tarefa da #65; a oferta de criptografia em repouso e em trânsito pelos serviços **não foi conferida** na documentação nesta sessão).
- **Em trânsito:** do navegador ao ALB é **HTTP** no ambiente de demonstração (sem domínio e sem certificado; aceito só na demonstração pontual, com HTTPS antes de uso contínuo, junto com a #55: D-33, decidida por delegação em 2026-11-25); entre tarefas, HTTP dentro da VPC (aceito: escala e security groups; registrar no threat model, #9); para o RDS, exigir TLS (parâmetro a confirmar); para o ElastiCache, TLS pede URL `rediss://`; para o Bedrock, TLS 1.2 (documentação de proteção de dados do Bedrock, 2026-11-22).
- **Rede privada:** tarefas, RDS e ElastiCache em sub-redes privadas, **sem IP público**; só o ALB e o NAT estão nas públicas. Quem alcança o ALB: o IP do operador (variável, não versionado). Sem autenticação no MVP (RC-07, [D-10](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)): o ALB aberto à internet exporia o chat; por isso a restrição é obrigatória, e a autenticação (#55) é pré-requisito de qualquer uso **contínuo**.

Matriz de security groups (origem a destino, porta). A porta do Langfuse e as portas internas de Redis e Postgres seguem a #44.

| Security group | Entrada permitida | Saída permitida |
|---|---|---|
| `alb` | HTTP do IP do operador | `frontend` (3000) |
| `frontend` | `alb` (3000) | `agent-api` (8000) |
| `agent-api` | `frontend` (8000) | `mcp-server` (8002), `redis`, `postgres` (só Mem0), `langfuse`, internet por NAT (443, Bedrock) |
| `mcp-server` | `agent-api` (8002) | `study-api` (8001) |
| `study-api` | `mcp-server` (8001) | `postgres` |
| `langfuse` | `agent-api` | `postgres` |
| `postgres` | `agent-api`, `study-api`, `langfuse` | nenhuma |
| `redis` | `agent-api` | nenhuma |

Todas as tarefas do ECS também precisam de saída 443 por NAT para ECR, Secrets Manager e CloudWatch Logs (papel de execução); isso não aparece nas linhas acima para não repetir.

Com bancos e usuários separados (D-21: `study`, `memory` e `langfuse`, cada serviço só com a sua credencial), o `agent-api` alcança só o banco do Mem0; o SG sozinho não impediria o Tutor de ler as questões (PD-14).

## 6. Região: `sa-east-1` ou `us-east-1`

Preços da lista de preços oficial da AWS (consulta de 2026-11-22; `sa-east-1` e `us-east-1`, sob demanda, Linux, sem camada gratuita):

| Item | `sa-east-1` | `us-east-1` | Razão |
|---|---|---|---|
| Fargate, vCPU por hora (x86) | US$ 0,0696 | US$ 0,04048 | 1,7x |
| Fargate, GB por hora (x86) | US$ 0,0076 | US$ 0,004445 | 1,7x |
| RDS `db.t4g.small` PostgreSQL Single-AZ, hora | US$ 0,069 | US$ 0,032 | 2,2x |
| RDS armazenamento gp3, GB por mês | US$ 0,219 | US$ 0,115 | 1,9x |
| ElastiCache `cache.t4g.micro` Redis OSS, hora | US$ 0,030 | US$ 0,016 | 1,9x |
| ALB, hora (mais US$ por LCU-hora) | US$ 0,034 (0,011) | US$ 0,0225 (0,008) | 1,5x |
| NAT Gateway, hora e GB | US$ 0,093 | US$ 0,045 | 2,1x |
| CloudWatch Logs, ingestão por GB | US$ 0,90 | US$ 0,50 | 1,8x |
| Saída para a internet, GB (1ª faixa, 0 a 10 TB) | US$ 0,15 | US$ 0,09 | 1,7x |
| Bedrock, Claude Sonnet 5.5, por milhão de tokens (entrada e saída) | US$ 2 e US$ 10 | US$ 2 e US$ 10 | 1,0x |
| Bedrock, Claude Haiku 5.5, por milhão de tokens | US$ 0,10 e US$ 0,50 | US$ 0,10 e US$ 0,50 | 1,0x |
| EC2 `g4dn.xlarge`, hora | US$ 0,894 | US$ 0,526 | 1,7x |

Comparação por critério:

| Critério | `sa-east-1` | `us-east-1` |
|---|---|---|
| Custo | Infraestrutura **+44%** na demonstração de 4 h (US$ 3,90 contra US$ 2,70) e **+76%** no mês contínuo de referência (US$ 352 contra US$ 200); o LLM custa igual | Mais barata |
| Latência | **Não medida.** São Paulo fica mais perto de alunos no Brasil; a latência dominante é a do LLM (system design, seção 4) | Mais longe do aluno; sem medição |
| Serviços do mapa | Os do candidato têm preço publicado para `sa-east-1`, exceto AWS Budgets, não consultado (indício de oferta; versão do PostgreSQL, do pgvector e do Valkey na região **não verificadas**) | Idem |
| Claude no Bedrock | **Só por perfil de inferência global**: na [tabela de regiões](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html), `sa-east-1` aparece com "global" e **sem** invocação na região nem perfil geográfico para Sonnet 5.5, Haiku 5.5 e Haiku 4.5 | Tem perfil geográfico e global (Sonnet 5.5, Haiku 5.5) |
| LGPD | Os dados da conta ficam em São Paulo, mas a **inferência pode ser processada em qualquer região comercial** (perfil global), e a documentação diz que dados retidos ficam nas regiões de destino (modelos que exigem retenção; para Sonnet 5.5 e Haiku 5.5 **não verificado**). Não é consultoria jurídica. **Decidido por delegação ([D-31](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto), decisão de produto):** perfil global só com dados de teste, na demonstração pontual; alunos reais exigem antes o RNF-30 e uma revisão da transferência internacional e, até lá, usam só o LLM local | Mesma exposição; o perfil geográfico `us` mantém dentro dos EUA, ainda fora do Brasil |

**O que a escolha custa:** DC-02 sai ~44% mais cara na infraestrutura (que continua dentro do teto, seção 8) e **não entrega** residência de inferência no Brasil: o texto das conversas e os fatos do Mem0 (dados pessoais, Q-11) vão ao Bedrock por um perfil global em ambas as regiões. A vantagem de `sa-east-1` fica na localização dos dados da aplicação e na proximidade do aluno.

## 7. LLM: Bedrock, Ollama em EC2 com GPU ou API do Claude

| Critério | **Bedrock (recomendado, DC-03)** | Ollama em EC2 com GPU | API do Claude direta |
|---|---|---|---|
| Código do agente | Adaptador **novo** na porta `LLMProvider`; no RC-01 a biblioteca é `langchain-anthropic`, e o caminho do Bedrock usa `langchain-aws` (`ChatBedrockConverse`; classe **não verificada** na versão a ser usada), com ADR quando for implementado: [D-34](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto) | Mesmo adaptador do ambiente local (Ollama) | Adaptador `langchain-anthropic`, o do RC-01 |
| IAM e segredos | Papel da tarefa, **sem chave** (ajuda o RNF-03) | Nenhum segredo de LLM; instância exige papel e rede | Chave de API em Secrets Manager |
| Observabilidade | CloudTrail registra a invocação (documentação de inferência entre regiões); traces no Langfuse como hoje | Logs do Ollama; traces iguais | Console da Anthropic; traces iguais |
| Custo | Por token: Sonnet 5.5 US$ 2 e US$ 10 por milhão (entrada e saída), Haiku 5.5 US$ 0,10 e US$ 0,50, **iguais aos da API direta** (página de preços da Anthropic, 2026-11-22). Sessão de estudo do system design (105 mil de entrada e 14 mil de saída): ~US$ 0,35 no Sonnet e ~US$ 0,02 no Haiku | **Por hora ligada:** `g4dn.xlarge` US$ 0,894/h em `sa-east-1` (US$ 3,58 em 4 h), com ou sem uso; cota de GPU na conta **não verificada** | Igual ao Bedrock, cobrado fora da conta AWS |
| Latência | **Não medida.** Perfil global pode rotear para outra região; sem o gargalo de 1 requisição por vez do Ollama (PS-08), mas as **cotas do Bedrock não foram levantadas** | Mesmo gargalo e carga a frio do system design, em GPU diferente da medida | Não medida |
| Dados (Q-11) | Perfil global (seção 6) | Os dados ficam na conta e na região | Saem da conta AWS para o provedor |
| Risco principal | Comportamento de tools do Claude difere do `qwen3:8b`: os guardrails (A1, A2) e o eval (#36, #37) precisam rodar nos dois | Tamanho e quantização do modelo, driver e disponibilidade de GPU | Mais uma credencial e outro fornecedor na fatura |

**Recomendação (DC-03):** Bedrock na nuvem e Ollama no desenvolvimento, trocando por configuração na porta `LLMProvider` (system design, seção 13). Qual modelo (Haiku 5.5, Sonnet 5.5, Haiku 4.5) é a [D-30](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto): candidato padrão Haiku 5.5, com escolha final depois de o eval passar o cenário de pressão (D-41) nele; se reprovar, Sonnet 5.5. Os modelos 4.7 e posteriores usam um tokenizador que gera ~30% mais tokens para o mesmo texto (página de preços da Anthropic): a premissa de tokens (PS-02) pode subestimar o custo em até ~30%. As metas de latência da DS-02 foram definidas para o LLM local e **não valem automaticamente** para o Bedrock. O Haiku 5.5 cobra 5x (US$ 0,50 e US$ 2,50 por milhão) por requisição com mais de 100 mil tokens de prompt; com a janela de memória curta (RNF-24) e ~1.500 tokens por chamada (PS-02) isso não se aplica ao cálculo, mas vale conferir no eval.

## 8. Custo estimado por ambiente

Premissas de dimensionamento (PC-01 a PC-07, seção 11) e preços da seção 6; cálculo por script (seção 12). Valores em US$, **estimativas, não faturas**.

| Ambiente | O que é | Custo |
|---|---|---|
| **Desenvolvimento** | Docker Compose local, Ollama local | Sem custo de nuvem (máquina e energia fora do cálculo) |
| **Demonstração** (DC-01) | Stack da seção 2, **4 horas**, 20 sessões de estudo de 119 mil tokens, `terraform destroy` em seguida | **~US$ 10,90** com Sonnet 5.5 (~US$ 4,25 com Haiku 5.5); em `us-east-1`, ~US$ 9,70 |
| **Contínuo 24x7** (referência, **não adotado**) | A mesma stack por 730 h, 100 sessões de estudo | ~US$ 387 por mês com Sonnet 5.5 (~US$ 354 com Haiku 5.5); em `us-east-1`, ~US$ 235 |

**A conta da demonstração em `sa-east-1`** (4 h; `us-east-1` na última coluna):

| Linha | `sa-east-1` | `us-east-1` |
|---|---|---|
| Fargate (2,5 vCPU e 5 GB no total, PC-01) | 0,85 | 0,49 |
| RDS `db.t4g.small` Single-AZ | 0,28 | 0,13 |
| RDS armazenamento gp3 20 GB (proporcional) | 0,02 | 0,01 |
| ElastiCache `cache.t4g.micro` | 0,12 | 0,06 |
| ALB (1 LCU) | 0,18 | 0,12 |
| NAT Gateway, horas | 0,37 | 0,18 |
| IPv4 público (3 endereços: 2 do ALB, 1 do NAT) | 0,06 | 0,06 |
| Secrets Manager (6 segredos, proporcional) | 0,01 | 0,01 |
| KMS (1 chave, mês cheio por prudência) | 1,00 | 1,00 |
| ECR (2 GB, mês cheio) | 0,20 | 0,20 |
| CloudWatch Logs (0,5 GB) | 0,45 | 0,25 |
| NAT, dados (3 GB) | 0,28 | 0,14 |
| Saída para a internet (0,5 GB) | 0,08 | 0,04 |
| **Infraestrutura** | **3,90** | **2,70** |
| Bedrock, Sonnet 5.5 (20 sessões de estudo) | 7,00 | 7,00 |
| **Total** | **10,90** | **9,70** |

**Cabe em `sa-east-1`: sim.** A demonstração usa ~22% do teto de US$ 50. A infraestrutura queima ~US$ 0,47 por hora ligada (US$ 11,3 por dia); somando o Bedrock, KMS e as taxas fixas, o teto só seria atingido por volta de **86 horas** (~3,6 dias) de ambiente ligado: é conta aritmética, não uma recomendação. Com o tokenizador de 30% a mais, o Bedrock com Sonnet vai a ~US$ 9,10, e o total, a ~US$ 13. A variante com Ollama em `g4dn.xlarge` no lugar do Bedrock custa ~US$ 7,47 em 4 h (sem o volume raiz e a cota de GPU, não levantados).

**O risco real é esquecer o `destroy`:** um mês ligado são ~US$ 350 de infraestrutura, sete vezes o teto.

**Estratégia de custo** (por ordem de efeito):
1. **`terraform destroy` logo após a demonstração**, e conferir no console que nada ficou (tags em todos os recursos).
2. **AWS Budgets com alerta** a ~US$ 20 e ~US$ 40 (valores a confirmar), antes da primeira aplicação.
3. **Um NAT, uma instância de banco, um nó de cache, sem Multi-AZ** (alta disponibilidade é Won't, RNF-26); o RDS Multi-AZ dobra a hora (US$ 0,137 contra US$ 0,069 no `db.t4g.small`).
4. Se o teto apertar: Fargate em ARM (vCPU 20% mais barata, US$ 0,0557 contra US$ 0,0696; exige imagens multi-arquitetura, PC-08), ElastiCache com Valkey (~20% mais barato), Haiku 5.5 no lugar do Sonnet, ou tarefas em sub-rede pública sem NAT (perde-se "rede privada" nas tarefas).
5. Sem camada gratuita, impostos e descontos na conta; a fatura real pode diferir.

## 9. Ambientes e ferramentas

- **Docker Compose** continua sendo o ambiente de desenvolvimento e de testes (RNF-20); o Terraform **não** o substitui. Nomes e portas dos serviços na AWS são os do compose (#65 verifica).
- **Terraform** (DC-04): últimas versões conferidas no GitHub em 2026-11-22: Terraform 1.17.2 e provider AWS 6.73.0 (ambas de 2026-11-11). O **fixar de versões** e a estrutura de módulos são da #65.
- **Estado do Terraform:** estado **local**, fora do Git (`.gitignore`), só durante a aplicação pontual, com `destroy` no mesmo dia; sem backend remoto (S3 com lock descartado: custo e complexidade para uso de horas) ([D-35](../dominio/duvidas-em-aberto.md#1-perguntas-em-aberto)). O risco de perder o estado e deixar recursos cobrando fica mitigado pelo `destroy` no mesmo dia.
- **Não aplicada por padrão:** `plan` e `validate` sem credenciais; `apply` só com ação explícita do responsável. O que só um `apply` real revelaria (permissões IAM, cotas da conta, dependências entre recursos) é tarefa da #65 e da #67.

## 10. Rastreabilidade e o que não será adotado

| Requisito | Onde |
|---|---|
| RNF-03 (sem segredo no código) | Seções 3 (segredos) e 5.3 |
| RNF-07 (exposição mínima) | Seções 2 e 5.3 (só o ALB, só o `frontend`) |
| RNF-20 e RNF-21 (compose, configuração por ambiente) | Seção 9; variáveis do Bedrock (`AWS_REGION`, `BEDROCK_MODEL_ID` ou o perfil de inferência) e a URL `rediss://` do Redis entram no `.env.example` (D-34) |
| RNF-26 (sem alta disponibilidade) | Seção 8 (Single-AZ) |
| RC-01 (stack decidida) | Troca de cliente do LLM exige ADR (D-34); Valkey e Langfuse v3 idem |
| RC-07 (sem autenticação) | Seção 5.3 e D-33 |

O que não será adotado:

| Não será adotado | Por quê |
|---|---|
| Multi-AZ, autoescalonamento, várias regiões, WAF, CloudFront | RNF-26 e DS-01; custo acima do teto sem ganho para 1 a 3 alunos (alternativa descartada para o WAF: restrição do security group do ALB ao IP do operador) |
| Aplicar a infraestrutura de forma contínua | US$ 350 por mês contra um teto de US$ 50 por demonstração (DC-01) |
| EKS e service mesh | Excesso para sete serviços (system design, seção 13) |
| Fallback automático de LLM entre provedores | Mantido o que o system design já decidiu (seção 13) |
| Segredo no estado ou na definição da tarefa | RNF-03 |

## 11. Premissas

| ID | Premissa |
|---|---|
| PC-01 | Tarefas Fargate x86: `frontend` 0,5 vCPU e 1 GB; `study-api` 0,25 e 0,5; `agent-api` 1 e 2 (o modelo do fastembed vai na imagem, T-06); `mcp-server` 0,25 e 0,5; `langfuse` 0,5 e 1. Total 2,5 vCPU e 5 GB, a validar na Fase 6 |
| PC-02 | Uma instância RDS `db.t4g.small`, Single-AZ, 20 GB gp3, com dois bancos (aplicação e Langfuse, como na #43); o grupo de sub-redes do RDS pede sub-redes em duas AZ mesmo com a instância em uma só (conhecimento geral, não verificado) |
| PC-03 | ElastiCache `cache.t4g.micro`, nó único, sem réplica |
| PC-04 | Demonstração: 4 h, 20 sessões de estudo, 105 mil tokens de entrada e 14 mil de saída por sessão de estudo (PS-02), 0,5 GB de logs, 3 GB pelo NAT, 0,5 GB de saída |
| PC-05 | Referência 24x7: 730 h, 100 sessões de estudo, 5 GB de logs, 10 GB pelo NAT, 2 GB de saída |
| PC-06 | 1 LCU por hora no ALB, 6 segredos, 1 chave KMS própria, 2 GB no ECR |
| PC-07 | Sem camada gratuita, impostos, descontos, tráfego entre AZ, VPC endpoints, volume raiz de EC2 nem AWS Budgets nos custos |
| PC-08 | Imagens `linux/amd64` (as do compose); ARM só se houver imagem multi-arquitetura |
| PC-09 | O seed recria as questões; os dados da demonstração são descartáveis e o `destroy` os apaga (sem snapshot final na demonstração) |

## 12. Fontes consultadas (2026-11-22) e como os números foram obtidos

| Dado | Fonte |
|---|---|
| Preços (Fargate, RDS, ElastiCache, EC2, ALB, NAT, Secrets Manager, KMS, CloudWatch, ECR, IPv4, saída) | Lista de preços oficial da AWS em JSON (`pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<serviço>/current/<região>/index.json`; datas de publicação: ECS 2026-11-11, RDS 2026-11-20, ElastiCache 2026-11-18, EC2 2026-11-21, ELB 2026-11-19, saída 2026-11-19). Valores extraídos por script e somados por outro script, ambos do diretório de rascunho |
| Preços do Bedrock | Idem, ofertas `AmazonBedrockFoundationModels` (publicada em 2026-11-20); conferidos com a [página de preços da Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) |
| Modelos do Bedrock por região | [Disponibilidade regional](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html) e [inferência entre regiões](https://docs.aws.amazon.com/bedrock/latest/userguide/cross-region-inference.html) |
| Retenção de dados do Bedrock | [Retenção de dados](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html), [proteção de dados](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html) |
| Domínios, pesos e serviços no escopo do CLF-C02 | [Guia do exame](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/cloud-practitioner-02.html), [serviços no escopo](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/clf-02-in-scope-services.html), [domínio 3](https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/cloud-practitioner-02-domain3.html) |
| Pilares do Well-Architected | [Guia do usuário](https://docs.aws.amazon.com/wellarchitected/latest/userguide/waf.html) (por resultado de busca) |
| Responsabilidade compartilhada, LGPD | [Modelo](https://aws.amazon.com/compliance/shared-responsibility-model/), [LGPD](https://aws.amazon.com/compliance/brazil-data-privacy/) |
| pgvector no RDS | [Extensões do RDS para PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-extensions.html) (0.8.2 em 16.15 e 17.11) |
| Langfuse v2 | [Autohospedagem v2](https://langfuse.com/self-hosting/v2) (Postgres como único dependente; correções de segurança até o fim do 1º tri de 2025) |
| Versões do Terraform e do provider | Releases do GitHub (`hashicorp/terraform`, `hashicorp/terraform-provider-aws`) |

## 13. Não verificado

- **Nada foi implantado, planejado (`plan`) nem testado na AWS.** Os números de custo são cálculo sobre a lista de preços, não fatura.
- Latência de qualquer serviço e do Bedrock por perfil global; cotas (tokens por minuto) do Bedrock e cota de GPU na conta.
- Funcionalidades por região além do preço publicado: versão do PostgreSQL e do pgvector, Valkey, Service Connect em `sa-east-1`.
- Preços de VPC endpoints, EKS, Aurora, Cloud Map, Service Connect, SSM, AWS Budgets, Langfuse Cloud, CloudFront e volume raiz do EC2 (não levantados).
- Se Sonnet 5.5 e Haiku 5.5 exigem retenção de dados no Bedrock; a forma exata da política IAM para o perfil global; nome do cliente LangChain para Bedrock.
- Criptografia em repouso e em trânsito, parâmetros TLS e divisão de responsabilidade **por serviço** (conhecimento geral, sem conferência na documentação).
- Os pilares na versão de 2026-11-16 do Framework.
- Se `tfsec`, `checkov` ou o Terraform aceitam as configurações: é a #66.
