"""Schemas Pydantic públicos da study-api (RF-13, RNF-01).

Os schemas de domínio/estudo (sem campos proibidos) entram na F1-04 (#14).
"""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Resposta do endpoint `GET /health` (RNF-19)."""

    status: Literal["ok", "error"]
    database: Literal["ok", "error"]
