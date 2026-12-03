"""Lacunas de resiliência do cliente HTTP (issue #26): prazo total, retry por método, ids hostis,
códigos 4xx, validação do 409, X-Request-ID e logs sem dado sensível.

A integração real (rede, Docker) fica para a issue #28; aqui só `httpx.MockTransport`.
"""

import json
import logging
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.infrastructure.study_api_client import HttpxStudyApiClient
from app.logging import JsonFormatter, configure_logging, set_correlation_id


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "study_api_url": "http://study-api.internal:8001/",
        "study_api_timeout_seconds": 1.5,
        "study_api_max_retries": 1,
        "study_api_retry_backoff_seconds": 0.2,
    }
    base.update(overrides)
    return Settings(**base)


def _client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    sleeps: list[float] | None = None,
    monotonic: Callable[[], float] | None = None,
    **overrides: Any,
) -> HttpxStudyApiClient:
    kwargs: dict[str, Any] = {}
    if monotonic is not None:
        kwargs["monotonic"] = monotonic
    return HttpxStudyApiClient(
        _settings(**overrides),
        transport=httpx.MockTransport(handler),
        sleep=(sleeps if sleeps is not None else []).append,
        **kwargs,
    )


# --- Configuração ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "ftp://x",
        "http://",
        "http:///x",
        "http://user:pw@host:8001",
        "http://user@host",
        "http://host?x=1",
        "http://host/#frag",
        "http://host:abc",
        "localhost:8001",
    ],
)
def test_config_rejeita_url_invalida(url: str) -> None:
    with pytest.raises(ValidationError):
        Settings(study_api_url=url)


def test_config_aceita_http_e_https_com_porta_e_prefixo() -> None:
    assert Settings(study_api_url="HTTPS://host.local:8443/api/").study_api_url == (
        "HTTPS://host.local:8443/api"
    )


# --- Prazo total por tentativa --------------------------------------------------------


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class _Dripping(httpx.SyncByteStream):
    def __init__(self, clock: _Clock, step: float, chunks: int) -> None:
        self._clock, self._step, self._chunks = clock, step, chunks
        self.consumed = 0

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(self._chunks):
            self._clock.now += self._step  # cada gota respeita o timeout por fase (< 1,5 s)
            self.consumed += 1
            yield b" "
        yield b"{}"


def test_prazo_total_por_tentativa_corta_servidor_gotejante() -> None:
    clock = _Clock()
    streams: list[_Dripping] = []

    def handler(request: httpx.Request) -> httpx.Response:
        stream = _Dripping(clock, step=0.5, chunks=60)  # 30 s no total
        streams.append(stream)
        return httpx.Response(200, stream=stream)

    sleeps: list[float] = []
    with _client(handler, sleeps=sleeps, monotonic=clock) as client:
        res = client.get_progress("u1")
    assert res["error"] == "timeout"
    assert len(streams) == 2  # 1 retry em GET, cada tentativa cortada em ~1,5 s
    assert all(stream.consumed <= 4 for stream in streams)
    assert sleeps == [0.2]


def test_resposta_que_termina_apos_o_prazo_vira_timeout() -> None:
    clock = _Clock()

    class _LateEnd(httpx.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            yield b"{}"
            clock.now += 2.0

    with _client(
        lambda req: httpx.Response(200, stream=_LateEnd()),
        monotonic=clock,
        study_api_max_retries=0,
    ) as client:
        assert client.health()["error"] == "timeout"


def test_corpo_json_valido_acima_de_1_mib_vira_erro_inesperado() -> None:
    big = b'{"a":"' + b"x" * 1_100_000 + b'"}'
    with _client(lambda req: httpx.Response(200, content=big)) as client:
        assert client.health()["error"] == "unexpected_error"


def test_corpo_json_valido_de_exatamente_1_mib_e_aceito() -> None:
    exato = b'{"a":"' + b"x" * (1_048_576 - len(b'{"a":""}')) + b'"}'
    assert len(exato) == 1_048_576
    with _client(lambda req: httpx.Response(200, content=exato)) as client:
        assert len(client.health()["a"]) == 1_048_576 - len(b'{"a":""}')


def test_json_aninhado_demais_vira_erro_inesperado() -> None:
    body = b"[" * 200_000
    with _client(lambda req: httpx.Response(200, content=body)) as client:
        assert client.health()["error"] == "unexpected_error"
    with _client(lambda req: httpx.Response(422, content=body)) as client:
        res = client.submit_answer("u", question_id="q", selected=["A"])
    assert res["error"] == "validation_error"


def test_timeout_configurado_e_repassado_ao_httpx() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.extensions["timeout"]))
        return httpx.Response(200, json={})

    with _client(handler, study_api_timeout_seconds=0.37) as client:
        client.health()
    assert seen == [{"connect": 0.37, "read": 0.37, "write": 0.37, "pool": 0.37}]


