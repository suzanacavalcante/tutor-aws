# LLD: nome-do-serviço

<!--
COMO USAR: copie este arquivo para lld/<nome-do-servico>.md (um arquivo por serviço),
preencha as seções, substitua os diagramas e linhas de exemplo e apague os comentários. Mantenha o LLD alinhado ao código real.
-->

- **Status:** rascunho <!-- rascunho | aprovado -->
- **Data:** AAAA-MM-DD
- **Bounded context:** <!-- ex.: Estudo, Conversa, Integração (ver ../dominio/) -->
- **Requisitos atendidos:** <!-- ex.: RF-01, RF-02, RNF-03 (ver ../requisitos.md) -->

## 1. Responsabilidade do serviço

<!-- O que o serviço faz e o que NÃO faz. Porta, quem o consome, de quem depende. -->

## 2. Componentes (C4 nível 3)

<!-- Diagrama de componentes do serviço, respeitando a regra de dependência (bordas apontam para o domínio). -->

```mermaid
flowchart TB
    subgraph Servico[nome-do-serviço]
        API[Camada HTTP] --> UC[Casos de uso]
        UC --> Dominio[Domínio]
        UC --> Porta[Porta de saída]
        Infra[Infraestrutura] -.implementa.-> Porta
    end
```

## 3. Modelo de dados

<!-- Entidades, campos, restrições e relacionamentos. Pode usar erDiagram. -->

```mermaid
erDiagram
    ENTIDADE_A ||--o{ ENTIDADE_B : possui
```

## 4. Contratos

<!-- Endpoints (método, rota, entrada, saída, erros) ou tools MCP (nome, parâmetros, retorno). Indique campos que NUNCA devem sair (ex.: gabarito). -->

| Contrato | Entrada | Saída | Erros |
|---|---|---|---|
| `GET /exemplo` | | | |

## 5. Fluxos principais

<!-- Um diagrama de sequência por fluxo relevante. -->

```mermaid
sequenceDiagram
    participant C as Cliente
    participant S as Serviço
    C->>S: requisição
    S-->>C: resposta
```

## 6. Tratamento de erros

<!-- Erros esperados, código/mensagem devolvidos, falhas de dependências externas (timeout, indisponibilidade) e degradação. Sem stack trace nas respostas. -->

## 7. Decisões

<!-- Links para os ADRs que afetam este serviço. -->

- `ADR-NNNN` (../adr/NNNN-titulo.md)

## 8. Testes

<!-- Estratégia: unitários, integração, contrato, fitness functions. Liste os testes que cobrem cada requisito (alimenta o DAS). -->
