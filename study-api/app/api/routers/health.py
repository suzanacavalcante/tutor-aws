"""Router de saúde do serviço (`GET /health`, RNF-19)."""

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import get_health_checker
from app.api.schemas import HealthResponse
from app.application.ports import DatabaseHealthChecker

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(
    response: Response,
    checker: DatabaseHealthChecker = Depends(get_health_checker),  # noqa: B008
) -> HealthResponse:
    """Verifica se o serviço e o banco de dados estão operacionais."""
    if checker.is_healthy():
        return HealthResponse(status="ok", database="ok")

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="error", database="error")