# --- Retry ----------------------------------------------------------------------------

LEITURAS: list[tuple[str, Callable[[HttpxStudyApiClient], Any]]] = [
    ("health", lambda c: c.health()),
    ("list_topics", lambda c: c.list_topics()),
    ("get_user", lambda c: c.get_user("u1")),
    ("get_progress", lambda c: c.get_progress("u1")),
    ("get_review_queue", lambda c: c.get_review_queue("u1")),
    ("get_mock_exam_result", lambda c: c.get_mock_exam_result("u1", "m1")),
    ("next_questions", lambda c: c.next_questions("u1")),
]
ESCRITAS: list[tuple[str, Callable[[HttpxStudyApiClient], Any]]] = [
    ("create_user", lambda c: c.create_user(name="A", level="iniciante")),
    ("update_user", lambda c: c.update_user("u1", name="B")),
    ("submit_answer", lambda c: c.submit_answer("u1", question_id="q", selected=["A"])),
    ("start_mock_exam", lambda c: c.start_mock_exam("u1")),
    ("submit_mock_exam", lambda c: c.submit_mock_exam("u1", "m1", answers={})),
]


@pytest.mark.parametrize(("nome", "chamada"), LEITURAS, ids=[n for n, _ in LEITURAS])
@pytest.mark.parametrize("falha", ["5xx", "timeout"])
def test_cada_leitura_faz_um_retry_com_backoff(
    nome: str, chamada: Callable[[HttpxStudyApiClient], Any], falha: str
) -> None:
    calls = 0
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            if falha == "timeout":
                raise httpx.ReadTimeout("lento")
            return httpx.Response(503, json={"detail": "x"})
        return httpx.Response(200, json=[] if nome == "next_questions" else {"ok": True})

    with _client(handler, sleeps=sleeps) as client:
        res = chamada(client)
    assert res in ([], {"ok": True})
    assert calls == 2
    assert sleeps == [0.2]


@pytest.mark.parametrize(("nome", "chamada"), ESCRITAS, ids=[n for n, _ in ESCRITAS])
def test_escritas_nao_repetem_em_5xx(
    nome: str, chamada: Callable[[HttpxStudyApiClient], Any]
) -> None:
    calls = 0
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"detail": "x"})

    with _client(handler, sleeps=sleeps) as client:
        res = chamada(client)
    assert res["error"] == "upstream_error"
    assert (calls, sleeps) == (1, [])


def test_backoff_linear_no_ramo_de_timeout_e_5xx_em_next_questions() -> None:
    sleeps: list[float] = []

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("lento")

    with _client(timeout, sleeps=sleeps, study_api_max_retries=2) as client:
        assert client.get_user("u1")["error"] == "timeout"
    assert sleeps == [0.2, 0.4]

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(409 if calls == 1 else 500, json={"detail": "x"})

    with _client(handler) as client:
        res = client.next_questions("u1")
    assert res["error"] == "conflict"  # 409 em /next: sem retry
    assert calls == 1
    calls = 0
    with _client(lambda req: httpx.Response(500)) as client:
        res = client.next_questions("u1")
    assert res["error"] == "upstream_error"


def test_next_questions_envia_n_padrao_1() -> None:
    bodies: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=[])

    with _client(handler) as client:
        client.next_questions("u1")
    assert bodies == [{"n": 1}]


# --- Caminho codificado ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("hostil", "esperado"),
    [
        ("../x", "..%2Fx"),
        ("a?b", "a%3Fb"),
        ("a#b", "a%23b"),
        ("a/b", "a%2Fb"),
        ("a b", "a%20b"),
        ("açaí", "a%C3%A7a%C3%AD"),
    ],
)
def test_ids_hostis_sao_codificados_no_caminho(hostil: str, esperado: str) -> None:
    raw: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        raw.append(request.url.raw_path)
        return httpx.Response(200, json={})

    with _client(handler) as client:
        client.get_user(hostil)
        client.get_mock_exam_result(hostil, hostil)
    assert raw == [
        f"/users/{esperado}".encode(),
        f"/users/{esperado}/mock-exams/{esperado}".encode(),
    ]


