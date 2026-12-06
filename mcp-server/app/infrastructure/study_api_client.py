"""Cliente HTTP resiliente da Study API sobre `httpx` (D-38, P-03, Q-02, issue #26).

Único módulo do `mcp-server` que importa `httpx`.
- Prazo total aproximado por tentativa (default 1,5 s): o timeout do `httpx` é por fase, então o
  corpo é lido em streaming com checagem de `time.monotonic` a cada pedaço recebido. Corpo
  gotejado pode passar de 1,5 s e cabeçalhos gotejados não têm limite (prazo real: #27).
- 1 retry com backoff apenas para métodos seguros (`GET`) e para a exceção explícita
  `POST /users/{id}/questions/next` (D-26, P-03).
- Nunca repete `POST /users`, `PATCH /users/{id}`, `POST /answers`, `POST /mock-exams` nem
  `POST /mock-exams/{id}/submit`.
- Traduz qualquer erro para `{"ok": False, "error": ..., "message": ..., "status": ...}` sem
  vazar URL interna, headers ou traceback; nunca levanta exceção não tratada.
"""

import functools
import http
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx

from app.config import Settings
from app.domain.errors import make_error_dict, sanitize_message
from app.logging import get_correlation_id

logger = logging.getLogger("mcp_server.study_api_client")

_DEFAULT_NOT_FOUND_MSG = "O recurso solicitado não foi encontrado no serviço de estudo."
_DEFAULT_CONFLICT_MSG = "A operação não pode ser concluída no estado atual."
_DEFAULT_VALIDATION_MSG = "Os dados enviados são inválidos para o serviço de estudo."
_DEFAULT_UPSTREAM_MSG = (
    "O serviço de estudo está temporariamente indisponível. Tente novamente em instantes."
)
_DEFAULT_TIMEOUT_MSG = "O serviço de estudo demorou para responder. Tente novamente em instantes."
_DEFAULT_UNAVAILABLE_MSG = "Não foi possível conectar ao serviço de estudo no momento."
_DEFAULT_REJECTED_MSG = "Requisição não aceita pela API de estudo."
_DEFAULT_RATE_LIMITED_MSG = (
    "A API de estudo está limitando as requisições. Tente novamente em instantes."
)
_DEFAULT_UNEXPECTED_MSG = "Ocorreu um erro inesperado ao consultar o serviço de estudo."


_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,128}")  # mesma regra da study-api
_MAX_BODY_BYTES = 1_048_576
_HTTP_PHRASES = frozenset(status.phrase.lower() for status in http.HTTPStatus)
_REASON_PATTERN = re.compile(r"[a-z_]{1,40}")
_DOMAIN_PATTERN = re.compile(r"[a-z_]{1,64}")
_MAX_SHORTAGES = 20


@dataclass(frozen=True)
class _Reply:
    status_code: int
    content: bytes


def _request_id() -> str:
    value = get_correlation_id()
    if isinstance(value, str) and _REQUEST_ID_PATTERN.fullmatch(value):
        return value
    return str(uuid4())


def _domain_detail(detail: Any, fallback: str) -> str:
    """Aceita só texto de domínio: o `detail` genérico do framework (ex.: "Not Found") cai."""
    if isinstance(detail, str) and detail.strip().rstrip(".").lower() in _HTTP_PHRASES:
        return fallback
    return sanitize_message(detail if isinstance(detail, str) else None, fallback)


