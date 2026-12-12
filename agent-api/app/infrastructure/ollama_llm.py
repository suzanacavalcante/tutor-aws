"""Adaptador local do provedor de LLM via Ollama (DS-02, D-25, ADR-0008, #33)."""

from __future__ import annotations

from typing import Any

from langchain_ollama import ChatOllama

from app.config import Settings


class OllamaLLMProvider:
    """Provedor de LLM local usando `ChatOllama` sem thinking por padrão (DS-02, D-25)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._chat_model: ChatOllama | None = None

    @property
    def model_name(self) -> str:
        return self._settings.llm_model

    def get_chat_model(self) -> Any:
        if self._chat_model is None:
            kwargs: dict[str, Any] = {
                "model": self._settings.llm_model,
                "base_url": self._settings.ollama_base_url,
                "temperature": self._settings.llm_temperature,
                "reasoning": self._settings.llm_reasoning,
                "client_kwargs": {"timeout": self._settings.llm_timeout_seconds},
            }
            if self._settings.ollama_keep_alive is not None:
                kwargs["keep_alive"] = self._settings.ollama_keep_alive
            self._chat_model = ChatOllama(**kwargs)
        return self._chat_model
