"""Porta `StudyApiClient` da camada de aplicação do mcp-server (D-38, issue #26).

Depende apenas da biblioteca padrão; nunca importa `httpx`.
"""

from typing import Any, Protocol


class StudyApiClient(Protocol):
    """Contrato do cliente HTTP da Study API (um método por endpoint)."""

    def health(self) -> dict[str, Any]: ...
    def list_topics(self) -> dict[str, Any]: ...
    def create_user(
        self,
        *,
        name: str,
        level: str,
        exam_date: str | None = None,
    ) -> dict[str, Any]: ...
    def get_user(self, user_id: str) -> dict[str, Any]: ...
    def update_user(
        self,
        user_id: str,
        *,
        name: str | None = None,
        level: str | None = None,
        exam_date: str | None = None,
        clear_exam_date: bool = False,
    ) -> dict[str, Any]: ...
    def next_questions(
        self,
        user_id: str,
        *,
        n: int = 1,
        domain: str | None = None,
        topic: str | None = None,
    ) -> list[dict[str, Any]] | dict[str, Any]: ...
    def submit_answer(
        self,
        user_id: str,
        *,
        question_id: str,
        selected: list[str],
    ) -> dict[str, Any]: ...
    def get_review_queue(self, user_id: str) -> dict[str, Any]: ...
    def start_mock_exam(
        self,
        user_id: str,
        *,
        kind: str = "full",
        domain: str | None = None,
    ) -> dict[str, Any]: ...
    def submit_mock_exam(
        self,
        user_id: str,
        mock_exam_id: str,
        *,
        answers: dict[str, list[str]],
        finish_mode: str = "manual",
    ) -> dict[str, Any]: ...
    def get_mock_exam_result(self, user_id: str, mock_exam_id: str) -> dict[str, Any]: ...
    def get_progress(self, user_id: str) -> dict[str, Any]: ...
    def report_question(
        self,
        user_id: str,
        *,
        question_id: str,
        category: str,
    ) -> dict[str, Any]: ...
