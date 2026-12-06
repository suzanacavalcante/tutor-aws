"""Casos de uso finos do mcp-server (D-38, issue #26).

Mantêm a camada de tools MCP desacoplada da infraestrutura HTTP (`httpx`).
"""

from typing import Any

from app.application.ports import StudyApiClient


class StudyApiGateway:
    """Fachada fina da aplicação delegando chamadas à porta `StudyApiClient`."""

    def __init__(self, client: StudyApiClient) -> None:
        self._client = client

    def health(self) -> dict[str, Any]:
        return self._client.health()

    def list_topics(self) -> dict[str, Any]:
        return self._client.list_topics()

    def create_user(
        self,
        *,
        name: str,
        level: str,
        exam_date: str | None = None,
    ) -> dict[str, Any]:
        return self._client.create_user(name=name, level=level, exam_date=exam_date)

    def get_user(self, user_id: str) -> dict[str, Any]:
        return self._client.get_user(user_id)

    def update_user(
        self,
        user_id: str,
        *,
        name: str | None = None,
        level: str | None = None,
        exam_date: str | None = None,
        clear_exam_date: bool = False,
    ) -> dict[str, Any]:
        return self._client.update_user(
            user_id,
            name=name,
            level=level,
            exam_date=exam_date,
            clear_exam_date=clear_exam_date,
        )

    def next_questions(
        self,
        user_id: str,
        *,
        n: int = 1,
        domain: str | None = None,
        topic: str | None = None,
    ) -> list[dict[str, Any]] | dict[str, Any]:
        return self._client.next_questions(user_id, n=n, domain=domain, topic=topic)

    def submit_answer(
        self,
        user_id: str,
        *,
        question_id: str,
        selected: list[str],
    ) -> dict[str, Any]:
        return self._client.submit_answer(
            user_id,
            question_id=question_id,
            selected=selected,
        )

    def get_review_queue(self, user_id: str) -> dict[str, Any]:
        return self._client.get_review_queue(user_id)

    def start_mock_exam(
        self,
        user_id: str,
        *,
        kind: str = "full",
        domain: str | None = None,
    ) -> dict[str, Any]:
        return self._client.start_mock_exam(user_id, kind=kind, domain=domain)

    def submit_mock_exam(
        self,
        user_id: str,
        mock_exam_id: str,
        *,
        answers: dict[str, list[str]],
        finish_mode: str = "manual",
    ) -> dict[str, Any]:
        return self._client.submit_mock_exam(
            user_id,
            mock_exam_id,
            answers=answers,
            finish_mode=finish_mode,
        )

    def get_mock_exam_result(self, user_id: str, mock_exam_id: str) -> dict[str, Any]:
        return self._client.get_mock_exam_result(user_id, mock_exam_id)

    def get_progress(self, user_id: str) -> dict[str, Any]:
        return self._client.get_progress(user_id)

    def report_question(
        self,
        user_id: str,
        *,
        question_id: str,
        category: str,
    ) -> dict[str, Any]:
        return self._client.report_question(
            user_id,
            question_id=question_id,
            category=category,
        )
