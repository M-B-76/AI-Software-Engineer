import os
from dataclasses import dataclass
from typing import Protocol

import httpx


class InferenceProviderError(RuntimeError):
    """Raised when the configured inference provider fails to produce a response."""


class InferenceProvider(Protocol):
    def generate(self, system_prompt: str, user_prompt: str) -> str: ...


@dataclass(frozen=True)
class OllamaConfig:
    base_url: str = "http://localhost:11434"
    model: str = "qwen2.5:7b"
    timeout: float = 120.0

    @classmethod
    def from_env(cls) -> "OllamaConfig":
        return cls(
            base_url=os.environ.get("OLLAMA_BASE_URL", cls.base_url),
            model=os.environ.get("OLLAMA_MODEL", cls.model),
        )


class OllamaInferenceProvider:
    """Generates answers using a Qwen model served by Ollama's chat API."""

    def __init__(self, config: OllamaConfig | None = None) -> None:
        self._config = config or OllamaConfig.from_env()

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = httpx.post(
                f"{self._config.base_url}/api/chat",
                json={
                    "model": self._config.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "stream": False,
                },
                timeout=self._config.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise InferenceProviderError(
                f"Ollama request to {self._config.base_url} failed: {error}"
            ) from error

        content = response.json().get("message", {}).get("content")
        if not content:
            raise InferenceProviderError("Ollama response did not include message content")
        return content
