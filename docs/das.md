# DAS: Design Approval Sheet

<!--
Este arquivo é o template do DAS e, depois de preenchido, o próprio DAS do projeto.
O conteúdo inicial é preenchido na issue #10 ("DAS inicial e matriz de rastreabilidade")
e atualizado a cada fase (ver DoD no ROADMAP). Convenções em README.md.
-->

Registra a rastreabilidade das decisões de arquitetura e a aprovação formal de cada fase.

## 1. Matriz de rastreabilidade

<!-- Uma linha por requisito, no formato: RF-01 | 1 | ADR-0001 | study-api (rules.py) | tests/unit/test_rules.py | verificado. Várias ADRs/componentes/testes na mesma célula, separados por vírgula. Link para os arquivos. -->

| Requisito | Fase | ADR | Componente | Teste | Status |
|---|---|---|---|---|---|
| <!-- RF-01 --> | <!-- 1 --> | <!-- ADR-0001 --> | <!-- study-api / rules.py --> | <!-- tests/unit/test_rules.py --> | <!-- planejado / implementado / verificado --> |

## 2. Status por fase

<!-- Atualize ao concluir cada fase. Status: não iniciada | em andamento | concluída | aprovada. -->

| Fase | Escopo | Status | Data | Observações |
|---|---|---|---|---|
| 0 | Fundação | concluída | | Repositório, `.gitignore` e README provisório |
| 0.5 | Arquitetura e Domínio | em andamento | | |
| 1 | study-api | não iniciada | | |
| 2 | mcp-server | não iniciada | | |
| 3 | agent-api | não iniciada | | |
| 4 | eval (E2E com BDD) | não iniciada | | |
| 5 | frontend | não iniciada | | |
| 6 | docker-compose e segurança | não iniciada | | |
| 7 | README | não iniciada | | |
| 8 | Revisão e evolução | não iniciada | | |

## 3. Aprovação por fase

<!-- Formato: 0.5 | nome | dono do produto | 2026-01-31 | aprovada. A aprovação é registrada pelo responsável; a IA/dev não assina por ele. Copie uma linha por fase aprovada. -->

| Fase | Aprovador | Papel | Data | Decisão | Assinatura |
|---|---|---|---|---|---|
| <!-- 0.5 --> | <!-- nome --> | <!-- dono do produto / arquiteto --> | <!-- AAAA-MM-DD --> | <!-- aprovada / aprovada com ressalvas / reprovada --> | <!-- --> |
