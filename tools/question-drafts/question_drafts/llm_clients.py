"""Clientes de LLM para gerador local (Ollama) e revisor no Bedrock (D-64, RNF-03).

- Opção C (padrão, D-64): gerador local via `OllamaClient` + revisor via `BedrockClient`.
- Recuo documentado (opção A, D-64): dois modelos locais de famílias diferentes via `OllamaClient`.
- Credenciais AWS nunca são armazenadas no código nem registradas em logs (RNF-03).
"""

from __future__ import annotations

from typing import Any, Protocol

import httpx


class LLMClient(Protocol):
    """Interface mínima para provedores de LLM (permite fakes determinísticos sem rede)."""

    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    def complete_json(self, system_prompt: str, user_prompt: str) -> str: ...


class OllamaClient:
    """Cliente HTTP para o Ollama local (`/api/chat` com `format: "json"`)."""

    def __init__(
        self,
        *,
        model: str,
        base_url: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 120.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._http_client = http_client

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self._model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.3},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=self._timeout)
        try:
            response = client.post(f"{self._base_url}/api/chat", json=payload)
            response.raise_for_status()
            body = response.json()
            message = body.get("message") if isinstance(body, dict) else None
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Resposta vazia ou malformada do Ollama.")
            return content
        finally:
            if owns_client:
                client.close()


class BedrockClient:
    """Cliente AWS Bedrock Runtime (`converse`) usando credenciais locais do ambiente (RNF-03)."""

    def __init__(
        self,
        *,
        model_id: str,
        region_name: str = "us-east-1",
        timeout_seconds: float = 120.0,
        runtime_client: Any | None = None,
    ) -> None:
        self._model_id = model_id
        self._region_name = region_name
        self._timeout = timeout_seconds
        self._runtime_client = runtime_client

    @property
    def provider_name(self) -> str:
        return "bedrock"

    @property
    def model_name(self) -> str:
        return self._model_id

    def _client(self) -> Any:
        if self._runtime_client is not None:
            return self._runtime_client
        try:
            import boto3  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "boto3 não instalado. Instale o extra bedrock (`pip install -e .[bedrock]`) "
                "ou use o recuo local com `--provider ollama` (D-64)."
            ) from exc
        from botocore.config import Config  # type: ignore[import-not-found]

        # Timeout de leitura alinhado ao da ferramenta e poucas tentativas: evita travar o lote
        config = Config(
            read_timeout=self._timeout,
            connect_timeout=min(self._timeout, 10.0),
            retries={"max_attempts": 2, "mode": "standard"},
        )
        self._runtime_client = boto3.client(
            "bedrock-runtime", region_name=self._region_name, config=config
        )
        return self._runtime_client

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        response = self._client().converse(
            modelId=self._model_id,
            system=[{"text": system_prompt}],
            messages=[{"role": "user", "content": [{"text": user_prompt}]}],
            inferenceConfig={"temperature": 0.1, "maxTokens": 4096},
        )
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        text_parts = [
            b["text"] for b in blocks if isinstance(b, dict) and isinstance(b.get("text"), str)
        ]
        combined = "\n".join(text_parts).strip()
        if not combined:
            raise ValueError("Resposta vazia do Bedrock.")
        return combined
