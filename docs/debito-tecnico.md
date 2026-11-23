# Débito técnico

<!-- Registro vivo. Revisão final de prioridade e plano na Fase 8 (ver ROADMAP). Convenções em README.md. -->

Atalhos e pendências assumidos conscientemente. Todo item nasce de uma decisão (ADR, LLD, PR) e precisa de impacto, prioridade e plano.

- **Prioridade:** alta | média | baixa
- **Status:** aberto | em andamento | pago | aceito

| Item | Origem | Impacto | Prioridade | Plano | Status |
|---|---|---|---|---|---|
| Langfuse v2 self-hosted em fim de vida (sem correções de segurança desde o fim do 1º trimestre de 2025) | [ADR-0007](adr/0007-observabilidade-com-langfuse.md), D-32 | Texto de conversas num serviço sem patches; uso restrito a local ou demonstração, sem exposição nem alunos reais; SDK preso em `langfuse<3` | alta | Antes de qualquer exposição, uso por alunos reais ou aplicação na AWS (ADR-0011): migrar para a v4 (alternativa C ou C′ do ADR-0007) e superar o ADR; até lá, manter as condições do ADR | aberto |
