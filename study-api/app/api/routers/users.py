"""Router HTTP de alunos (`POST /users`, `GET /users/{id}`, `PATCH /users/{id}`, issue #19)."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, status

from app.api.dependencies import UserIdPath, get_clock, get_uow_factory
from app.api.schemas import UserCreate, UserOut, UserUpdate
from app.application.ports import Clock, UnitOfWork
from app.application.use_cases.users import (
    CreateUserUseCase,
    GetUserUseCase,
    UpdateUserUseCase,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
    clock: Clock = Depends(get_clock),  # noqa: B008
) -> UserOut:
    """Cadastra um novo aluno (RF-01, D-02)."""
    user = CreateUserUseCase(uow_factory, clock).execute(
        name=payload.name,
        level=payload.level,
        exam_date=payload.exam_date,
    )
    return UserOut(id=user.id, name=user.name, level=user.level, exam_date=user.exam_date)


@router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: UserIdPath,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
) -> UserOut:
    """Consulta o perfil de um aluno pelo `user_id` (RF-02)."""
    user = GetUserUseCase(uow_factory).execute(user_id)
    return UserOut(id=user.id, name=user.name, level=user.level, exam_date=user.exam_date)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: UserIdPath,
    payload: UserUpdate,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
    clock: Clock = Depends(get_clock),  # noqa: B008
) -> UserOut:
    """Altera nome, nível e/ou data da prova de um aluno (RF-01, D-47)."""
    user = UpdateUserUseCase(uow_factory, clock).execute(
        user_id,
        name=payload.name,
        level=payload.level,
        exam_date=payload.exam_date,
        update_exam_date="exam_date" in payload.model_fields_set,
    )
    return UserOut(id=user.id, name=user.name, level=user.level, exam_date=user.exam_date)