def _valid_shortages(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    valid: list[dict[str, Any]] = []
    for item in raw[:_MAX_SHORTAGES]:
        if not isinstance(item, dict):
            continue
        domain, missing = item.get("domain"), item.get("missing")
        if (
            isinstance(domain, str)
            and _DOMAIN_PATTERN.fullmatch(domain)
            and isinstance(missing, int)
            and not isinstance(missing, bool)
        ):
            valid.append({"domain": domain, "missing": missing})
    return valid


class _InvalidIdError(ValueError):
    """Id vazio, `.` ou `..`: o httpx normalizaria o caminho e chegaria a outra rota."""


_INVALID_ID_MSG = "Identificador inválido para o serviço de estudo."


def _encode_segment(value: str) -> str:
    # `quote(safe="")` cobre `/`, `?`, `#` e `%`, mas não os dot-segments, que o httpx colapsa
    # (`/users/..` viraria `/`); por isso são rejeitados localmente, sem chamar a API.
    if value in ("", ".", ".."):
        raise _InvalidIdError(value)
    return quote(value, safe="")


def _guard_ids(method: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(method)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return method(*args, **kwargs)
        except _InvalidIdError:
            return make_error_dict("validation_error", _INVALID_ID_MSG, status=None)

    return wrapper


class HttpxStudyApiClient:
    """Adaptador `httpx` resiliente para todos os endpoints da Study API."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._settings = settings
        self._sleep = sleep
        self._monotonic = monotonic
        self._client = httpx.Client(
            base_url=settings.study_api_url,
            timeout=httpx.Timeout(settings.study_api_timeout_seconds),
            transport=transport,
        )

    def close(self) -> None:
        """Fecha o pool de conexões HTTP."""
        self._client.close()

    def __enter__(self) -> "HttpxStudyApiClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # --- Endpoints da Study API -------------------------------------------------------

    def health(self) -> dict[str, Any]:
        return self._request_dict("GET", "/health", retryable=True)

    def list_topics(self) -> dict[str, Any]:
        return self._request_dict("GET", "/topics", retryable=True)

    def create_user(
        self,
        *,
        name: str,
        level: str,
        exam_date: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"name": name, "level": level}
        if exam_date is not None:
            payload["exam_date"] = exam_date
        return self._request_dict("POST", "/users", json_body=payload, retryable=False)

    @_guard_ids
    def get_user(self, user_id: str) -> dict[str, Any]:
        path = f"/users/{_encode_segment(user_id)}"
        return self._request_dict("GET", path, retryable=True)

    @_guard_ids
    def update_user(
        self,
        user_id: str,
        *,
        name: str | None = None,
        level: str | None = None,
        exam_date: str | None = None,
        clear_exam_date: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if name is not None:
            payload["name"] = name
        if level is not None:
            payload["level"] = level
        if clear_exam_date:
            payload["exam_date"] = None
        elif exam_date is not None:
            payload["exam_date"] = exam_date
        path = f"/users/{_encode_segment(user_id)}"
        return self._request_dict("PATCH", path, json_body=payload, retryable=False)

    @_guard_ids
    def next_questions(
        self,
        user_id: str,
        *,
        n: int = 1,
        domain: str | None = None,
        topic: str | None = None,
    ) -> list[dict[str, Any]] | dict[str, Any]:
        payload: dict[str, Any] = {"n": n}
        if domain is not None:
            payload["domain"] = domain
        if topic is not None:
            payload["topic"] = topic
        path = f"/users/{_encode_segment(user_id)}/questions/next"
        # Exceção explícita da P-03/D-26: repetir apenas renova `served_at`
        return self._request("POST", path, json_body=payload, retryable=True)

    @_guard_ids
    def submit_answer(
        self,
        user_id: str,
        *,
        question_id: str,
        selected: list[str],
    ) -> dict[str, Any]:
        path = f"/users/{_encode_segment(user_id)}/answers"
        payload = {"question_id": question_id, "selected": selected}
        return self._request_dict("POST", path, json_body=payload, retryable=False)

    @_guard_ids
    def get_review_queue(self, user_id: str) -> dict[str, Any]:
        path = f"/users/{_encode_segment(user_id)}/review-queue"
        return self._request_dict("GET", path, retryable=True)

    @_guard_ids
    def start_mock_exam(
        self,
        user_id: str,
        *,
        kind: str = "full",
        domain: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"kind": kind}
        if domain is not None:
            payload["domain"] = domain
        path = f"/users/{_encode_segment(user_id)}/mock-exams"
        return self._request_dict("POST", path, json_body=payload, retryable=False)

    @_guard_ids
    def submit_mock_exam(
        self,
        user_id: str,
        mock_exam_id: str,
        *,
        answers: dict[str, list[str]],
        finish_mode: str = "manual",
    ) -> dict[str, Any]:
        path = (
            f"/users/{_encode_segment(user_id)}/mock-exams/{_encode_segment(mock_exam_id)}/submit"
        )
        payload = {"answers": answers, "finish_mode": finish_mode}
        return self._request_dict("POST", path, json_body=payload, retryable=False)

    @_guard_ids
    def get_mock_exam_result(self, user_id: str, mock_exam_id: str) -> dict[str, Any]:
        path = f"/users/{_encode_segment(user_id)}/mock-exams/{_encode_segment(mock_exam_id)}"
        return self._request_dict("GET", path, retryable=True)

    @_guard_ids
    def get_progress(self, user_id: str) -> dict[str, Any]:
        path = f"/users/{_encode_segment(user_id)}/progress"
        return self._request_dict("GET", path, retryable=True)

    @_guard_ids
    def report_question(
        self,
        user_id: str,
        *,
        question_id: str,
        category: str,
    ) -> dict[str, Any]:
        path = f"/users/{_encode_segment(user_id)}/question-reports"
        payload = {"question_id": question_id, "category": category}
        return self._request_dict("POST", path, json_body=payload, retryable=False)

    # --- Motor HTTP resiliente e tradução de erros ------------------------------------

    def _request_dict(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        retryable: bool,
    ) -> dict[str, Any]:
        result = self._request(method, path, json_body=json_body, retryable=retryable)
        if isinstance(result, dict):
            return result
        return make_error_dict("unexpected_error", _DEFAULT_UNEXPECTED_MSG, status=None)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        retryable: bool,
    ) -> Any:
        correlation_id = _request_id()
        headers = {"X-Request-ID": correlation_id}
        max_attempts = 1 + (self._settings.study_api_max_retries if retryable else 0)

        for attempt in range(1, max_attempts + 1):
            started = time.perf_counter()
            try:
                response = self._send(method, path, json_body, headers)
            except httpx.TimeoutException:
                duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
                logger.warning(
                    "study_api request timeout",
                    extra={
                        "method": method,
                        "path": path,
                        "attempt": attempt,
                        "max_attempts": max_attempts,
                        "duration_ms": duration_ms,
                        "request_id": correlation_id,
                    },
                )
                if attempt < max_attempts:
                    self._sleep(self._settings.study_api_retry_backoff_seconds * attempt)
                    continue
                return make_error_dict("timeout", _DEFAULT_TIMEOUT_MSG, status=None)
            except (httpx.NetworkError, httpx.RemoteProtocolError):
                duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
                logger.warning(
                    "study_api connection error",
                    extra={
                        "method": method,
                        "path": path,
                        "attempt": attempt,
                        "max_attempts": max_attempts,
                        "duration_ms": duration_ms,
                        "request_id": correlation_id,
                    },
                )
                if attempt < max_attempts:
                    self._sleep(self._settings.study_api_retry_backoff_seconds * attempt)
                    continue
                return make_error_dict("unavailable", _DEFAULT_UNAVAILABLE_MSG, status=None)
            except Exception as exc:
                duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
                logger.error(
                    "study_api unexpected client error",
                    extra={
                        "method": method,
                        "path": path,
                        "attempt": attempt,
                        "error_type": type(exc).__name__,
                        "duration_ms": duration_ms,
                        "request_id": correlation_id,
                    },
                )
                return make_error_dict("unexpected_error", _DEFAULT_UNEXPECTED_MSG, status=None)

            duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
            status_code = response.status_code

            if 200 <= status_code < 300:
                logger.info(
                    "study_api request succeeded",
                    extra={
                        "method": method,
                        "path": path,
                        "status_code": status_code,
                        "attempt": attempt,
                        "duration_ms": duration_ms,
                        "request_id": correlation_id,
                    },
                )
                try:
                    return json.loads(response.content)
                except (ValueError, RecursionError):
                    logger.error(
                        "study_api invalid json response",
                        extra={
                            "method": method,
                            "path": path,
                            "status_code": status_code,
                            "request_id": correlation_id,
                        },
                    )
                    return make_error_dict(
                        "unexpected_error",
                        _DEFAULT_UNEXPECTED_MSG,
                        status=status_code,
                    )

            if status_code >= 500:
                logger.warning(
                    "study_api upstream error",
                    extra={
                        "method": method,
                        "path": path,
                        "status_code": status_code,
                        "attempt": attempt,
                        "max_attempts": max_attempts,
                        "duration_ms": duration_ms,
                        "request_id": correlation_id,
                    },
                )
                if attempt < max_attempts:
                    self._sleep(self._settings.study_api_retry_backoff_seconds * attempt)
                    continue
                return make_error_dict("upstream_error", _DEFAULT_UPSTREAM_MSG, status=status_code)

            logger.info(
                "study_api client error response",
                extra={
                    "method": method,
                    "path": path,
                    "status_code": status_code,
                    "attempt": attempt,
                    "duration_ms": duration_ms,
                    "request_id": correlation_id,
                },
            )
            return self._translate_client_error(response)

        return make_error_dict(  # pragma: no cover - defensivo: o laço sempre retorna antes
            "unexpected_error", _DEFAULT_UNEXPECTED_MSG, status=None
        )

    def _send(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None,
        headers: dict[str, str],
    ) -> _Reply:
        """Envia e lê o corpo em streaming respeitando um prazo TOTAL por tentativa."""
        deadline = self._monotonic() + self._settings.study_api_timeout_seconds
        chunks: list[bytes] = []
        size = 0
        with self._client.stream(method, path, json=json_body, headers=headers) as response:
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > _MAX_BODY_BYTES:
                    raise ValueError("resposta grande demais")
                chunks.append(chunk)
                if self._monotonic() > deadline:
                    raise httpx.ReadTimeout("prazo total da tentativa excedido")
            if self._monotonic() > deadline:
                raise httpx.ReadTimeout("prazo total da tentativa excedido")
            return _Reply(response.status_code, b"".join(chunks))

    def _translate_client_error(self, response: _Reply) -> dict[str, Any]:
        status_code = response.status_code
        body: dict[str, Any] = {}
        try:
            parsed = json.loads(response.content)
            if isinstance(parsed, dict):
                body = parsed
        except (ValueError, RecursionError):
            body = {}

        detail = body.get("detail")

        if status_code == 404:
            msg = _domain_detail(detail, _DEFAULT_NOT_FOUND_MSG)
            return make_error_dict("not_found", msg, status=404)

        if status_code == 409:
            msg = _domain_detail(detail, _DEFAULT_CONFLICT_MSG)
            extra: dict[str, Any] = {}
            reason = body.get("reason")
            if isinstance(reason, str) and _REASON_PATTERN.fullmatch(reason):
                extra["reason"] = reason
            shortages = _valid_shortages(body.get("shortages"))
            if shortages:
                extra["shortages"] = shortages
            return make_error_dict("conflict", msg, status=409, extra=extra or None)

        if status_code == 422:
            msg = _domain_detail(detail, _DEFAULT_VALIDATION_MSG)
            return make_error_dict("validation_error", msg, status=422)

        if status_code == 429:
            return make_error_dict("rate_limited", _DEFAULT_RATE_LIMITED_MSG, status=429)

        if 400 <= status_code < 500:
            return make_error_dict("request_rejected", _DEFAULT_REJECTED_MSG, status=status_code)

        return make_error_dict("unexpected_error", _DEFAULT_UNEXPECTED_MSG, status=status_code)