def test_url_base_com_esquema_maiusculo_funciona() -> None:
    with _client(lambda req: httpx.Response(200, json={"a": 1}), study_api_url="HTTP://h:1") as c:
        assert c.health() == {"a": 1}


# --- 4xx, detail genérico e 409 -------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "codigo"),
    [
        (400, "request_rejected"),
        (401, "request_rejected"),
        (403, "request_rejected"),
        (405, "request_rejected"),
        (413, "request_rejected"),
        (429, "rate_limited"),
        (302, "unexpected_error"),
    ],
)
def test_4xx_nao_mapeados_tem_codigo_e_mensagem_proprios(status: int, codigo: str) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, json={"detail": "Forbidden at http://x:1/y"})

    with _client(handler) as client:
        res = client.get_user("u1")
    assert calls == 1  # sem retry
    assert res["error"] == codigo
    assert res["status"] == status
    assert "http" not in res["message"]
    if codigo == "request_rejected":
        assert res["message"] == "Requisição não aceita pela API de estudo."


@pytest.mark.parametrize(
    ("status", "erro"), [(404, "not_found"), (409, "conflict"), (422, "validation_error")]
)
@pytest.mark.parametrize("detail", ["Not Found", "Conflict.", "Unprocessable Content", ["x"], None])
def test_detail_generico_em_ingles_usa_fallback_pt_br(status: int, erro: str, detail: Any) -> None:
    with _client(lambda req: httpx.Response(status, json={"detail": detail})) as client:
        res = client.get_user("u1")
    assert res["error"] == erro
    assert res["message"].endswith(".")
    assert not any(w in res["message"] for w in ("Not Found", "Conflict", "Unprocessable"))


def test_409_valida_reason_e_shortages() -> None:
    body = {
        "detail": "Banco insuficiente.",
        "reason": "domain_short",
        "shortages": [
            {"domain": "billing", "missing": 2},
            {"domain": "http://x", "missing": 1},
            {"domain": "ok", "missing": "2"},
            {"domain": "ok", "missing": True},
            {"domain": 5, "missing": 1},
            "lixo",
        ],
    }
    with _client(lambda req: httpx.Response(409, json=body)) as client:
        res = client.start_mock_exam("u1")
    assert res["reason"] == "domain_short"
    assert res["shortages"] == [{"domain": "billing", "missing": 2}]

    muitos = {"detail": "x", "shortages": [{"domain": "d", "missing": i} for i in range(25)]}
    with _client(lambda req: httpx.Response(409, json=muitos)) as client:
        res = client.start_mock_exam("u1")
    assert [item["missing"] for item in res["shortages"]] == list(range(20))

    hostil = {"detail": "x", "reason": "falha em http://db:5432", "shortages": "nada"}
    with _client(lambda req: httpx.Response(409, json=hostil)) as client:
        res = client.start_mock_exam("u1")
    assert "reason" not in res
    assert "shortages" not in res


# --- X-Request-ID ---------------------------------------------------------------------


@pytest.mark.parametrize("valor", ["abc\r\nX-Evil: 1", "a" * 5000, "", "com espaço", "a" * 129])
def test_request_id_invalido_gera_uuid(valor: str) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["X-Request-ID"])
        return httpx.Response(200, json={})

    set_correlation_id(valor)
    try:
        with _client(handler) as client:
            client.health()
    finally:
        set_correlation_id(None)
    assert len(seen[0]) == 36
    assert seen[0].count("-") == 4


def test_request_id_valido_e_propagado_no_limite() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["X-Request-ID"])
        return httpx.Response(200, json={})

    set_correlation_id("a" * 128)
    try:
        with _client(handler) as client:
            client.health()
    finally:
        set_correlation_id(None)
    assert seen == ["a" * 128]


# --- Logs sem dado sensível -----------------------------------------------------------


