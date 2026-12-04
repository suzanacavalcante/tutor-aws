"""Ferramenta de rascunhos de questões CLF-C02 fora dos serviços (ADR-0015, RF-36).

Executa somente na máquina de quem mantém o banco:
- gera rascunhos em `question-drafts/` sempre marcados com `draft: true` (INV-74);
- revisa rascunhos apontando apenas suspeitas (nunca aprova nem altera o rascunho);
- verifica `source_ref` do seed contra 404, redirecionamentos e erros de rede (RF-36).
"""

__all__ = ["__version__"]
__version__ = "0.1.0"
