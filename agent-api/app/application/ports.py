"""Portas (`Protocol`) da camada de aplicação da agent-api (ADR-0003, ADR-0008, RNF-22)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, Protocol

from app.domain.mcp import MCPServerStatus
from app.domain.memory import (
    ChatMessage,
    ConversationState,
    MemoryLoadResult,
    MockExamDraft,
    ThreadOwnershipStatus,
)
from app.domain.observability import GuardReason, S2Reason, TraceContext


class Clock(Protocol):
    """Relógio injetável em UTC (RNF-15)."""

    def now(self) -> datetime: ...


class ShortMemory(Protocol):
    """Porta da memória curta, vínculo `thread_id ↔ user_id`, estado A1 e rascunho de simulado.

    Contrato de falha (DS-03, RNF-11):
    - Nenhum método deve propagar exceção de conexão/timeout do Redis para fora do adaptador.
    - Em falha do Redis, leituras retornam `available=False` / `"unavailable"` e escritas
      retornam `False` (falha fechada para prática de questões e envio de simulados).
    - Rascunho ilegível também é `(False, None)`: `(True, None)` significa só "não existe".

    Vínculo (INV-65): só `bind_thread_owner` cria dono; `verify_thread_owner` apenas lê.
    `"unowned"` (thread sem dono) é aceitável só no cadastro, sem `user_id`; com `user_id`,
    vale como recusa. `user_id=None` em thread com dono é `"mismatch"`.
    """

    def load(self, thread_id: str) -> MemoryLoadResult: ...
    def save(self, thread_id: str, messages: Sequence[ChatMessage]) -> bool: ...
    def bind_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus: ...
    def verify_thread_owner(self, thread_id: str, user_id: str | None) -> ThreadOwnershipStatus: ...
    def get_state(self, thread_id: str) -> tuple[bool, ConversationState]: ...
    def set_state(self, thread_id: str, state: ConversationState) -> bool: ...
    def save_mock_draft(self, draft: MockExamDraft) -> bool:
        """Cria o rascunho (início do simulado); mescla, sem apagar respostas já gravadas."""
        ...

    def save_answer(self, draft: MockExamDraft, question_id: str, selected: Sequence[str]) -> bool:
        """Grava só a resposta de `question_id`, atomicamente; `draft.answers` é ignorado."""
        ...

    def load_mock_draft(
        self, user_id: str, mock_exam_id: str
    ) -> tuple[bool, MockExamDraft | None]: ...
    def delete_mock_draft(self, user_id: str, mock_exam_id: str) -> bool: ...
    def list_expired_full_mock_drafts(self, now: datetime) -> tuple[bool, list[MockExamDraft]]:
        """Lista rascunhos de simulados completos com `deadline_at <= now` (ADR-0014, #34).

        Rascunho corrompido é pulado; `False` significa falha do armazenamento.
        """
        ...

    def unschedule_mock_draft(self, user_id: str, mock_exam_id: str) -> bool:
        """Tira o rascunho da fila de envio automático sem apagar as respostas."""
        ...

    def is_available(self) -> bool:
        """Verificação informativa de conectividade para `/health`."""
        ...


class LongMemory(Protocol):
    """Porta da memória longa por `user_id` com degradação graciosa (ADR-0004, RF-18, RNF-08).

    Contrato de falha (RNF-08, RNF-11):
    - Nenhum método propaga exceções de banco, rede, timeout ou download de modelo.
    - Em falha, `recall` devolve `[]`, `remember` devolve `False` e o chat segue normalmente.
    - `list_memories` confere a exclusão (RNF-30): `None` é "não confirmado" (falha, prazo, sem
      vaga, memória desligada ou `user_id` inválido); `[]` é só vazio confirmado.
    """

    def recall(self, user_id: str, query: str, *, limit: int = 5) -> list[str]: ...
    def remember(self, user_id: str, messages: Sequence[ChatMessage]) -> bool: ...
    def list_memories(self, user_id: str) -> list[dict[str, Any]] | None: ...
    def delete_memory(self, memory_id: str) -> bool: ...
    def delete_all_memories(self, user_id: str) -> bool: ...


class Observability(Protocol):
    """Porta de observabilidade das conversas e eventos de guarda (ADR-0007, ADR-0013, RNF-08).

    Um `TraceContext` por turno: callbacks e eventos usam o mesmo `trace_id`.

    Contrato de falha:
    - Sem chaves configuradas, não envia nada (`enabled=False`, callbacks `[]`).
    - Os eventos de guarda vão para o log sempre, com ou sem Langfuse (system design, 10).
    - `True` em `record_*` é "entregue ao SDK", não "recebido pelo servidor".
    - Nenhum método propaga exceção; `flush` e `shutdown` têm prazo e devolvem `False` no estouro.
    """

    @property
    def enabled(self) -> bool: ...
    def build_langchain_callbacks(self, context: TraceContext) -> list[Any]: ...
    def record_guard_blocked(
        self,
        context: TraceContext,
        *,
        tool_name: str,
        reason: GuardReason,
        question_id: str | None = None,
    ) -> bool: ...
    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: S2Reason,
        question_id: str | None = None,
    ) -> bool: ...
    def flush(self) -> bool: ...
    def shutdown(self) -> bool: ...


class MCPToolProvider(Protocol):
    """Porta de carga e invocação das tools MCP (ADR-0012, ADR-0014, RNF-10, #32).

    Atende dois caminhos:
    - Dentro do laço do LLM: `get_tools()` devolve as tools compatíveis com o LangGraph.
    - Fora do laço do LLM: `call_tool(name, arguments)` chama tools diretamente
      (`get_progress` no `GET /progress` e `submit_mock_exam` no envio de simulado).

    Contrato de prontidão:
    - `start()` nunca bloqueia a subida da API; carrega em segundo plano com retry/backoff.
    - Enquanto `tools_loaded` for `False`, `get_tools()` e `call_tool()` levantam
      `MCPToolsNotLoadedError` (HTTP 503).
    """

    @property
    def tools_loaded(self) -> bool: ...
    @property
    def status(self) -> MCPServerStatus: ...
    def get_tools(self) -> list[Any]: ...
    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...
    async def reload(self) -> bool: ...
    def start(self) -> None: ...
    async def stop(self) -> None: ...


class LLMProvider(Protocol):
    """Porta do provedor de LLM (ADR-0008, ADR-0013, D-27, DS-02).

    Devolve um modelo de chat compatível com `bind_tools` / `ainvoke` do LangChain.
    No MVP local usa `OllamaLLMProvider` (sem thinking por padrão).
    """

    @property
    def model_name(self) -> str: ...
    def get_chat_model(self) -> Any: ...