def test_log_nao_contem_corpo_nome_gabarito_nem_base_url(
    caplog: pytest.LogCaptureFixture,
) -> None:
    configure_logging("DEBUG")
    mcp_logger = logging.getLogger("mcp_server")
    previous = mcp_logger.propagate
    mcp_logger.propagate = True

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(500, json={"detail": "segredo-do-corpo"})
        return httpx.Response(200, json={"correct_keys": ["GABARITO-X"], "name": "Nome-Resp"})

    try:
        with caplog.at_level(logging.DEBUG, logger="mcp_server"):
            with _client(handler) as client:
                client.get_user("u1")
                client.create_user(name="Nome-Secreto-Aluno", level="iniciante")
                client.submit_answer("u1", question_id="q1", selected=["GABARITO-X"])
    finally:
        mcp_logger.propagate = previous
    assert caplog.records
    saida = "\n".join(JsonFormatter().format(r) for r in caplog.records)
    for proibido in (
        "segredo-do-corpo",
        "Nome-Secreto-Aluno",
        "Nome-Resp",
        "GABARITO-X",
        "study-api.internal",
        "8001",
    ):
        assert proibido not in saida


# --- Ramos restantes ------------------------------------------------------------------


def test_update_user_com_exam_date_e_resposta_nao_objeto_em_endpoint_de_objeto() -> None:
    bodies: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=["não é objeto"])

    with _client(handler) as client:
        res = client.update_user("u1", exam_date="2027-01-31")
    assert bodies == [{"exam_date": "2027-01-31"}]
    assert res["error"] == "unexpected_error"


def test_4xx_com_corpo_json_que_nao_e_objeto_usa_fallback() -> None:
    with _client(lambda req: httpx.Response(404, json=["x"])) as client:
        res = client.get_user("u1")
    assert res["error"] == "not_found"
    assert res["message"] == "O recurso solicitado não foi encontrado no serviço de estudo."


def test_get_settings_le_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("STUDY_API_URL", "http://api:9000/")
    try:
        assert get_settings().study_api_url == "http://api:9000"
    finally:
        get_settings.cache_clear()


def test_make_error_dict_nao_sobrescreve_campos_padrao() -> None:
    from app.domain.errors import make_error_dict

    res = make_error_dict("conflict", "m", status=409, extra={"ok": True, "reason": "r"})
    assert res == {"ok": False, "error": "conflict", "message": "m", "status": 409, "reason": "r"}


# --- Dot-segments e ids vazios: rejeitados localmente, nunca chegam a outra rota ------

IDS_PERIGOSOS = [".", "..", ""]
IDS_CODIFICAVEIS = {"%2e%2e": "%252e%252e", "..%2f": "..%252f", "a..": "a..", "...": "..."}
METODOS_COM_ID: list[tuple[str, Callable[[HttpxStudyApiClient, str], Any]]] = [
    ("get_user", lambda c, i: c.get_user(i)),
    ("update_user", lambda c, i: c.update_user(i, name="B")),
    ("next_questions", lambda c, i: c.next_questions(i)),
    ("submit_answer", lambda c, i: c.submit_answer(i, question_id="q", selected=["A"])),
    ("get_review_queue", lambda c, i: c.get_review_queue(i)),
    ("start_mock_exam", lambda c, i: c.start_mock_exam(i)),
    ("submit_mock_exam_user", lambda c, i: c.submit_mock_exam(i, "m1", answers={})),
    ("submit_mock_exam_mid", lambda c, i: c.submit_mock_exam("u1", i, answers={})),
    ("get_mock_exam_result_user", lambda c, i: c.get_mock_exam_result(i, "m1")),
    ("get_mock_exam_result_mid", lambda c, i: c.get_mock_exam_result("u1", i)),
    ("get_progress", lambda c, i: c.get_progress(i)),
]


@pytest.mark.parametrize(("nome", "chamada"), METODOS_COM_ID, ids=[n for n, _ in METODOS_COM_ID])
def test_ids_dot_segment_ou_vazio_sao_rejeitados_sem_chamar_a_api(
    nome: str, chamada: Callable[[HttpxStudyApiClient, str], Any]
) -> None:
    paths: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.raw_path)
        return httpx.Response(200, json={})

    with _client(handler) as client:
        for hostil in IDS_PERIGOSOS:
            res = chamada(client, hostil)
            assert res == {
                "ok": False,
                "error": "validation_error",
                "message": "Identificador inválido para o serviço de estudo.",
                "status": None,
            }
        assert paths == []  # nenhuma requisição saiu

        for hostil in IDS_CODIFICAVEIS:
            chamada(client, hostil)
    assert len(paths) == len(IDS_CODIFICAVEIS)
    for path, codificado in zip(paths, IDS_CODIFICAVEIS.values(), strict=True):
        assert codificado.encode() in path  # id literal e codificado, nunca normalizado
        assert path.startswith(b"/users/")
