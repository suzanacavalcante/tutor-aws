"""Casos de uso de AG-01 Aluno: cadastro, consulta e alteração (RF-01, D-02, D-47, INV-01 a 03)."""

from collections.abc import Callable
from datetime import date
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.application.ports import Clock, UnitOfWork
from app.domain.entities import User, UserLevel
from app.domain.errors import NotFoundError, ValidationError

SAO_PAULO_TZ = ZoneInfo("America/Sao_Paulo")


def _validate_exam_date_not_past(exam_date: date | None, clock: Clock) -> None:
    if exam_date is None:
        return
    today_sp = clock.now().astimezone(SAO_PAULO_TZ).date()
    if exam_date < today_sp:
        raise ValidationError(
            "A data da prova deve ser hoje ou uma data futura (America/Sao_Paulo)."
        )


class CreateUserUseCase:
    """Cadastra um novo aluno (CM-04 CadastrarAluno, EV-04 AlunoCadastrado)."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        *,
        name: str,
        level: UserLevel,
        exam_date: date | None = None,
    ) -> User:
        _validate_exam_date_not_past(exam_date, self._clock)
        user = User(id=str(uuid4()), name=name, level=level, exam_date=exam_date)
        with self._uow_factory() as uow:
            created = uow.users.create(user)
            uow.commit()
            return created


class GetUserUseCase:
    """Consulta o perfil de um aluno pelo `user_id` (RF-02)."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def execute(self, user_id: str) -> User:
        with self._uow_factory() as uow:
            user = uow.users.get_by_id(user_id)
            if user is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")
            return user


class UpdateUserUseCase:
    """Altera nome, nível e/ou data da prova do aluno (CM-12 AlterarPerfil, D-47)."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        user_id: str,
        *,
        name: str | None = None,
        level: UserLevel | None = None,
        exam_date: date | None = None,
        update_exam_date: bool = False,
    ) -> User:
        with self._uow_factory() as uow:
            existing = uow.users.get_by_id(user_id)
            if existing is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")

            new_name = existing.name if name is None else name
            new_level = existing.level if level is None else level
            new_exam_date = exam_date if update_exam_date else existing.exam_date

            if update_exam_date:
                _validate_exam_date_not_past(new_exam_date, self._clock)

            updated_entity = User(
                id=existing.id,
                name=new_name,
                level=new_level,
                exam_date=new_exam_date,
            )
            saved = uow.users.update(updated_entity)
            uow.commit()
            return saved
